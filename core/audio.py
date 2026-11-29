import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _creation_flags() -> int:
    # Hide console window on Windows when invoking ffmpeg/ffprobe
    return subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0


def probe_video(video_path: str) -> Dict[str, Any]:
    """Return video metadata (duration, width, height, fps, has_audio)."""
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        creationflags=_creation_flags(),
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {res.stderr.strip()}")

    data = json.loads(res.stdout or "{}")
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    width, height, fps = 1080, 1920, 30.0
    has_audio = False
    has_video = False

    for s in streams:
        if s.get("codec_type") == "video" and not has_video:
            has_video = True
            width = int(s.get("width") or 1080)
            height = int(s.get("height") or 1920)
            for sd in s.get("side_data_list", []):
                rot = abs(int(sd.get("rotation", 0) or 0))
                if rot in (90, 270):
                    width, height = height, width
            tags = s.get("tags", {})
            if "rotate" in tags:
                try:
                    rot = abs(int(tags["rotate"]))
                    if rot in (90, 270):
                        width, height = height, width
                except ValueError:
                    pass

            rate = s.get("r_frame_rate", "30/1")
            if "/" in rate:
                num, den = rate.split("/", 1)
                if float(den) > 0:
                    fps = round(float(num) / float(den), 2)
        elif s.get("codec_type") == "audio":
            has_audio = True

    duration = float(fmt.get("duration") or 0.0)
    return {
        "duration": duration,
        "width": width,
        "height": height,
        "fps": fps,
        "has_audio": has_audio,
        "has_video": has_video,
        "filename": Path(video_path).name,
    }


def extract_audio_wav(video_path: str, out_wav_path: str) -> str:
    """Extract 16kHz mono PCM WAV audio from video."""
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "16000",
        "-ac",
        "1",
        str(out_wav_path),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        creationflags=_creation_flags(),
    )
    if res.returncode != 0:
        raise RuntimeError(f"Audio extraction failed: {res.stderr[-500:]}")
    return str(out_wav_path)


def get_audio_duration(audio_path: str) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        creationflags=_creation_flags(),
    )
    try:
        return float((res.stdout or "0").strip())
    except ValueError:
        return 0.0


def detect_speech_segments(
    wav_path: str,
    noise_db: int = -35,
    min_silence_s: float = 0.25,
    max_chunk_s: float = 14.0,
) -> List[Tuple[float, float]]:
    """
    Use FFmpeg silencedetect to find exact acoustic speech islands (start, end),
    then group nearby islands up to max_chunk_s without crossing long silences.
    """
    total_dur = get_audio_duration(wav_path)
    if total_dur <= 0:
        return []

    cmd = [
        "ffmpeg",
        "-i",
        str(wav_path),
        "-af",
        f"silencedetect=noise={noise_db}dB:d={min_silence_s}",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_creation_flags(),
    )

    silences: List[Tuple[float, float]] = []
    cur_start = None
    for line in (res.stderr or "").splitlines():
        m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m_start:
            cur_start = float(m_start.group(1))
            continue
        m_end = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m_end:
            end_val = float(m_end.group(1))
            s_val = cur_start if cur_start is not None else 0.0
            silences.append((s_val, end_val))
            cur_start = None
    if cur_start is not None:
        silences.append((cur_start, total_dur))

    # Invert silences to speech islands
    islands: List[Tuple[float, float]] = []
    pos = 0.0
    for s_start, s_end in silences:
        if s_start - pos > 0.12:
            islands.append((max(0.0, pos - 0.03), min(total_dur, s_start + 0.03)))
        pos = max(pos, s_end)
    if total_dur - pos > 0.12:
        islands.append((max(0.0, pos - 0.03), total_dur))

    if not islands:
        islands = [(0.0, total_dur)]

    # Merge tiny gaps while keeping chunks <= max_chunk_s
    chunks: List[Tuple[float, float]] = []
    cur_s, cur_e = islands[0]
    for nxt_s, nxt_e in islands[1:]:
        gap = nxt_s - cur_e
        if gap <= 0.45 and (nxt_e - cur_s) <= max_chunk_s:
            cur_e = nxt_e
        else:
            chunks.append((round(cur_s, 3), round(cur_e, 3)))
            cur_s, cur_e = nxt_s, nxt_e
    chunks.append((round(cur_s, 3), round(cur_e, 3)))

    # If any single continuous speech chunk is > max_chunk_s, split safely into ~max_chunk_s slices
    final_chunks: List[Tuple[float, float]] = []
    for cs, ce in chunks:
        if ce - cs <= max_chunk_s + 2.0:
            final_chunks.append((cs, ce))
        else:
            t = cs
            while t < ce:
                t_end = min(ce, t + max_chunk_s)
                final_chunks.append((round(t, 3), round(t_end, 3)))
                t = t_end
    return final_chunks


def slice_audio_mp3(wav_path: str, start_s: float, end_s: float, out_mp3_path: str) -> str:
    """Slice a clean 16kHz mono MP3 segment for fast cloud audio alignment."""
    dur = max(0.2, end_s - start_s)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start_s:.3f}",
        "-t",
        f"{dur:.3f}",
        "-i",
        str(wav_path),
        "-acodec",
        "libmp3lame",
        "-ar",
        "16000",
        "-ac",
        "1",
        "-b:a",
        "48k",
        str(out_mp3_path),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        creationflags=_creation_flags(),
    )
    if res.returncode != 0:
        raise RuntimeError(f"Audio slice failed: {res.stderr[-400:]}")
    return str(out_mp3_path)
