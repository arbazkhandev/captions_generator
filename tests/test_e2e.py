import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import asyncio
import subprocess
import edge_tts
from fastapi.testclient import TestClient

from backend.server import app
from core.config import load_config
from core.transliterator import offline_word_to_roman
from core.exporter import generate_ass, generate_srt, burn_subtitles_to_video
from core.audio import probe_video, extract_audio_wav
from core.transcriber import transcribe_and_align


async def make_sample_urdu_audio(out_mp3: Path) -> None:
    text = (
        "Assalam o Alaikum dosto! Aaj hum ek nayi video bana rahe hain "
        "jisme hum Urdu voiceover se exact Hinglish captions banayenge."
    )
    # Use Urdu script so edge-tts speaks natural Pakistani Urdu
    urdu_text = "السلام علیکم دوستو! آج ہم ایک نئی ویڈیو بنا رہے ہیں جس میں ہم اردو وائس اوور سے رومن اردو کیپشنز بنائیں گے۔"
    communicate = edge_tts.Communicate(urdu_text, "ur-PK-AsadNeural")
    await communicate.save(str(out_mp3))


def make_sample_video(audio_mp3: Path, out_mp4: Path) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=#111827:s=720x1280:r=30",
        "-i",
        str(audio_mp3),
        "-shortest",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, f"Sample video creation failed: {res.stderr}"


def main() -> None:
    scratch = ROOT / "tests" / "_artifacts"
    scratch.mkdir(parents=True, exist_ok=True)

    # 1. Test offline transliterator sanity
    assert offline_word_to_roman("آج") == "aaj"
    assert offline_word_to_roman("ویڈیو") == "video"
    assert offline_word_to_roman("سبسکرائب") == "subscribe"
    print("[PASS] Offline Roman Urdu transliterator check")

    # 2. Create real Urdu spoken video via edge-tts + FFmpeg
    mp3_path = scratch / "urdu_voice.mp3"
    mp4_path = scratch / "sample_urdu.mp4"
    asyncio.run(make_sample_urdu_audio(mp3_path))
    make_sample_video(mp3_path, mp4_path)
    meta = probe_video(str(mp4_path))
    assert meta["has_audio"] and meta["width"] == 720 and meta["height"] == 1280
    print(f"[PASS] Sample Urdu video created ({meta['duration']:.2f}s, {meta['width']}x{meta['height']})")

    # 3. Extract WAV & run Whisper + RouteAPI/Offline alignment
    wav_path = scratch / "audio_16k.wav"
    extract_audio_wav(str(mp4_path), str(wav_path))
    cfg = load_config()
    cfg["whisper_model"] = "base"  # fast for automated e2e test
    result = transcribe_and_align(str(wav_path), cfg)
    words = result["words"]
    assert len(words) >= 5, f"Expected >=5 words, got {len(words)}"
    print(f"[PASS] Transcribed {len(words)} synced words via {result['transliteration_method']}")
    for w in words:
        print(f"   [{w['start']:5.2f}s -> {w['end']:5.2f}s] {w['text']}  (raw: {w['raw']})")
        assert w["end"] > w["start"]

    # 4. Generate ASS + SRT & burn into MP4
    ass_path = scratch / "captions.ass"
    srt_path = scratch / "captions.srt"
    out_mp4 = scratch / "captioned_output.mp4"

    ass_text = generate_ass(words, cfg["default_style"], meta["width"], meta["height"])
    ass_path.write_text(ass_text, encoding="utf-8")
    srt_text = generate_srt(words)
    srt_path.write_text(srt_text, encoding="utf-8")

    burn_subtitles_to_video(str(mp4_path), str(ass_path), str(out_mp4), meta["duration"])
    assert out_mp4.exists() and out_mp4.stat().st_size > 10_000
    print(f"[PASS] Exported captioned MP4: {out_mp4} ({out_mp4.stat().st_size} bytes)")

    # 5. FastAPI endpoints smoke test
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 200 and "Hinglish Caption Studio" in r.text
    r = client.get("/api/config")
    assert r.status_code == 200
    r = client.post("/api/load-path", json={"path": str(mp4_path)})
    assert r.status_code == 200
    job_id = r.json()["job"]["job_id"]
    r = client.get(f"/api/video/{job_id}", headers={"Range": "bytes=0-1023"})
    assert r.status_code == 206
    print("[PASS] FastAPI server & Range streaming endpoints verified")


if __name__ == "__main__":
    main()
