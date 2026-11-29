# Hinglish Caption Studio

Desktop application for Windows that turns **Urdu voiceover videos** (60 seconds to 2+ minutes) into **exact word-synchronized Roman Urdu / Hinglish captions** and exports burned-in MP4 videos + `.srt` files.

## Features
- **Exact Word-Level Synchronization:** Uses local `faster-whisper` (`word_timestamps=True`, `vad_filter=True`) to lock every spoken word to its exact millisecond timestamp.
- **Natural Roman Urdu / Hinglish Conversion:**
  - Uses your RouteAPI / OpenAI-compatible LLM (`deepseek-v4.1-flash`, `qwen3.8-flash`, `gpt-5.4`, etc.) with strict 1-to-1 word index alignment so timestamps never drift.
  - **Works Offline Too:** Includes a built-in Urdu & Devanagari → Roman Urdu dictionary + phonetic fallback if you skip the API or go offline.
- **Live WYSIWYG Preview & Word Editor:** Watch your video with real-time highlighted captions, click any word to jump to that millisecond, edit spelling, or shift timing by ±50ms.
- **Reels / TikTok / Shorts Presets:** `TikTok Pop`, `Hormozi 1-Word`, `Clean Box`, `Neon Mint`, and `Classic`, with full control over colors, font, outline, background box, and position.
- **One-Click MP4 + SRT Export:** Burns styled `.ass` subtitles directly into `.mp4` using FFmpeg alongside an `.srt` file.

## How to Launch
Double-click **`launch.bat`** or run:
```powershell
.\.venv\Scripts\python.exe app.py
```
