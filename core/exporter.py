import collections
import os
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


def _creation_flags() -> int:
    return subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0


def hex_to_ass_color(hex_color: str, opacity: float = 1.0) -> str:
    """Convert #RRGGBB + opacity (0..1) into ASS &HAABBGGRR format."""
    c = (hex_color or "#FFFFFF").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        c = "FFFFFF"
    r = int(c[0:2], 16)
    g = int(c[2:4], 16)
    b = int(c[4:6], 16)
    alpha = max(0, min(255, int(round((1.0 - max(0.0, min(1.0, opacity))) * 255))))
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def format_ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    cs_total = int(round(seconds * 100))
    cs = cs_total % 100
    s_total = cs_total // 100
    s = s_total % 60
    m_total = s_total // 60
    m = m_total % 60
    h = m_total // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def format_srt_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    ms_total = int(round(seconds * 1000))
    ms = ms_total % 1000
    s_total = ms_total // 1000
    s = s_total % 60
    m_total = s_total // 60
    m = m_total % 60
    h = m_total // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def group_words_into_phrases(
    words: List[Dict[str, Any]],
    words_per_line: int = 4,
    max_gap: float = 0.55,
) -> List[List[Dict[str, Any]]]:
    """Group timestamped words into natural caption phrases without crossing pauses."""
    words_per_line = max(1, int(words_per_line or 4))
    phrases: List[List[Dict[str, Any]]] = []
    current: List[Dict[str, Any]] = []

    for w in words:
        text = (w.get("text") or "").strip()
        if not text:
            continue
        if current:
            gap = float(w["start"]) - float(current[-1]["end"])
            prev_text = (current[-1].get("text") or "").strip()
            ends_sentence = prev_text.endswith((".", "?", "!"))
            if len(current) >= words_per_line or gap > max_gap or ends_sentence:
                phrases.append(current)
                current = []
        current.append(w)

    if current:
        phrases.append(current)
    return phrases


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def generate_ass(
    words: List[Dict[str, Any]],
    style: Dict[str, Any],
    video_width: int,
    video_height: int,
) -> str:
    """Generate pixel-accurate ASS subtitle script matching the live UI preview."""
    w = max(320, int(video_width or 1080))
    h = max(320, int(video_height or 1920))
    scale = min(w, h) / 1080.0

    font_name = style.get("font_name", "Arial") or "Arial"
    font_size = max(18, int(round(float(style.get("font_size", 52)) * scale)))
    outline_w = max(0.0, round(float(style.get("outline_width", 4)) * scale, 1))
    bold_flag = -1 if style.get("bold", True) else 0
    uppercase = bool(style.get("uppercase", False))

    primary_ass = hex_to_ass_color(style.get("text_color", "#FFFFFF"), 1.0)
    highlight_ass = hex_to_ass_color(style.get("highlight_color", "#FFE600"), 1.0)
    outline_ass = hex_to_ass_color(style.get("outline_color", "#000000"), 1.0)

    bg_enabled = bool(style.get("bg_enabled", False))
    bg_opacity = float(style.get("bg_opacity", 0.65))
    if bg_enabled:
        back_ass = hex_to_ass_color(style.get("bg_color", "#000000"), bg_opacity)
        border_style = 3  # Opaque box
        shadow_depth = 0
        box_pad = max(outline_w, round(10 * scale, 1))
    else:
        back_ass = hex_to_ass_color("#000000", 0.6)
        border_style = 1  # Outline + subtle drop shadow
        shadow_depth = round(2 * scale, 1)
        box_pad = outline_w

    pos = style.get("position", "bottom")
    if pos == "top":
        alignment = 8
    elif pos == "center":
        alignment = 5
    else:
        alignment = 2

    margin_v = max(20, int(round(float(style.get("margin_v", 140)) * (h / 1920.0))))
    margin_lr = max(24, int(round(48 * (w / 1080.0))))

    header = f"""[Script Info]
Title: Hinglish Caption Studio
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 1
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary_ass},{highlight_ass},{outline_ass},{back_ass},{bold_flag},0,0,0,100,100,0,0,{border_style},{box_pad},{shadow_depth},{alignment},{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    display_mode = style.get("display_mode", "phrase_highlight")
    words_per_line = int(style.get("words_per_line", 4))

    events: List[str] = []

    def fmt_word(t: str) -> str:
        t = t.strip()
        if uppercase:
            t = t.upper()
        return _escape_ass_text(t)

    if display_mode == "word_by_word":
        for word in words:
            txt = fmt_word(word.get("text", ""))
            if not txt:
                continue
            s = format_ass_time(word["start"])
            e = format_ass_time(word["end"])
            # Pop subtle scale animation on word entry
            line = f"{{\\c{highlight_ass}\\t(0,70,\\fscx108\\fscy108)\\t(70,150,\\fscx100\\fscy100)}}{txt}"
            events.append(f"Dialogue: 0,{s},{e},Default,,0,0,0,,{line}")

    elif display_mode == "classic_phrase":
        phrases = group_words_into_phrases(words, words_per_line=words_per_line)
        for phrase in phrases:
            s = format_ass_time(phrase[0]["start"])
            e = format_ass_time(phrase[-1]["end"])
            txt = " ".join(fmt_word(wd["text"]) for wd in phrase)
            events.append(f"Dialogue: 0,{s},{e},Default,,0,0,0,,{txt}")

    else:
        # "phrase_highlight" - exact word-by-word highlight inside the phrase
        phrases = group_words_into_phrases(words, words_per_line=words_per_line)
        for phrase in phrases:
            for i, active_word in enumerate(phrase):
                seg_start = float(active_word["start"])
                # Hold phrase cleanly across tiny intra-phrase gaps (<0.25s) so captions never flicker
                if i + 1 < len(phrase):
                    next_start = float(phrase[i + 1]["start"])
                    gap = next_start - float(active_word["end"])
                    seg_end = next_start if 0 <= gap <= 0.25 else float(active_word["end"])
                else:
                    seg_end = float(active_word["end"])

                if seg_end <= seg_start:
                    seg_end = seg_start + 0.06

                parts: List[str] = []
                for j, wd in enumerate(phrase):
                    wtxt = fmt_word(wd["text"])
                    if j == i:
                        parts.append(f"{{\\c{highlight_ass}}}{wtxt}{{\\c{primary_ass}}}")
                    else:
                        parts.append(wtxt)
                rendered = " ".join(parts)
                events.append(
                    f"Dialogue: 0,{format_ass_time(seg_start)},{format_ass_time(seg_end)},Default,,0,0,0,,{rendered}"
                )

                # If there was a longer pause (>0.25s) within the phrase, show unhighlighted phrase during pause
                if i + 1 < len(phrase):
                    next_start = float(phrase[i + 1]["start"])
                    if next_start - float(active_word["end"]) > 0.25:
                        plain = " ".join(fmt_word(wd["text"]) for wd in phrase)
                        events.append(
                            f"Dialogue: 0,{format_ass_time(active_word['end'])},{format_ass_time(next_start)},Default,,0,0,0,,{plain}"
                        )

    return header + "\n".join(events) + "\n"


def generate_srt(words: List[Dict[str, Any]], words_per_line: int = 4, uppercase: bool = False) -> str:
    phrases = group_words_into_phrases(words, words_per_line=words_per_line)
    blocks: List[str] = []
    for idx, phrase in enumerate(phrases, start=1):
        s = format_srt_time(phrase[0]["start"])
        e = format_srt_time(phrase[-1]["end"])
        txt = " ".join((wd.get("text") or "").strip() for wd in phrase)
        if uppercase:
            txt = txt.upper()
        blocks.append(f"{idx}\n{s} --> {e}\n{txt}\n")
    return "\n".join(blocks)


def burn_subtitles_to_video(
    input_video: str,
    ass_path: str,
    output_video: str,
    duration: float,
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> str:
    """Burn ASS subtitles into MP4 using FFmpeg with real-time progress updates."""
    ass_file = Path(ass_path)
    out_file = Path(output_video)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    # Use relative filename with cwd=ass_file.parent to avoid Windows drive colon escaping issues in libass
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(Path(input_video).resolve()),
        "-vf",
        f"ass={ass_file.name}",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "-progress",
        "pipe:1",
        "-nostats",
        str(out_file.resolve()),
    ]

    if on_progress:
        on_progress(5, "Starting FFmpeg video encoder...")

    proc = subprocess.Popen(
        cmd,
        cwd=str(ass_file.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=_creation_flags(),
    )

    stderr_lines: collections.deque = collections.deque(maxlen=120)

    def _drain_stderr() -> None:
        if not proc.stderr:
            return
        try:
            for err_line in iter(proc.stderr.readline, ""):
                stderr_lines.append(err_line)
        except Exception:
            pass

    stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
    stderr_thread.start()

    if proc.stdout:
        for line in iter(proc.stdout.readline, ""):
            line = line.strip()
            if line.startswith("out_time_us=") and duration > 0 and on_progress:
                try:
                    us = int(line.split("=", 1)[1])
                    sec = us / 1_000_000.0
                    pct = min(98, max(5, int((sec / duration) * 95)))
                    on_progress(pct, f"Rendering video: {sec:.1f}s / {duration:.1f}s")
                except ValueError:
                    pass

    ret = proc.wait()
    stderr_thread.join(timeout=2.0)
    if ret != 0:
        stderr_out = "".join(stderr_lines)
        raise RuntimeError(f"FFmpeg export failed: {stderr_out[-600:]}")

    if on_progress:
        on_progress(100, "Export complete!")
    return str(out_file.resolve())
