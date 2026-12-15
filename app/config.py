"""Configuration loader and standalone runtime paths for ganitFlow."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
LESSONS_DIR = PROJECT_ROOT / "lessons"
TEMP_DIR = PROJECT_ROOT / "temp"

# Strictly load only the local project .env file so standalone deployments stay isolated
_LOCAL_ENV = PROJECT_ROOT / ".env"
if _LOCAL_ENV.exists():
    load_dotenv(_LOCAL_ENV, override=False)


@dataclass(frozen=True)
class QualityProfile:
    """Video quality preset optimized for either low-bandwidth rural playback or projection."""

    flag: str
    manim_folder: str
    height: int
    fps: int
    crf: int
    label: str


QUALITY_PROFILES: Dict[str, QualityProfile] = {
    "low": QualityProfile("-ql", "480p15", 480, 15, 28, "Rural / Low-Bandwidth (480p)"),
    "medium": QualityProfile("-qm", "720p30", 720, 30, 24, "Balanced Classroom (720p30)"),
    "high": QualityProfile("-qh", "1080p60", 1080, 60, 21, "Smart Board / HD (1080p60)"),
}


def get_ollama_base_url() -> str:
    return (os.environ.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/")


def get_ollama_model() -> str:
    return os.environ.get("OLLAMA_MODEL") or "qwen2.5-coder:3b"


def get_hf_model() -> str:
    return os.environ.get("HF_MODEL") or "Qwen/Qwen2.5-Coder-32B-Instruct"


def load_hf_tokens() -> List[Tuple[str, str]]:
    """Collect deduplicated Hugging Face tokens from the local .env."""
    return _collect_keys(["HF_TOKEN", "HUGGINGFACE_HUB_TOKEN"] + [f"HF_TOKEN_{i}" for i in range(1, 11)])


def load_gemini_keys() -> List[Tuple[str, str]]:
    """Collect deduplicated Gemini API keys from the local .env."""
    return _collect_keys(["GEMINI_API_KEY"] + [f"GEMINI_API_KEY_{i}" for i in range(1, 21)])


def _collect_keys(names: List[str]) -> List[Tuple[str, str]]:
    seen, keys = set(), []
    for name in names:
        val = (os.environ.get(name) or "").strip()
        if val and "xxxx" not in val and val not in seen:
            seen.add(val)
            keys.append((name, val))
    return keys


def find_ffmpeg() -> str:
    """Locate ffmpeg across PATH, standard Windows folders, or bundled imageio-ffmpeg."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in (
        Path.home() / ".local" / "bin" / "ffmpeg.exe",
        Path("C:/ffmpeg/bin/ffmpeg.exe"),
        Path.home() / "scoop" / "shims" / "ffmpeg.exe",
    ):
        if candidate.exists():
            return str(candidate)
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    raise FileNotFoundError("ffmpeg executable not found in PATH or imageio-ffmpeg.")


def ensure_dirs() -> None:
    LESSONS_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
