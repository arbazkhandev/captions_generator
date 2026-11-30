import json
import mimetypes
import os
import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.audio import extract_audio_wav, probe_video
from core.config import JOBS_DIR, ensure_dirs, load_config, save_config
from core.exporter import burn_subtitles_to_video, generate_ass, generate_srt
from core.transcriber import transcribe_and_align
from core.transliterator import transliterate_words

BASE_DIR = Path(__file__).resolve().parent.parent
UI_DIR = BASE_DIR / "ui"

app = FastAPI(title="Hinglish Caption Studio")
app.mount("/static", StaticFiles(directory=str(UI_DIR)), name="static")

# In-memory job store (backed by job dir on disk)
JOBS: Dict[str, Dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()

# Optional reference to pywebview window for native file dialogs
WEBVIEW_WINDOW = None


def set_webview_window(win: Any) -> None:
    global WEBVIEW_WINDOW
    WEBVIEW_WINDOW = win


class PathPayload(BaseModel):
    path: str


class ConfigPayload(BaseModel):
    engine_mode: Optional[str] = None
    use_ai_transliteration: Optional[bool] = None
    api_base_url: Optional[str] = None
    api_key: Optional[str] = None
    audio_model: Optional[str] = None
    api_model: Optional[str] = None
    whisper_model: Optional[str] = None
    whisper_language: Optional[str] = None
    default_style: Optional[Dict[str, Any]] = None


class WordsPayload(BaseModel):
    words: List[Dict[str, Any]]


class ExportPayload(BaseModel):
    style: Dict[str, Any]
    save_as_dialog: bool = True
    export_srt: bool = True


class OpenFolderPayload(BaseModel):
    path: str


def _create_job_from_path(video_path: str) -> Dict[str, Any]:
    ensure_dirs()
    vp = Path(video_path)
    if not vp.exists() or not vp.is_file():
        raise HTTPException(status_code=404, detail="Video file not found")

    meta = probe_video(str(vp))
    if not meta.get("has_audio"):
        raise HTTPException(status_code=400, detail="This video has no audio track to transcribe.")

    job_id = uuid.uuid4().hex[:12]
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    job = {
        "job_id": job_id,
        "job_dir": str(job_dir),
        "video_path": str(vp.resolve()),
        "meta": meta,
        "status": "ready",  # ready | processing | done | error
        "progress": 0,
        "message": "Video loaded. Ready to generate Hinglish captions.",
        "words": [],
        "transliteration_method": None,
        "ai_error": None,
        "error": None,
        "export_status": "idle",  # idle | exporting | done | error
        "export_progress": 0,
        "export_message": "",
        "export_path": None,
        "srt_path": None,
        "ass_path": None,
        "export_error": None,
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
    return job


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_file = UI_DIR / "index.html"
    return HTMLResponse(content=html_file.read_text(encoding="utf-8"))


@app.get("/api/config")
def api_get_config() -> Dict[str, Any]:
    return load_config()


@app.post("/api/config")
def api_save_config(payload: ConfigPayload) -> Dict[str, Any]:
    cfg = load_config()
    data = payload.model_dump(exclude_none=True)
    for k, v in data.items():
        if k == "default_style" and isinstance(v, dict):
            cfg["default_style"].update(v)
        else:
            cfg[k] = v
    return save_config(cfg)


@app.post("/api/test-api")
def api_test_connection(payload: Optional[ConfigPayload] = None) -> Dict[str, Any]:
    cfg = load_config()
    if payload:
        for k, v in payload.model_dump(exclude_none=True).items():
            cfg[k] = v

    api_base = (cfg.get("api_base_url") or "").rstrip("/")
    api_key = (cfg.get("api_key") or "").strip()
    api_model = (cfg.get("api_model") or "deepseek-v4.1-flash").strip()

    if not api_base or not api_key:
        return {"ok": False, "detail": "API URL or Key is empty."}

    try:
        r = requests.post(
            f"{api_base}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": api_model,
                "messages": [{"role": "user", "content": "Convert to Roman Urdu: آج موسم بہت اچھا ہے"}],
                "temperature": 0.1,
            },
            timeout=20,
        )
        if r.status_code != 200:
            return {"ok": False, "detail": f"HTTP {r.status_code}: {r.text[:250]}"}
        reply = r.json()["choices"][0]["message"]["content"].strip()
        return {"ok": True, "sample": reply, "model": api_model}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)}


@app.post("/api/pick-video")
def api_pick_video() -> Dict[str, Any]:
    if WEBVIEW_WINDOW is None:
        raise HTTPException(status_code=400, detail="Native picker unavailable in browser mode; use drag & drop.")
    import webview

    result = WEBVIEW_WINDOW.create_file_dialog(
        webview.OPEN_DIALOG,
        allow_multiple=False,
        file_types=(
            "Video Files (*.mp4;*.mov;*.mkv;*.avi;*.webm;*.m4v)",
            "All files (*.*)",
        ),
    )
    if not result:
        return {"cancelled": True}

    selected = result[0] if isinstance(result, (list, tuple)) else result
    job = _create_job_from_path(selected)
    return {"cancelled": False, "job": job}


@app.post("/api/load-path")
def api_load_path(payload: PathPayload) -> Dict[str, Any]:
    job = _create_job_from_path(payload.path)
    return {"job": job}


@app.post("/api/upload")
async def api_upload_video(file: UploadFile = File(...)) -> Dict[str, Any]:
    ensure_dirs()
    job_id = uuid.uuid4().hex[:12]
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    safe_name = Path(file.filename or "video.mp4").name
    dest = job_dir / safe_name
    with open(dest, "wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)

    try:
        meta = probe_video(str(dest))
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=f"Invalid video file: {exc}")

    if not meta.get("has_audio"):
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="This video has no audio track to transcribe.")

    job = {
        "job_id": job_id,
        "job_dir": str(job_dir),
        "video_path": str(dest.resolve()),
        "meta": meta,
        "status": "ready",
        "progress": 0,
        "message": "Video uploaded. Ready to generate Hinglish captions.",
        "words": [],
        "transliteration_method": None,
        "ai_error": None,
        "error": None,
        "export_status": "idle",
        "export_progress": 0,
        "export_message": "",
        "export_path": None,
        "srt_path": None,
        "ass_path": None,
        "export_error": None,
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
    return {"job": job}


@app.get("/api/video/{job_id}")
def api_stream_video(job_id: str, request: Request):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    video_path = Path(job["video_path"])
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video missing")

    file_size = video_path.stat().st_size
    content_type, _ = mimetypes.guess_type(str(video_path))
    if not content_type:
        content_type = "video/mp4"

    range_header = request.headers.get("range")
    if range_header:
        byte_range = range_header.replace("bytes=", "").split("-")
        start = int(byte_range[0]) if byte_range[0] else 0
        end = int(byte_range[1]) if len(byte_range) > 1 and byte_range[1] else file_size - 1
        end = min(end, file_size - 1)
        chunk_size = end - start + 1

        def iterfile():
            with open(video_path, "rb") as f:
                f.seek(start)
                remaining = chunk_size
                while remaining > 0:
                    read_len = min(1024 * 512, remaining)
                    data = f.read(read_len)
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(chunk_size),
        }
        return StreamingResponse(iterfile(), status_code=206, media_type=content_type, headers=headers)

    return FileResponse(str(video_path), media_type=content_type, headers={"Accept-Ranges": "bytes"})


@app.get("/api/jobs/{job_id}")
def api_get_job(job_id: str) -> Dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return dict(job)


@app.post("/api/jobs/{job_id}/generate")
def api_generate_captions(job_id: str) -> Dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job["status"] == "processing":
            return {"status": "already_running"}
        job["status"] = "processing"
        job["progress"] = 5
        job["message"] = "Extracting 16kHz audio track..."
        job["error"] = None

    cfg = load_config()

    def worker():
        try:
            def update_progress(pct: int, msg: str):
                with JOBS_LOCK:
                    if job_id in JOBS:
                        JOBS[job_id]["progress"] = pct
                        JOBS[job_id]["message"] = msg

            wav_path = str(Path(job["job_dir"]) / "audio_16k.wav")
            extract_audio_wav(job["video_path"], wav_path)

            result = transcribe_and_align(wav_path, cfg, on_progress=update_progress)

            with JOBS_LOCK:
                JOBS[job_id]["words"] = result["words"]
                JOBS[job_id]["transliteration_method"] = result["transliteration_method"]
                JOBS[job_id]["ai_error"] = result.get("ai_error")
                JOBS[job_id]["status"] = "done"
                JOBS[job_id]["progress"] = 100
                method_label = (
                    "AI Hinglish + Whisper Sync"
                    if result["transliteration_method"] == "routeapi"
                    else "Offline Roman Urdu + Whisper Sync"
                )
                JOBS[job_id]["message"] = f"Generated {len(result['words'])} synced words ({method_label})."
        except Exception as exc:
            with JOBS_LOCK:
                if job_id in JOBS:
                    JOBS[job_id]["status"] = "error"
                    JOBS[job_id]["error"] = str(exc)
                    JOBS[job_id]["message"] = f"Error: {exc}"

    threading.Thread(target=worker, daemon=True).start()
    return {"status": "started"}


@app.post("/api/jobs/{job_id}/retransliterate")
def api_retransliterate(job_id: str) -> Dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        words = list(job.get("words") or [])

    if not words:
        raise HTTPException(status_code=400, detail="No words to convert yet.")

    cfg = load_config()
    res = transliterate_words(words, cfg)
    with JOBS_LOCK:
        JOBS[job_id]["words"] = res["words"]
        JOBS[job_id]["transliteration_method"] = res["method"]
        JOBS[job_id]["ai_error"] = res.get("ai_error")
    return {"words": res["words"], "method": res["method"], "ai_error": res.get("ai_error")}


@app.put("/api/jobs/{job_id}/words")
def api_update_words(job_id: str, payload: WordsPayload) -> Dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        cleaned = []
        for idx, w in enumerate(payload.words):
            s = max(0.0, float(w.get("start", 0.0)))
            e = max(s + 0.05, float(w.get("end", s + 0.1)))
            cleaned.append(
                {
                    "id": idx,
                    "raw": str(w.get("raw", w.get("text", ""))),
                    "text": str(w.get("text", "")).strip(),
                    "start": round(s, 3),
                    "end": round(e, 3),
                }
            )
        job["words"] = cleaned
    return {"ok": True, "count": len(cleaned)}


@app.post("/api/jobs/{job_id}/export")
def api_export_video(job_id: str, payload: ExportPayload) -> Dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job["export_status"] == "exporting":
            return {"status": "already_running"}
        words = list(job.get("words") or [])

    if not words:
        raise HTTPException(status_code=400, detail="Generate captions before exporting.")

    src_video = Path(job["video_path"])
    default_name = f"{src_video.stem}_hinglish_captions.mp4"
    default_dir = src_video.parent
    # If uploaded via drag & drop into temp job dir, default output to user's Videos/Downloads folder
    if str(JOBS_DIR) in str(default_dir):
        videos_dir = Path.home() / "Videos"
        default_dir = videos_dir if videos_dir.exists() else Path.home() / "Downloads"
        default_dir.mkdir(parents=True, exist_ok=True)

    output_path = str(default_dir / default_name)

    if payload.save_as_dialog and WEBVIEW_WINDOW is not None:
        import webview

        chosen = WEBVIEW_WINDOW.create_file_dialog(
            webview.SAVE_DIALOG,
            directory=str(default_dir),
            save_filename=default_name,
            file_types=("MP4 Video (*.mp4)",),
        )
        if not chosen:
            return {"cancelled": True}
        output_path = chosen[0] if isinstance(chosen, (list, tuple)) else chosen
        if not output_path.lower().endswith(".mp4"):
            output_path += ".mp4"

    with JOBS_LOCK:
        JOBS[job_id]["export_status"] = "exporting"
        JOBS[job_id]["export_progress"] = 2
        JOBS[job_id]["export_message"] = "Preparing ASS & SRT subtitle files..."
        JOBS[job_id]["export_error"] = None

    meta = job["meta"]
    style = payload.style

    def export_worker():
        try:
            job_dir = Path(job["job_dir"])
            ass_path = job_dir / "captions.ass"
            ass_text = generate_ass(
                words,
                style,
                video_width=int(meta.get("width", 1080)),
                video_height=int(meta.get("height", 1920)),
            )
            ass_path.write_text(ass_text, encoding="utf-8")

            srt_out_path = None
            if payload.export_srt:
                srt_text = generate_srt(
                    words,
                    words_per_line=int(style.get("words_per_line", 4)),
                    uppercase=bool(style.get("uppercase", False)),
                )
                srt_target = Path(output_path).with_suffix(".srt")
                srt_target.write_text(srt_text, encoding="utf-8")
                srt_out_path = str(srt_target)

            def on_prog(pct: int, msg: str):
                with JOBS_LOCK:
                    if job_id in JOBS:
                        JOBS[job_id]["export_progress"] = pct
                        JOBS[job_id]["export_message"] = msg

            final_mp4 = burn_subtitles_to_video(
                input_video=job["video_path"],
                ass_path=str(ass_path),
                output_video=output_path,
                duration=float(meta.get("duration") or 60.0),
                on_progress=on_prog,
            )

            with JOBS_LOCK:
                JOBS[job_id]["export_status"] = "done"
                JOBS[job_id]["export_progress"] = 100
                JOBS[job_id]["export_message"] = f"Saved to {Path(final_mp4).name}"
                JOBS[job_id]["export_path"] = final_mp4
                JOBS[job_id]["srt_path"] = srt_out_path
                JOBS[job_id]["ass_path"] = str(ass_path)
        except Exception as exc:
            with JOBS_LOCK:
                if job_id in JOBS:
                    JOBS[job_id]["export_status"] = "error"
                    JOBS[job_id]["export_error"] = str(exc)
                    JOBS[job_id]["export_message"] = f"Export failed: {exc}"

    threading.Thread(target=export_worker, daemon=True).start()
    return {"cancelled": False, "status": "started", "output_path": output_path}


@app.post("/api/open-folder")
def api_open_folder(payload: OpenFolderPayload) -> Dict[str, Any]:
    target = Path(payload.path)
    if target.exists():
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", str(target)])
        return {"ok": True}
    return {"ok": False}
