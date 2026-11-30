import base64
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from core.audio import detect_speech_segments, get_audio_duration, slice_audio_mp3
from core.transliterator import transliterate_words

_MODEL_LOCK = threading.Lock()
_MODEL_CACHE: Dict[Tuple[str, str], Any] = {}


def _has_cached_whisper_model(model_size: str) -> bool:
    hub_dir = Path.home() / ".cache" / "huggingface" / "hub" / f"models--Systran--faster-whisper-{model_size}" / "snapshots"
    if not hub_dir.exists():
        return False
    for snap in hub_dir.iterdir():
        model_bin = snap / "model.bin"
        if model_bin.exists() and model_bin.stat().st_size > 1_000_000:
            return True
    return False


def get_whisper_model(model_size: str = "base", compute_type: str = "int8"):
    from faster_whisper import WhisperModel

    resolved_size = model_size
    if not _has_cached_whisper_model(resolved_size):
        for cand in ("small", "base", "tiny", "medium"):
            if _has_cached_whisper_model(cand):
                resolved_size = cand
                break

    key = (resolved_size, compute_type)
    with _MODEL_LOCK:
        if key not in _MODEL_CACHE:
            _MODEL_CACHE[key] = WhisperModel(
                resolved_size,
                device="cpu",
                compute_type=compute_type,
            )
        return _MODEL_CACHE[key]


def _sanitize_word_timings(raw_words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Ensure every word has clean, monotonic, non-overlapping timestamps."""
    cleaned: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_words):
        text = (item.get("text") or item.get("raw") or "").strip()
        raw = (item.get("raw") or text).strip()
        if not text:
            continue
        start = max(0.0, float(item.get("start", 0.0)))
        end = max(start + 0.06, float(item.get("end", start + 0.1)))

        if cleaned:
            prev = cleaned[-1]
            if start < prev["end"]:
                mid = round((prev["end"] + start) / 2.0, 3)
                prev["end"] = max(prev["start"] + 0.05, min(prev["end"], mid))
                start = max(prev["end"], start)
                end = max(start + 0.06, end)

        cleaned.append(
            {
                "id": len(cleaned),
                "raw": raw,
                "text": text,
                "start": round(start, 3),
                "end": round(end, 3),
            }
        )
    return cleaned


def _extract_json_array(text: str) -> List[Dict[str, Any]]:
    text = (text or "").strip()
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    m = re.search(r"\[[\s\S]*\]", text)
    if m:
        try:
            data = json.loads(m.group(0))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def _transcribe_cloud_chunk(
    chunk_idx: int,
    mp3_path: str,
    seg_start: float,
    seg_end: float,
    cfg: Dict[str, Any],
) -> List[Dict[str, Any]]:
    seg_dur = max(0.2, seg_end - seg_start)
    b64 = base64.b64encode(Path(mp3_path).read_bytes()).decode("ascii")

    api_base = (cfg.get("api_base_url") or "https://api.routeapi.ai/v1").rstrip("/")
    api_key = (cfg.get("api_key") or "").strip()
    audio_model = (cfg.get("audio_model") or "gemini-3.5-flash").strip()

    prompt = (
        f"This audio clip is {seg_dur:.2f} seconds long (from 0.00s to {seg_dur:.2f}s) and contains spoken Urdu (possibly with English words). "
        "Transcribe EVERY spoken word in exact chronological order into natural Pakistani/Indian Roman Urdu / Hinglish (Latin alphabet).\n\n"
        "CRITICAL TIMING RULES:\n"
        f"- Output ONLY a valid JSON array of objects, each with keys: \"text\" (Roman Urdu/Hinglish word), \"raw\" (Urdu script word), \"start\" (float seconds within 0.00..{seg_dur:.2f}), \"end\" (float seconds within 0.00..{seg_dur:.2f}).\n"
        "- The very first word starts right as speech begins in this clip (~0.00s) and the last word ends right as speech finishes (~" + f"{seg_dur:.2f}s).\n"
        "- Keep one spoken word per object so each word highlights at the exact instant it is spoken.\n"
        "- Use natural Hinglish spelling: e.g. Assalam, Alaikum, dosto, aaj, hum, video, bana, rahe, hain, subscribe, karein.\n"
        "- If the clip has only background noise/silence with no speech, return []."
    )

    candidates: List[str] = []
    for m in (audio_model, "gemini-3-flash-preview", "gemini-3.5-flash"):
        if m and m not in candidates:
            candidates.append(m)

    resp = None
    last_err: Optional[Exception] = None
    for model_name in candidates:
        for attempt in range(2):
            try:
                r = requests.post(
                    f"{api_base}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model_name,
                        "temperature": 0.0,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}},
                                ],
                            }
                        ],
                    },
                    timeout=90,
                )
                if r.status_code == 200:
                    resp = r
                    break
                last_err = RuntimeError(f"Cloud Audio API HTTP {r.status_code} ({model_name}): {r.text[:200]}")
                # Retry transient 404/429/5xx errors; fail fast on auth errors like 401/403
                if r.status_code in (401, 403):
                    raise last_err
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
                last_err = exc
            if attempt == 0:
                time.sleep(1.5)
        if resp is not None:
            break

    if resp is None:
        raise RuntimeError(str(last_err or "Cloud Audio API request failed"))

    content = resp.json()["choices"][0]["message"]["content"]
    items = _extract_json_array(content)
    if not items:
        return []

    # Calibrate timestamps onto the exact acoustic island [seg_start, seg_end]
    parsed: List[Dict[str, Any]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        txt = str(it.get("text") or "").strip()
        if not txt:
            continue
        raw = str(it.get("raw") or txt).strip()
        s = max(0.0, float(it.get("start", 0.0)))
        e = max(s + 0.06, float(it.get("end", s + 0.1)))
        parsed.append({"text": txt, "raw": raw, "start": s, "end": e})

    if not parsed:
        return []

    # Snap proportional span cleanly into [0, seg_dur] if model drifted past seg_dur
    ai_min = parsed[0]["start"]
    ai_max = parsed[-1]["end"]
    ai_span = max(0.1, ai_max - ai_min)
    # If clip was tightly trimmed to speech onset, gently normalize range into [0.02, seg_dur - 0.02]
    if ai_max > seg_dur * 1.05 or ai_min > 0.35:
        scale = (seg_dur - 0.04) / ai_span
        for p in parsed:
            p["start"] = 0.02 + (p["start"] - ai_min) * scale
            p["end"] = 0.02 + (p["end"] - ai_min) * scale

    out: List[Dict[str, Any]] = []
    for p in parsed:
        s = seg_start + max(0.0, min(seg_dur - 0.06, p["start"]))
        e = seg_start + max(p["start"] + 0.06, min(seg_dur, p["end"]))
        out.append({"text": p["text"], "raw": p["raw"], "start": s, "end": e})
    return out


def transcribe_cloud_audio(
    wav_path: str,
    cfg: Dict[str, Any],
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    api_key = (cfg.get("api_key") or "").strip()
    if not api_key:
        raise RuntimeError("API key is required for Cloud Audio Sync mode (or switch to Local Whisper in Settings).")

    duration = get_audio_duration(wav_path)
    if on_progress:
        on_progress(15, "Detecting exact speech boundaries (FFmpeg acoustic VAD)...")

    segments = detect_speech_segments(wav_path)
    if not segments:
        return {
            "language": "ur",
            "duration": duration,
            "words": [],
            "transliteration_method": "routeapi",
            "ai_error": None,
        }

    wav_dir = Path(wav_path).parent
    chunk_jobs: List[Tuple[int, str, float, float]] = []
    for idx, (cs, ce) in enumerate(segments):
        mp3_out = str(wav_dir / f"chunk_{idx:03d}.mp3")
        slice_audio_mp3(wav_path, cs, ce, mp3_out)
        chunk_jobs.append((idx, mp3_out, cs, ce))

    if on_progress:
        on_progress(30, f"Syncing {len(chunk_jobs)} speech segments via {cfg.get('audio_model', 'gemini-3.5-flash')}...")

    results_by_idx: Dict[int, List[Dict[str, Any]]] = {}
    completed = 0
    total = len(chunk_jobs)

    with ThreadPoolExecutor(max_workers=min(2, total)) as pool:
        future_map = {
            pool.submit(_transcribe_cloud_chunk, idx, mp3, cs, ce, cfg): idx
            for idx, mp3, cs, ce in chunk_jobs
        }
        for fut in as_completed(future_map):
            idx = future_map[fut]
            results_by_idx[idx] = fut.result()
            completed += 1
            if on_progress:
                pct = 30 + int((completed / total) * 62)
                on_progress(pct, f"Aligned speech segment {completed}/{total}...")

    merged: List[Dict[str, Any]] = []
    for idx in range(total):
        merged.extend(results_by_idx.get(idx, []))

    final_words = _sanitize_word_timings(merged)
    if on_progress:
        on_progress(96, "Finalizing exact word synchronization...")

    return {
        "language": "ur",
        "duration": duration,
        "words": final_words,
        "transliteration_method": "routeapi",
        "ai_error": None,
    }


def transcribe_local_whisper(
    wav_path: str,
    cfg: Dict[str, Any],
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    model_size = cfg.get("whisper_model", "base")
    compute_type = cfg.get("compute_type", "int8")
    language = cfg.get("whisper_language", "ur")
    if language == "auto":
        language = None

    if on_progress:
        on_progress(15, f"Loading local Whisper '{model_size}' model (downloads on first use)...")

    model = get_whisper_model(model_size=model_size, compute_type=compute_type)

    if on_progress:
        on_progress(30, "Transcribing Urdu voiceover & extracting word timestamps...")

    segments, info = model.transcribe(
        wav_path,
        language=language,
        task="transcribe",
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 250, "speech_pad_ms": 120},
        beam_size=5,
        condition_on_previous_text=True,
    )

    raw_words: List[Dict[str, Any]] = []
    duration = float(getattr(info, "duration", 0.0) or 0.0)

    for seg in segments:
        if duration > 0 and on_progress:
            pct = 30 + int(min(40, (seg.end / duration) * 40))
            on_progress(pct, f"Aligned speech up to {seg.end:.1f}s / {duration:.1f}s...")

        if getattr(seg, "words", None):
            for w in seg.words:
                raw_words.append({"raw": w.word, "start": w.start, "end": w.end})
        else:
            tokens = (seg.text or "").strip().split()
            if tokens:
                step = max(0.1, (seg.end - seg.start) / len(tokens))
                for idx, tok in enumerate(tokens):
                    raw_words.append(
                        {"raw": tok, "start": seg.start + idx * step, "end": seg.start + (idx + 1) * step}
                    )

    sanitized = _sanitize_word_timings(raw_words)
    if on_progress:
        on_progress(75, f"Converting {len(sanitized)} words to Roman Urdu / Hinglish...")

    trans_result = transliterate_words(
        sanitized,
        cfg,
        on_status=lambda msg: on_progress(82, msg) if on_progress else None,
    )
    if on_progress:
        on_progress(95, "Finalizing exact word synchronization...")

    return {
        "language": getattr(info, "language", language or "ur"),
        "duration": duration,
        "words": trans_result["words"],
        "transliteration_method": trans_result["method"],
        "ai_error": trans_result.get("ai_error"),
    }


def transcribe_and_align(
    wav_path: str,
    cfg: Dict[str, Any],
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """
    Primary: Cloud Audio Sync (RouteAPI).
    Automatic Backup: If API fails (limit/quota/key/network error), automatically falls back
    to 100% offline Local Whisper + Offline Roman Urdu without needing any AI API.
    """
    engine_mode = cfg.get("engine_mode", "cloud_audio")
    if engine_mode == "local_whisper":
        offline_cfg = dict(cfg)
        offline_cfg["use_ai_transliteration"] = False
        return transcribe_local_whisper(wav_path, offline_cfg, on_progress=on_progress)

    try:
        return transcribe_cloud_audio(wav_path, cfg, on_progress=on_progress)
    except Exception as exc:
        if on_progress:
            on_progress(12, "API unavailable — starting automatic offline backup (without AI API)...")
        offline_cfg = dict(cfg)
        offline_cfg["use_ai_transliteration"] = False
        result = transcribe_local_whisper(wav_path, offline_cfg, on_progress=on_progress)
        result["ai_error"] = str(exc)
        return result
