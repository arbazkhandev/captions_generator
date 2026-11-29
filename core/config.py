import json
from pathlib import Path
from typing import Any, Dict

APP_DIR = Path.home() / ".hinglish_caption_studio"
CONFIG_PATH = APP_DIR / "config.json"
JOBS_DIR = APP_DIR / "jobs"

DEFAULT_CONFIG: Dict[str, Any] = {
    "engine_mode": "cloud_audio",  # "cloud_audio" | "local_whisper"
    "use_ai_transliteration": True,
    "api_base_url": "https://api.routeapi.ai/v1",
    "api_key": "sk-nEOwskp1THLVvvkcZOnhFi1hXN5hrlf6DWiA3jxWGc9TmMOp",
    "audio_model": "gemini-3.5-flash",
    "api_model": "deepseek-v4.1-flash",
    "whisper_model": "base",
    "whisper_language": "ur",
    "compute_type": "int8",
    "default_style": {
        "preset": "tiktok_highlight",
        "display_mode": "phrase_highlight",
        "words_per_line": 4,
        "font_name": "Arial",
        "font_size": 52,
        "text_color": "#FFFFFF",
        "highlight_color": "#FFE600",
        "outline_color": "#000000",
        "outline_width": 4,
        "bg_enabled": False,
        "bg_color": "#000000",
        "bg_opacity": 0.65,
        "position": "bottom",
        "margin_v": 140,
        "uppercase": False,
        "bold": True,
    },
}


def ensure_dirs() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    JOBS_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> Dict[str, Any]:
    ensure_dirs()
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            merged = dict(DEFAULT_CONFIG)
            for k, v in saved.items():
                if k == "default_style" and isinstance(v, dict):
                    style = dict(DEFAULT_CONFIG["default_style"])
                    style.update(v)
                    merged["default_style"] = style
                else:
                    merged[k] = v
            return merged
        except Exception:
            pass
    return json.loads(json.dumps(DEFAULT_CONFIG))


def save_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    ensure_dirs()
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    return cfg
