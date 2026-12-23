"""FastAPI server for SutraVision: lesson jobs, multi-lang delete/health API & offline PWA."""

from __future__ import annotations

import asyncio
import io
import re
import shutil
import subprocess
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.ai.router import check_backends
from app.config import APP_DIR, LESSONS_DIR, PROJECT_ROOT, QUALITY_PROFILES, ensure_dirs, get_settings_snapshot, silent_subprocess_kwargs, update_local_env
from app.pipeline import ETAEstimator, list_lessons, run_lesson_pipeline
from app.render.audio_engine import SUPPORTED_LANGUAGES

ensure_dirs()
app = FastAPI(title="ganitFlow — AI Visual STEM Explainer Engine", version="1.2.0")
JOBS: Dict[str, Dict[str, Any]] = {}


class SettingsUpdateRequest(BaseModel):
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    hf_model: Optional[str] = None
    gemini_keys: Optional[str] = None
    hf_tokens: Optional[str] = None
    clear_gemini: bool = False
    clear_hf: bool = False
    skip_ollama: Optional[bool] = None
    ai_backend: Optional[str] = None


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
        skip_ollama=payload.skip_ollama,
        ai_backend=payload.ai_backend,
    )
    return {"saved": True, "settings": snapshot, "backends": check_backends()}


REPO_SHA_URL = "https://api.github.com/repos/lakshyaV-rshney/ganitFlow/commits/main"
REPO_ZIP_URL = "https://github.com/lakshyaV-rshney/ganitFlow/archive/refs/heads/main.zip"


def _local_build_sha() -> tuple[str, str]:
    git_dir = PROJECT_ROOT / ".git"
    if git_dir.is_dir():
        try:
            res = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=3,
                **silent_subprocess_kwargs(),
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip(), "git"
        except Exception:
            pass
    ver_file = PROJECT_ROOT / ".ganitflow_version"
    if ver_file.is_file():
        return ver_file.read_text(encoding="utf-8").strip(), "standalone"
    return "", "standalone"


@app.get("/api/update/status")
def api_update_status() -> Dict[str, Any]:
    local_sha, mode = _local_build_sha()
    remote_sha = ""
    online = False
    try:
        resp = httpx.get(
            REPO_SHA_URL,
            headers={"Accept": "application/vnd.github.sha", "User-Agent": "ganitFlow-Updater"},
            timeout=5.0,
        )
        if resp.is_success:
            remote_sha = resp.text.strip()
            online = True
    except Exception:
        pass
    update_available = bool(online and remote_sha and local_sha and remote_sha.lower() != local_sha.lower())
    return {
        "online": online,
        "mode": mode,
        "local_sha": local_sha[:7] if local_sha else "local",
        "remote_sha": remote_sha[:7] if remote_sha else "",
        "update_available": update_available,
    }


@app.post("/api/update/apply")
def api_update_apply() -> Dict[str, Any]:
    local_sha, mode = _local_build_sha()
    if mode == "git":
        dirty = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=5,
            **silent_subprocess_kwargs(),
        )
        if dirty.stdout.strip():
            raise HTTPException(status_code=409, detail="Local git workspace has uncommitted changes.")
        pull = subprocess.run(
            ["git", "pull", "--ff-only", "origin", "main"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
            **silent_subprocess_kwargs(),
        )
        if pull.returncode != 0:
            raise HTTPException(status_code=500, detail=pull.stderr.strip() or "git pull failed.")
        new_sha, _ = _local_build_sha()
        return {"updated": True, "new_sha": new_sha[:7], "restart_required": True}

    try:
        sha_resp = httpx.get(
            REPO_SHA_URL,
            headers={"Accept": "application/vnd.github.sha", "User-Agent": "ganitFlow-Updater"},
            timeout=8.0,
        )
        remote_sha = sha_resp.text.strip() if sha_resp.is_success else ""
        zip_resp = httpx.get(REPO_ZIP_URL, follow_redirects=True, timeout=60.0)
        zip_resp.raise_for_status()
        preserve = {".env", ".venv", "lessons", "temp", ".ganitflow_version", ".ganitflow_req_hash"}
        allow_files = {"pyproject.toml", "requirements.txt", "Setup_and_Run.bat", ".env.example", "README.md", "LICENSE"}
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            members = zf.namelist()
            prefix = members[0].split("/")[0] + "/" if members and "/" in members[0] else ""
            for m in members:
                if not m.startswith(prefix) or m.endswith("/"):
                    continue
                rel = m[len(prefix) :]
                top = rel.split("/")[0]
                if top in preserve:
                    continue
                if top != "app" and rel not in allow_files:
                    continue
                dst = PROJECT_ROOT / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(m) as src_f, open(dst, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)
        if remote_sha:
            (PROJECT_ROOT / ".ganitflow_version").write_text(remote_sha, encoding="utf-8")
        return {"updated": True, "new_sha": remote_sha[:7] if remote_sha else "latest", "restart_required": True}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Update failed: {exc}")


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
