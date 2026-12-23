"""Configuration loader and standalone runtime paths for ganitFlow."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv, set_key, unset_key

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


def get_skip_ollama() -> bool:
    return (os.environ.get("GANITFLOW_SKIP_OLLAMA") or "").strip().lower() in ("1", "true", "yes")


def get_default_backend() -> str:
    val = (os.environ.get("AI_BACKEND") or "").strip().lower()
    if val in ("auto", "ollama", "hf"):
        return val
    return "hf" if get_skip_ollama() else "auto"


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


def silent_subprocess_kwargs() -> Dict[str, Any]:
    """Suppress Windows console window flashes for child CLI processes and nested tools."""
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        return {
            "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
            "startupinfo": si,
        }
    return {}


def _mask_secret(value: str) -> str:
    s = value.strip()
    if len(s) <= 8:
        return "••••"
    return f"{s[:4]}••••{s[-4:]}"


def get_settings_snapshot(env_path: Optional[Path] = None) -> Dict[str, Any]:
    """Return non-secret configuration and masked key previews for the settings UI."""
    target = env_path or _LOCAL_ENV
    gemini_keys = load_gemini_keys()
    hf_tokens = load_hf_tokens()
    return {
        "env_path": str(target),
        "env_exists": target.exists(),
        "ollama_base_url": get_ollama_base_url(),
        "ollama_model": get_ollama_model(),
        "hf_model": get_hf_model(),
        "skip_ollama": get_skip_ollama(),
        "ai_backend": get_default_backend(),
        "gemini_configured": bool(gemini_keys),
        "gemini_count": len(gemini_keys),
        "gemini_masked": [_mask_secret(v) for _, v in gemini_keys],
        "hf_configured": bool(hf_tokens),
        "hf_count": len(hf_tokens),
        "hf_masked": [_mask_secret(v) for _, v in hf_tokens],
    }


def _apply_key_group(
    target: Path,
    slot_names: List[str],
    raw_value: Optional[str],
    clear: bool,
) -> None:
    if clear:
        for name in slot_names:
            unset_key(str(target), name)
            os.environ.pop(name, None)
        return
    if raw_value is None:
        return
    tokens = [t.strip() for t in re.split(r"[\r\n,]+", raw_value) if t.strip()]
    if not tokens:
        return
    for idx, name in enumerate(slot_names):
        if idx < len(tokens):
            set_key(str(target), name, tokens[idx])
            os.environ[name] = tokens[idx]
        else:
            unset_key(str(target), name)
            os.environ.pop(name, None)


def update_local_env(
    ollama_base_url: Optional[str] = None,
    ollama_model: Optional[str] = None,
    hf_model: Optional[str] = None,
    gemini_keys: Optional[str] = None,
    hf_tokens: Optional[str] = None,
    clear_gemini: bool = False,
    clear_hf: bool = False,
    skip_ollama: Optional[bool] = None,
    ai_backend: Optional[str] = None,
    env_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Persist runtime config to the project-local .env file and hot-reload os.environ."""
    target = env_path or _LOCAL_ENV
    if not target.exists():
        example = PROJECT_ROOT / ".env.example"
        if example.exists() and env_path is None:
            shutil.copy2(example, target)
        else:
            target.write_text("", encoding="utf-8")

    for key, val in (
        ("OLLAMA_BASE_URL", ollama_base_url),
        ("OLLAMA_MODEL", ollama_model),
        ("HF_MODEL", hf_model),
        ("AI_BACKEND", ai_backend),
    ):
        if val is not None:
            clean = val.strip()
            if clean:
                set_key(str(target), key, clean)
                os.environ[key] = clean

    if skip_ollama is not None:
        flag = "1" if skip_ollama else "0"
        set_key(str(target), "GANITFLOW_SKIP_OLLAMA", flag)
        os.environ["GANITFLOW_SKIP_OLLAMA"] = flag

    _apply_key_group(
        target,
        ["GEMINI_API_KEY"] + [f"GEMINI_API_KEY_{i}" for i in range(1, 21)],
        gemini_keys,
        clear_gemini,
    )
    _apply_key_group(
        target,
        ["HF_TOKEN"] + [f"HF_TOKEN_{i}" for i in range(1, 11)],
        hf_tokens,
        clear_hf,
    )
    return get_settings_snapshot(target)
