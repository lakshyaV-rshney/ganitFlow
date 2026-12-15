"""Native Edge WebView2 desktop shell for ganitFlow with instant splash & clean exit."""

from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Optional

import webview

from app.config import APP_DIR, PROJECT_ROOT, get_ollama_base_url

SERVER_URL = "http://127.0.0.1:8000"
HEALTH_URL = f"{SERVER_URL}/api/health"
WINDOW_TITLE = "ganitFlow — Local AI STEM Visual Explainer"
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

SPLASH_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>ganitFlow</title>
<style>
  :root {
    --bg: #0a0a0c;
    --card: #111319;
    --border: #232734;
    --text: #f4f4f6;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --gold: #fbbf24;
    --mint: #34d399;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    height: 100%; width: 100%;
    background: radial-gradient(circle at 50% 25%, #131c2e 0%, var(--bg) 65%);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    display: flex; align-items: center; justify-content: center;
    overflow: hidden; user-select: none;
  }
  .card {
    width: 460px; max-width: 90vw;
    background: rgba(17, 19, 25, 0.92);
    border: 1px solid var(--border);
    border-radius: 18px;
    padding: 34px 32px 28px;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65), 0 0 0 1px rgba(56, 189, 248, 0.06);
  }
  .brand {
    display: flex; align-items: center; gap: 16px; margin-bottom: 24px;
  }
  .logo-wrap {
    width: 54px; height: 54px; position: relative;
    display: flex; align-items: center; justify-content: center;
  }
  .pulse {
    position: absolute; inset: -4px; border-radius: 16px;
    border: 1.5px solid rgba(56, 189, 248, 0.35);
    animation: ring 2.2s ease-out infinite;
  }
  @keyframes ring {
    0% { transform: scale(0.96); opacity: 0.7; }
    70% { transform: scale(1.12); opacity: 0; }
    100% { transform: scale(1.12); opacity: 0; }
  }
  h1 { font-size: 24px; font-weight: 700; letter-spacing: -0.02em; }
  .sub { font-size: 13px; color: var(--muted); margin-top: 3px; }
  .bar-bg {
    height: 6px; width: 100%; background: #1c202c;
    border-radius: 99px; overflow: hidden; margin-bottom: 16px;
  }
  .bar-fill {
    height: 100%; width: 14%;
    background: linear-gradient(90deg, var(--accent), var(--mint));
    border-radius: 99px;
    transition: width 0.35s cubic-bezier(0.22, 1, 0.36, 1);
  }
  .status {
    font-size: 13.5px; color: var(--accent); font-weight: 500;
    margin-bottom: 18px; min-height: 20px;
  }
  .steps { display: flex; flex-direction: column; gap: 9px; }
  .step {
    display: flex; align-items: center; gap: 10px;
    font-size: 12.5px; color: var(--muted);
    transition: color 0.25s ease;
  }
  .step.active { color: var(--text); }
  .step.done { color: var(--mint); }
  .dot {
    width: 8px; height: 8px; border-radius: 50%;
    background: #2c3345; flex-shrink: 0;
    transition: background 0.25s ease, box-shadow 0.25s ease;
  }
  .step.active .dot { background: var(--accent); box-shadow: 0 0 8px rgba(56, 189, 248, 0.75); }
  .step.done .dot { background: var(--mint); box-shadow: 0 0 8px rgba(52, 211, 153, 0.5); }
  .error-box {
    display: none; margin-top: 14px; padding: 12px 14px;
    background: rgba(239, 68, 68, 0.12); border: 1px solid rgba(239, 68, 68, 0.35);
    border-radius: 10px; font-size: 12.5px; color: #fca5a5; line-height: 1.45;
  }
</style>
</head>
<body>
  <div class="card">
    <div class="brand">
      <div class="logo-wrap">
        <div class="pulse"></div>
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="52" height="52">
          <rect width="64" height="64" rx="14" fill="#0a0a0c" />
          <rect x="2" y="2" width="60" height="60" rx="12" fill="none" stroke="#2a2a36" stroke-width="2" />
          <line x1="12" y1="44" x2="52" y2="44" stroke="#3f3f46" stroke-width="2" stroke-linecap="round" />
          <line x1="18" y1="14" x2="18" y2="50" stroke="#3f3f46" stroke-width="2" stroke-linecap="round" />
          <path d="M 12 42 C 20 42, 24 18, 34 24 C 42 29, 44 16, 52 16" fill="none" stroke="#38bdf8" stroke-width="4" stroke-linecap="round" />
          <circle cx="34" cy="24" r="4.2" fill="#fbbf24" stroke="#0a0a0c" stroke-width="1.5" />
          <circle cx="52" cy="16" r="3.2" fill="#34d399" />
        </svg>
      </div>
      <div>
        <h1>ganitFlow</h1>
        <div class="sub">Textbook-Grounded Visual STEM Studio</div>
      </div>
    </div>

    <div class="bar-bg"><div class="bar-fill" id="bar"></div></div>
    <div class="status" id="status">Initializing studio runtime...</div>

    <div class="steps">
      <div class="step active" id="s1"><span class="dot"></span><span>Warming local AI inference engine (Ollama)</span></div>
      <div class="step" id="s2"><span class="dot"></span><span>Booting FastAPI &amp; Manim verification workers</span></div>
      <div class="step" id="s3"><span class="dot"></span><span>Opening ganitFlow workspace</span></div>
    </div>
    <div class="error-box" id="err"></div>
  </div>

  <script>
    window.gfUpdate = function(pct, msg, states) {
      document.getElementById('bar').style.width = Math.max(5, Math.min(100, pct)) + '%';
      document.getElementById('status').textContent = msg;
      ['s1', 's2', 's3'].forEach(function(id, idx) {
        var el = document.getElementById(id);
        el.className = 'step ' + (states[idx] || '');
      });
    };
    window.gfError = function(msg) {
      document.getElementById('status').textContent = 'Startup failed';
      document.getElementById('status').style.color = '#f87171';
      var err = document.getElementById('err');
      err.textContent = msg;
      err.style.display = 'block';
    };
  </script>
</body>
</html>
"""


class _DesktopLifecycle:
    """Owns the background FastAPI server process for the lifetime of the window."""

    def __init__(self) -> None:
        self.server_proc: Optional[subprocess.Popen] = None
        self.owns_server: bool = False
        self.closing: bool = False
        self._lock = threading.Lock()

    def cleanup(self) -> None:
        with self._lock:
            self.closing = True
            proc = self.server_proc
            owns = self.owns_server
            self.server_proc = None
            self.owns_server = False

        if owns and proc is not None and proc.poll() is None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                    check=False,
                )
            else:
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()


_LIFECYCLE = _DesktopLifecycle()
atexit.register(_LIFECYCLE.cleanup)


def _http_ok(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return int(getattr(resp, "status", 200)) == 200
    except Exception:
        return False


def _find_ollama_exe() -> Optional[str]:
    if os.name == "nt":
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ollama")


def _ensure_ollama_running() -> None:
    tags_url = f"{get_ollama_base_url()}/api/tags"
    if _http_ok(tags_url, timeout=1.2):
        return
    exe = _find_ollama_exe()
    if not exe:
        return
    try:
        subprocess.Popen(
            [exe, "serve"],
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return
    for _ in range(20):
        if _LIFECYCLE.closing or _http_ok(tags_url, timeout=0.8):
            return
        time.sleep(0.4)


def _start_server_if_needed() -> bool:
    if _http_ok(HEALTH_URL, timeout=1.5):
        _LIFECYCLE.owns_server = False
        return True

    py_exec = Path(sys.executable)
    if os.name == "nt" and py_exec.name.lower() == "pythonw.exe":
        # Running via pythonw keeps console hidden; uvicorn still executes identically
        cmd = [str(py_exec), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"]
    else:
        cmd = [str(py_exec), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"]

    _LIFECYCLE.server_proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW,
    )
    _LIFECYCLE.owns_server = True

    for _ in range(80):
        if _LIFECYCLE.closing:
            return False
        if _LIFECYCLE.server_proc.poll() is not None:
            return False
        if _http_ok(HEALTH_URL, timeout=0.8):
            return True
        time.sleep(0.35)
    return False


def _push_ui(window: webview.Window, pct: int, msg: str, states: list[str]) -> None:
    if _LIFECYCLE.closing:
        return
    try:
        js = f"window.gfUpdate && window.gfUpdate({pct}, {json.dumps(msg)}, {json.dumps(states)});"
        window.evaluate_js(js)
    except Exception:
        pass


def _boot_and_load(window: webview.Window) -> None:
    _push_ui(window, 22, "Checking local AI runtime (Ollama)...", ["active", "", ""])
    _ensure_ollama_running()
    if _LIFECYCLE.closing:
        return

    _push_ui(window, 56, "Booting FastAPI & Manim verification workers...", ["done", "active", ""])
    if not _start_server_if_needed():
        if not _LIFECYCLE.closing:
            try:
                err_msg = "ganitFlow server could not start on http://127.0.0.1:8000. Verify .env and dependencies."
                window.evaluate_js(f"window.gfError && window.gfError({json.dumps(err_msg)});")
            except Exception:
                pass
        return

    _push_ui(window, 100, "Opening ganitFlow workspace...", ["done", "done", "active"])
    time.sleep(0.25)
    if not _LIFECYCLE.closing:
        window.load_url(SERVER_URL)


def launch_desktop() -> None:
    """Create the native Edge WebView2 window and tie server lifecycle to window close."""
    os.chdir(PROJECT_ROOT)
    storage_dir = Path(os.environ.get("LOCALAPPDATA", str(PROJECT_ROOT))) / "ganitFlow" / "webview_profile"
    storage_dir.mkdir(parents=True, exist_ok=True)
    icon_path = APP_DIR / "static" / "favicon.ico"

    window = webview.create_window(
        title=WINDOW_TITLE,
        html=SPLASH_HTML,
        width=1320,
        height=860,
        min_size=(960, 640),
        background_color="#0A0A0C",
        text_select=True,
    )
    window.events.closed += lambda: _LIFECYCLE.cleanup()

    webview.start(
        func=_boot_and_load,
        args=(window,),
        gui="edgechromium" if os.name == "nt" else None,
        private_mode=False,
        storage_path=str(storage_dir),
        icon=str(icon_path) if icon_path.is_file() else None,
    )
    _LIFECYCLE.cleanup()


if __name__ == "__main__":
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    launch_desktop()
