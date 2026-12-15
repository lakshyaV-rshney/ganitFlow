# ganitFlow: Textbook-Grounded Open-Source AI to Verified STEM Visual Explainers

[![Python 3.12-3.14](https://img.shields.io/badge/Python-3.12%E2%80%933.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Manim](https://img.shields.io/badge/Animation-Manim_Community-1E88E5)](https://www.manim.community/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**ganitFlow** converts pasted STEM topics, textbook PDFs, and whiteboard/book photographs into verified, synchronized, multi-language animated video explainers. Designed around prompt-grounded local inference, automated verification/repair, and offline-first low-bandwidth playback for classrooms and budget mobile devices.

---

## Core Architecture

```text
[1. Grounded Input]      Topic prompt + PDF (PyMuPDF) + Image OCR (RapidOCR offline)
        │
        ▼
[2. Open-Source AI]      Schema-constrained Ollama (Qwen2.5-Coder-3B, local GPU/CPU)
        │                or Hugging Face InferenceClient (Qwen2.5-Coder-32B)
        ▼
[3. Recheck & Repair]    LaTeX brace parity + Python AST safety + headless Manim dry-run
        │                (feeds exact tracebacks back to AI for automatic repair)
        │  [Concurrent]
        ▼
[4. Multi-Lang Voice]    Selected languages only (English, Hindi, Marathi, Tamil)
        │                math_to_spoken() pronunciation sanitizer + Gemini TTS / Edge-TTS
        │                -14 LUFS loudness mastering + Mutagen millisecond durations
        ▼
[5. Render & PWA]        Parallel isolated Manim scene workers -> clean H.264 MP4 + VTT/SRT
                         FastAPI studio UI + network-first offline PWA player
```

### Key Technical Decisions

- **Context-Grounded Local AI (Zero Rote Memorization):** Because textbook excerpts and problem statements are supplied directly in the prompt/attachment, a quantized 3B model (`qwen2.5-coder:3b`) fits inside 4 GB laptop VRAM (`Q4_K_M`) and generates schema-valid scenes via Ollama JSON-schema constrained decoding without memorizing curricula.
- **Decoupled Voiceover vs. Mathematical Subtitles:** `math_to_spoken()` transforms compact notation (`ab=c`, `(1/2)ab`, `a^2 + b^2 = c^2`) into clear spoken prose (`"a times b equals c"`, `"one half times a times b"`) while preserving exact symbolic equations in `.vtt`/`.srt` captions.
- **Clean Video + Default WebVTT Track:** Renders a single clean MP4 (`-sn`, `bt709`, `+faststart`) with the bottom ~22% (`y < -2.15`) mathematically reserved so captions never collide with diagrams, equations, or the `Pip` curiosity companion.
- **Single-Render Multi-Language Delivery:** When multiple languages are selected (`English`, `Hindi`, `Marathi`, `Tamil`), dialogue turns translate and synthesize concurrently; Manim visuals render once at max scene audio duration and mux cleanly per language.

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

### Option B: Manual Setup (Cross-Platform via `uv` or `pip`)

> Note: Python **3.12–3.14** is required (`onnxruntime` used by `rapidocr-onnxruntime` publishes wheels up to Python 3.14).

```powershell
# 1. Clone and enter repository
git clone https://github.com/lakshyaV-rshney/ganitFlow.git
cd ganitFlow

# 2. Create isolated Python 3.13 environment and install dependencies
uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
# (Or with standard Python 3.12-3.14 pip: pip install -r requirements.txt)

# 3. Install & start local open-source model via Ollama (free, offline)
ollama pull qwen2.5-coder:3b
ollama serve

# 4. Optional: configure local .env for Gemini TTS keys or Hugging Face API
copy .env.example .env

# 5. Launch ganitFlow Studio + Offline PWA
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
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

Developed and maintained by **Lakshya Varshney** ([GitHub](https://github.com/lakshyaV-rshney)).
