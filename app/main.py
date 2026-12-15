"""FastAPI server for SutraVision: lesson jobs, multi-lang delete/health API & offline PWA."""

from __future__ import annotations

import asyncio
import re
import shutil
import time
import uuid
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.ai.router import check_backends
from app.config import APP_DIR, LESSONS_DIR, QUALITY_PROFILES, ensure_dirs, get_settings_snapshot, update_local_env
from app.pipeline import ETAEstimator, list_lessons, run_lesson_pipeline
from app.render.audio_engine import SUPPORTED_LANGUAGES

ensure_dirs()
app = FastAPI(title="ganitFlow — AI Visual STEM Explainer Engine", version="1.0.0")
JOBS: Dict[str, Dict[str, Any]] = {}


class SettingsUpdateRequest(BaseModel):
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    hf_model: Optional[str] = None
    gemini_keys: Optional[str] = None
    hf_tokens: Optional[str] = None
    clear_gemini: bool = False
    clear_hf: bool = False


@app.get("/api/health")
def api_health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "backends": check_backends(),
        "qualities": {k: {"label": v.label, "height": v.height} for k, v in QUALITY_PROFILES.items()},
        "languages": {k: v["label"] for k, v in SUPPORTED_LANGUAGES.items()},
    }


@app.get("/api/settings")
def api_get_settings() -> Dict[str, Any]:
    return get_settings_snapshot()


@app.post("/api/settings")
def api_save_settings(payload: SettingsUpdateRequest) -> Dict[str, Any]:
    snapshot = update_local_env(
        ollama_base_url=payload.ollama_base_url,
        ollama_model=payload.ollama_model,
        hf_model=payload.hf_model,
        gemini_keys=payload.gemini_keys,
        hf_tokens=payload.hf_tokens,
        clear_gemini=payload.clear_gemini,
        clear_hf=payload.clear_hf,
    )
    return {"saved": True, "settings": snapshot, "backends": check_backends()}


@app.get("/api/lessons")
def api_lessons() -> Dict[str, Any]:
    return {"lessons": list_lessons()}


@app.delete("/api/lessons/{lesson_id}")
def api_delete_lesson(lesson_id: str) -> Dict[str, Any]:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", lesson_id):
        raise HTTPException(status_code=400, detail="Invalid lesson ID")
    target = (LESSONS_DIR / lesson_id).resolve()
    if not target.is_dir() or target.parent != LESSONS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Lesson not found")
    shutil.rmtree(target)
    return {"deleted": lesson_id}


@app.get("/api/jobs/{job_id}")
def api_job_status(job_id: str) -> Dict[str, Any]:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    snap = dict(job)
    if snap.get("status") == "running" and "started_at" in snap:
        live_elapsed = round(time.time() - snap["started_at"], 1)
        delta = max(0.0, live_elapsed - float(snap.get("elapsed_sec") or 0.0))
        snap["elapsed_sec"] = live_elapsed
        if "eta_sec" in snap:
            snap["eta_sec"] = max(2, int(round(float(snap["eta_sec"]) - delta)))
    return snap


@app.post("/api/generate")
async def api_generate(
    topic_prompt: str = Form(default=""),
    ai_backend: str = Form(default="auto"),
    tts_engine: str = Form(default="auto"),
    quality: str = Form(default="low"),
    depth: str = Form(default="simple"),
    languages: List[str] = Form(default=["en"]),
    attachment: Optional[UploadFile] = File(default=None),
) -> Dict[str, Any]:
    file_bytes = await attachment.read() if attachment and attachment.filename else None
    filename = attachment.filename if attachment and attachment.filename else None
    if not topic_prompt.strip() and not file_bytes:
        raise HTTPException(status_code=400, detail="Provide a STEM topic prompt or upload a PDF/image.")

    sel_langs = [lg for lg in languages if lg in SUPPORTED_LANGUAGES] or ["en"]
    init_est = ETAEstimator(bool(file_bytes), ai_backend, quality, depth=depth, num_langs=len(sel_langs)).snapshot()

    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = {
        "job_id": job_id, "status": "running", "stage": "ingest", "stage_index": 0,
        "detail": "Starting pipeline...", "progress_pct": 3, "eta_sec": init_est["eta_sec"],
        "elapsed_sec": 0.0, "cpu_pct": 0.0, "ram_pct": 0.0, "ram_gb": 0.0, "started_at": time.time(),
    }

    async def _worker() -> None:
        try:
            manifest = await run_lesson_pipeline(
                topic_prompt=topic_prompt, filename=filename, file_bytes=file_bytes,
                ai_backend=ai_backend, tts_engine=tts_engine, quality_key=quality,
                depth=depth, languages=sel_langs,
                progress_hook=lambda p: JOBS[job_id].update(p),
            )
            JOBS[job_id]["status"] = "done"
            JOBS[job_id]["lesson"] = manifest
        except Exception as exc:
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["detail"] = str(exc)

    asyncio.create_task(_worker())
    return {"job_id": job_id, "initial_eta_sec": init_est["eta_sec"]}


app.mount("/lessons", StaticFiles(directory=str(LESSONS_DIR)), name="lessons")
STATIC_DIR = APP_DIR / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/sw.js")
def serve_sw():
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript", headers={"Cache-Control": "no-store"})


@app.get("/site.webmanifest")
def serve_manifest():
    return FileResponse(STATIC_DIR / "site.webmanifest", media_type="application/manifest+json")


@app.get("/favicon.ico")
def serve_favicon():
    return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")
