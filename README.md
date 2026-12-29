# ganitFlow: Textbook-Grounded Open-Source AI to Verified STEM Visual Explainers

[![Live Website](https://img.shields.io/badge/Website-ganitflow.vercel.app-0284c7?logo=vercel&logoColor=white)](https://ganitflow.vercel.app/)
[![Docs & Changelog](https://img.shields.io/badge/Docs-Release_History-34d399)](https://ganitflow.vercel.app/docs)
[![Python 3.12-3.14](https://img.shields.io/badge/Python-3.12%E2%80%933.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Manim](https://img.shields.io/badge/Animation-Manim_Community-1E88E5)](https://www.manim.community/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**v1.2.1** — [Live Website & Installers](https://ganitflow.vercel.app/) • [Docs & Release History](https://ganitflow.vercel.app/docs) • [GitHub Releases](https://github.com/lakshyaV-rshney/ganitFlow/releases) • [Developer Portfolio](https://lakshyavarshney.vercel.app/)

**ganitFlow** converts pasted STEM topics, textbook PDFs, and whiteboard/book photographs into verified, synchronized, multi-language animated video explainers. Designed around prompt-grounded local inference, automated verification/repair, and offline-first low-bandwidth playback for classrooms and budget mobile devices.

---

## Core Architecture

```text
[1. Grounded Input]      Topic prompt + PDF (PyMuPDF) + Image OCR (RapidOCR offline)
        │
        ▼
[2. Open-Source AI]      Ollama (Qwen2.5-Coder-3B, local GPU/CPU) / HF InferenceClient
        │                json-repair + LaTeX control-escape recovery
        ▼
[3. Recheck & Repair]    SymPy math check + AST sandbox + ThreeDScene Manim dry-run
        │                (feeds exact tracebacks back to AI for automatic repair)
        │  [Concurrent]
        ▼
[4. Multi-Lang Voice]    Selected languages only (English, Hindi, Marathi, Tamil)
        │                math_to_spoken() -> GTX neural translation -> Gemini / Edge-TTS
        │                Single-pass FFmpeg -14 LUFS mastering + Mutagen timings
        ▼
[5. Render & Studio UI]  Parallel isolated Manim workers (11 2D/3D helpers + custom code)
                         Modern FastAPI Studio + offline PWA + Hold-to-Delete guard
```

### Key Technical Decisions

- **Composable 2D & 3D Manim Primitives (`BaseExplainerScene(ThreeDScene)`):** Instead of forcing every topic into static boxes, `scene_builder.py` exposes 11 verified 2D/3D animation primitives (`animate_tangent_slope`, `animate_area_under_curve`, `animate_pythagoras_squares`, `animate_3d_surface`, `animate_3d_parametric_helix`, `animate_vectors`, `animate_wave_motion`, `animate_circle_theorems`, `animate_matrix_transform`, `animate_binary_tree`, `animate_pendulum_oscillation`) callable directly from `custom_snippet`.
- **Automated Verification & Self-Repair Loop:** Combines `json-repair`, `pylatexenc`, `SymPy` expression validation, Python AST sandboxing, and multi-scene headless Manim dry-runs with automatic render retry notifications.
- **Clean Pronunciation & Regional Language Parity:** `math_to_spoken()` converts notation (`a^2 + b^2 = c^2` -> `"A squared plus B squared equals C squared"`, `3-4-5` -> `"3, 4, 5"`) **before** regional translation (`hi`, `mr`, `ta`), preventing coding-LLM gibberish and preserving Unicode Devanagari/Tamil matras and natural punctuation in `.vtt`/`.srt` subtitles.
- **Single-Pass Loudness Mastering & Zero-Flash Execution:** Audio turns concatenate with `0.45s` pauses and master to `-14 LUFS` in a single `ffmpeg` filtergraph, while all Windows child processes run quietly (`CREATE_NO_WINDOW` + `SW_HIDE`, `-v ERROR`, `-loglevel error`).

---

## Repository Layout

```text
ganitFlow/
├── app/
│   ├── ai/
│   │   ├── router.py             # Ollama JSON-schema planner, HF InferenceClient, translation, repair
│   │   ├── schema.py             # Pydantic v2 LessonPlan and template schemas
│   │   └── verifier.py           # LaTeX balance, AST sandbox guard, headless Manim dry-run
│   ├── ingestion/
│   │   └── extractor.py          # Grounded prompt, PyMuPDF PDF + scanned fallback, RapidOCR
│   ├── render/
│   │   ├── audio_engine.py       # math_to_spoken(), Gemini TTS pool, Edge-TTS, -14 LUFS, Mutagen
│   │   ├── muxer.py              # Parallel isolated Manim scene workers + clean MP4 packaging
│   │   └── scene_builder.py      # Safe-zone templates + PipMascot compiler
│   ├── static/
│   │   ├── icons/                # 180px, 192px, and 512px PNG app icons
│   │   ├── app.js
│   │   ├── favicon.svg
│   │   ├── index.html
│   │   ├── site.webmanifest
│   │   ├── style.css
│   │   └── sw.js                 # Network-first offline PWA service worker
│   ├── config.py                 # Standalone local .env loader + ffmpeg discovery
│   ├── desktop.py                # Native Edge WebView2 window, animated loading splash & exit cleanup
│   ├── main.py                   # FastAPI routes (generate, job ETA/telemetry, lessons, delete)
│   └── pipeline.py               # Overlapped verify/audio orchestration, EMA ETA & psutil telemetry
├── launcher/
│   └── Program.cs                # Native WinForms splash, system tray, auto-updater, exit lifecycle
├── tests/
│   └── test_sutravision.py       # Unit, OCR/PDF, AST verifier, ETA, Manim dry-run, and API tests
├── .env.example
├── .gitignore
├── ganitFlow.exe                 # Compiled native Windows desktop launcher (tray, auto-update, exit hook)
├── LICENSE
├── pyproject.toml
├── README.md
├── requirements.txt
└── Setup_and_Run.bat             # CLI/bootstrap setup script (uv, venv, Ollama, qwen2.5-coder:3b)
```

---

## Installation & Quick Start

### Option A: One-Click Windows Desktop App (`ganitFlow.exe` / `Setup_and_Run.bat`)

Run `ganitFlow.exe` directly (either inside the repository folder or standalone from a GitHub Release). On launch it:
- Checks GitHub `main` on a native splash screen and offers **Update Now / Skip** when new commits are detected (preserving local `.env`, `.venv`, and `lessons/`).
- Bootstraps `uv`, Python `3.13` `.venv`, `Ollama`, and `qwen2.5-coder:3b` on first run.
- Launches an isolated Edge WebView2 desktop window with an animated loading screen, provides a Windows system tray menu, focuses the existing window on duplicate clicks without popups, and exits completely (stopping its local FastAPI server) when you click `X`.

### Option B: Linux One-Line Installer (`ganitFlow-linux.sh`)

```bash
curl -fsSL https://ganitflow.vercel.app/downloads/ganitFlow-linux.sh -o ganitFlow-linux.sh
bash ganitFlow-linux.sh   # Interactive menu: Full / Offline / Cloud / Uninstall
```

Verify any Windows or Linux binary against `site/downloads/SHA256SUMS.txt`.

### Option C: Copy-Paste Terminal Setup (Windows PowerShell & Linux Bash)

> Note: Python **3.12–3.14** is required (`onnxruntime` used by `rapidocr-onnxruntime` publishes wheels up to Python 3.14).

**Windows (PowerShell):**
```powershell
git clone https://github.com/lakshyaV-rshney/ganitFlow.git; cd ganitFlow
winget install --id astral-sh.uv -e; uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
ollama pull qwen2.5-coder:3b; copy .env.example .env
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

**Linux (Ubuntu / Debian / Arch / Fedora Bash):**
```bash
git clone https://github.com/lakshyaV-rshney/ganitFlow.git && cd ganitFlow
curl -LsSf https://astral.sh/uv/install.sh | sh && uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt
ollama pull qwen2.5-coder:3b && cp .env.example .env
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Note that LaTeX equation rendering (`MathTex`) requires a TeX distribution such as MiKTeX or TeX Live on the host; when unavailable, `safe_mathtex()` falls back automatically to crisp text rendering. `ffmpeg` resolves from system `PATH` or the bundled `imageio-ffmpeg` wheel.

---

## Configuration (`.env`)

`ganitFlow` reads **only** the local `.env` file (`PROJECT_ROOT/.env`, or `%LOCALAPPDATA%\ganitFlow\.env` for standalone `.exe` installs). All cloud keys are optional:

- **Zero-Config Default:** Without editing anything, **Ollama (`qwen2.5-coder:3b`) + Microsoft `edge-tts`** run completely free without API keys.
- **In-App Editor (Easiest):** Click **`API Keys / .env`** in the top-right header of the Studio to configure `GEMINI_API_KEY` (rotation supported), `HF_TOKEN`, or Ollama model settings and apply live without restarting.
- **Tray / File Editor:** Right-click the Windows system tray icon -> **Edit API Keys (`.env`)** (or edit `%LOCALAPPDATA%\ganitFlow\.env` directly).

---

## Verification

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Release History

Full major/minor changelog and architecture reference live at [ganitflow.vercel.app/docs](https://ganitflow.vercel.app/docs):

- **v1.2.1:** Cross-distro Linux installer (`ganitFlow-linux.sh`, `.tar.gz`), `SHA256SUMS.txt` + GitHub Actions build attestation, Windows PE `AssemblyInfo` metadata (`1.2.1.0`), and procedural menus on both the website and Studio UI.
- **v1.2.0:** 3 Windows editions (`Full Studio`, `100% Offline`, `Cloud Lite`) + uninstaller, `ganitflow.vercel.app` showcase, 90s/150s lesson depth, in-app Light/Dark theme & auto-update, taskbar icon/AppUserModelID fixes.
- **v1.1.0:** Modernized Studio UI (Theater Mode, stage progress, Hold-to-Delete, MP4/VTT/SRT export), 11 composable 2D/3D Manim primitives, GTX regional translation parity (`HI`/`MR`/`TA`), zero-flash Windows execution.
- **v1.0.0:** Initial local-first engine (`PyMuPDF` + `RapidOCR`, Ollama `qwen2.5-coder:3b`, AST + Manim dry-run repair, `-14 LUFS` 4-language TTS, offline PWA + C# WebView2 launcher).

---

Developed and maintained by **Lakshya Varshney** ([Portfolio](https://lakshyavarshney.vercel.app/) • [GitHub](https://github.com/lakshyaV-rshney) • [Aakh](https://lakshyav-rshney.github.io/aakh/)).

---

### Quick Share

![Scan to open ganitFlow](QR.png)
