"""End-to-end SutraVision orchestrator with depth presets, multi-language TTS, calibrated ETA & telemetry."""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import psutil

from app.ai.router import (
    AIResult,
    BackendChoice,
    generate_lesson_plan,
    repair_lesson_plan,
    translate_turns_for_language,
)
from app.ai.verifier import dry_run_manim_file, verify_lesson_plan
from app.config import LESSONS_DIR, TEMP_DIR, ensure_dirs
from app.ingestion.extractor import merge_grounded_inputs
from app.render.audio_engine import SUPPORTED_LANGUAGES, synthesize_multilang_audio
from app.render.muxer import render_and_mux_lesson
from app.render.scene_builder import write_manim_script

ProgressHook = Optional[Callable[[Dict[str, Any]], None]]
STATS_PATH = TEMP_DIR / "_timing_stats.json"

DEFAULT_STATS: Dict[str, Any] = {
    "ingest_text": 0.8,
    "ingest_file": 3.5,
    "plan_ollama": 24.0,
    "plan_hf": 7.0,
    "verify": 22.0,
    "audio_per_turn": 1.4,
    "render_wave": {"low": 34.0, "medium": 62.0, "high": 125.0},
    "mux_per_lang": {"low": 4.5, "medium": 7.5, "high": 12.0},
}


def _load_stats() -> Dict[str, Any]:
    stats = json.loads(json.dumps(DEFAULT_STATS))
    if STATS_PATH.exists():
        try:
            saved = json.loads(STATS_PATH.read_text(encoding="utf-8"))
            for k, v in saved.items():
                if isinstance(v, dict) and isinstance(stats.get(k), dict):
                    stats[k].update(v)
                else:
                    stats[k] = v
        except Exception:
            pass
    return stats


def _save_ema_stats(updates: Dict[str, float], quality_key: str, render_wave_sec: float) -> None:
    stats = _load_stats()
    for k, v in updates.items():
        if isinstance(stats.get(k), (int, float)) and v > 0.2:
            stats[k] = round(0.6 * float(stats[k]) + 0.4 * v, 2)
    if render_wave_sec > 2.0:
        old_w = float(stats["render_wave"].get(quality_key, 34.0))
        stats["render_wave"][quality_key] = round(0.6 * old_w + 0.4 * render_wave_sec, 2)
    try:
        STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATS_PATH.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    except Exception:
        pass


class ETAEstimator:
    """Computes smooth stage progress and wave-calibrated ETA seconds."""

    STAGE_ORDER = ("ingest", "plan", "verify", "audio", "render")

    def __init__(self, has_file: bool, ai_backend: str, quality_key: str, depth: str = "simple", num_langs: int = 1) -> None:
        self.stats = _load_stats()
        self.quality_key = quality_key
        self.num_langs = max(1, num_langs)
        self.started_at = self.stage_started_at = time.time()
        self.current_stage, self.detail, self.sub_fraction, self.repair_count = "ingest", "Preparing...", 0.0, 0
        self.stage_actuals: Dict[str, float] = {}

        default_scenes = 3 if depth == "simple" else 5
        waves = max(1, (default_scenes + 2) // 3)
        extra_trans = max(0, self.num_langs - 1) * 10.0

        self.stage_estimates: Dict[str, float] = {
            "ingest": float(self.stats["ingest_file"] if has_file else self.stats["ingest_text"]),
            "plan": float(self.stats["plan_hf"] if ai_backend == "hf" else self.stats["plan_ollama"]) + extra_trans,
            "verify": float(self.stats["verify"]),
            "audio": max(2.0, self.num_langs * 3.0),
            "render": waves * float(self.stats["render_wave"].get(quality_key, 34.0))
            + self.num_langs * float(self.stats["mux_per_lang"].get(quality_key, 4.5)),
        }

    def refine_after_plan(self, num_scenes: int, num_turns: int) -> None:
        waves = max(1, (num_scenes + 2) // 3)
        self.stage_estimates["audio"] = max(2.0, num_turns * self.num_langs * float(self.stats["audio_per_turn"]) * 0.35)
        self.stage_estimates["render"] = (
            waves * float(self.stats["render_wave"].get(self.quality_key, 34.0))
            + self.num_langs * float(self.stats["mux_per_lang"].get(self.quality_key, 4.5))
        )

    def enter_stage(self, stage: str, detail: str) -> Dict[str, Any]:
        now = time.time()
        if self.current_stage in self.STAGE_ORDER and self.current_stage != stage:
            self.stage_actuals[self.current_stage] = round(now - self.stage_started_at, 2)
        self.current_stage, self.stage_started_at, self.sub_fraction, self.detail = stage, now, 0.0, detail
        return self.snapshot()

    def update_substep(self, done_units: int, total_units: int, detail: str) -> Dict[str, Any]:
        self.sub_fraction = min(0.98, max(0.0, done_units / max(1, total_units)))
        self.detail = detail
        if done_units >= 1 and self.current_stage == "render":
            stage_elapsed = time.time() - self.stage_started_at
            projected = stage_elapsed / max(0.18, self.sub_fraction)
            self.stage_estimates["render"] = round(0.55 * projected + 0.45 * self.stage_estimates["render"], 2)
        return self.snapshot()

    def snapshot(self) -> Dict[str, Any]:
        now = time.time()
        elapsed, stage_elapsed = now - self.started_at, now - self.stage_started_at
        idx = self.STAGE_ORDER.index(self.current_stage) if self.current_stage in self.STAGE_ORDER else 1
        total_est = max(1.0, sum(self.stage_estimates.values()))
        completed_w = sum(self.stage_estimates[s] for s in self.STAGE_ORDER[:idx])
        cur_est = self.stage_estimates.get(self.current_stage, 15.0)
        # During non-substep phases, don't claim >85% done before stage transitions
        cur_frac = self.sub_fraction if self.sub_fraction > 0 else min(0.85, stage_elapsed / max(1.0, cur_est))
        cur_rem = max(3.0, cur_est * (1.0 - cur_frac))
        future_rem = sum(self.stage_estimates[s] for s in self.stage_estimates if s in self.STAGE_ORDER[idx + 1 :])
        prior_rem = cur_rem + future_rem
        progress_frac = min(0.98, max(0.03, (completed_w + cur_est * cur_frac) / total_est))
        if progress_frac >= 0.14 and elapsed >= 4.0:
            throughput_rem = max(3.0, (elapsed / progress_frac) - elapsed)
            blended_rem = 0.55 * throughput_rem + 0.45 * prior_rem
        else:
            blended_rem = prior_rem
        prev_eta = getattr(self, "_last_eta", blended_rem)
        smoothed_rem = 0.6 * blended_rem + 0.4 * prev_eta
        self._last_eta = smoothed_rem
        eta_sec = max(3, int(round(smoothed_rem)))
        pct = min(98, max(3, int(round(100.0 * progress_frac))))
        return {
            "stage": self.current_stage, "stage_index": idx, "detail": self.detail,
            "progress_pct": pct, "eta_sec": eta_sec, "elapsed_sec": round(elapsed, 1), "repair_count": self.repair_count,
        }


def _emit(hook: ProgressHook, payload: Dict[str, Any]) -> None:
    if hook:
        hook(payload)


async def run_lesson_pipeline(
    topic_prompt: str = "",
    filename: Optional[str] = None,
    file_bytes: Optional[bytes] = None,
    ai_backend: BackendChoice = "auto",
    tts_engine: str = "auto",
    quality_key: str = "low",
    depth: str = "simple",
    languages: Optional[List[str]] = None,
    progress_hook: ProgressHook = None,
) -> Dict[str, Any]:
    """Execute grounded STEM explainer generation across selected languages & depth."""
    ensure_dirs()
    selected_langs = [lg for lg in (languages or ["en"]) if lg in SUPPORTED_LANGUAGES] or ["en"]
    eta = ETAEstimator(bool(file_bytes), ai_backend, quality_key, depth=depth, num_langs=len(selected_langs))

    psutil.cpu_percent(interval=None)
    cpu_samples, ram_samples_gb, stop_tel = [], [], asyncio.Event()

    async def _telemetry_loop() -> None:
        while not stop_tel.is_set():
            cpu, vm = psutil.cpu_percent(interval=None), psutil.virtual_memory()
            ram_pct, ram_gb = round(vm.percent, 1), round(vm.used / (1024**3), 2)
            cpu_samples.append(cpu)
            ram_samples_gb.append(ram_gb)
            print(f"[TELEMETRY] stage={eta.current_stage:<7} cpu={cpu:5.1f}% ram={ram_pct:4.1f}% ({ram_gb} GB)")
            _emit(progress_hook, {"cpu_pct": round(cpu, 1), "ram_pct": ram_pct, "ram_gb": ram_gb})
            try:
                await asyncio.wait_for(stop_tel.wait(), timeout=1.5)
            except asyncio.TimeoutError:
                pass

    telemetry_task = asyncio.create_task(_telemetry_loop())
    try:
        _emit(progress_hook, eta.enter_stage("ingest", "Extracting textbook text / offline OCR..."))
        extracted = await asyncio.to_thread(merge_grounded_inputs, topic_prompt, filename, file_bytes)
        if not extracted.text:
            raise ValueError("Please enter a STEM topic or upload a readable PDF / image.")

        _emit(progress_hook, eta.enter_stage("plan", f"Drafting {depth} Scene Plan via {ai_backend}..."))
        ai_res: AIResult = await asyncio.to_thread(generate_lesson_plan, extracted.text, ai_backend, depth)
        plan = ai_res.plan
        eta.refine_after_plan(len(plan.scenes), sum(len(s.turns) for s in plan.scenes))

        slug = re.sub(r"[^a-z0-9]+", "-", plan.topic_title.lower()).strip("-")[:36] or "lesson"
        lesson_id = f"{slug}-{uuid.uuid4().hex[:6]}"
        lesson_dir = LESSONS_DIR / lesson_id
        audio_dir = lesson_dir / "media" / "audio"
        lesson_dir.mkdir(parents=True, exist_ok=True)

        async def _build_lang_turns() -> Dict[str, Dict[str, List[Dict[str, str]]]]:
            base_turns = {sc.id: [{"speaker": t.speaker, "spoken": t.spoken, "caption": t.caption} for t in sc.turns] for sc in plan.scenes}
            out: Dict[str, Dict[str, List[Dict[str, str]]]] = {}
            extra_langs = [lg for lg in selected_langs if lg != "en"]
            translated = {}
            if extra_langs:
                pairs = await asyncio.gather(*(asyncio.to_thread(translate_turns_for_language, plan, lg, ai_backend) for lg in extra_langs))
                translated = dict(zip(extra_langs, pairs))
            for lg in selected_langs:
                out[lg] = base_turns if lg == "en" else translated[lg]
            return out

        timings: Optional[Dict[str, Any]] = None
        lang_turns_map: Dict[str, Dict[str, List[Dict[str, str]]]] = {}
        _emit(progress_hook, eta.enter_stage("verify", f"Verifying scenes & preparing {', '.join(lg.upper() for lg in selected_langs)} voiceover..."))

        for attempt in range(3):
            report = verify_lesson_plan(plan)
            if report.ok:
                dry_dir = TEMP_DIR / f"dry_{uuid.uuid4().hex[:8]}"
                dry_dir.mkdir(parents=True, exist_ok=True)
                dry_script = dry_dir / "dry_scene.py"
                classes = write_manim_script(plan, {"scenes": {s.id: {"duration": 1.0} for s in plan.scenes}}, dry_script)

                # Translate any extra regional languages alongside Manim dry-run
                dry_task = asyncio.to_thread(dry_run_manim_file, dry_script, dry_dir / "media", classes)
                trans_task = _build_lang_turns()
                manim_report, lang_turns_map = await asyncio.gather(dry_task, trans_task)
                if manim_report.ok:
                    break
                report = manim_report

            if attempt == 2:
                raise RuntimeError(f"Scene verification failed after self-repair attempts:\n{report.summary}")

            eta.repair_count += 1
            eta.stage_estimates["verify"] += 15.0
            _emit(progress_hook, eta.update_substep(attempt + 1, 3, f"Self-repairing scene JSON (attempt {eta.repair_count})..."))
            ai_res = await asyncio.to_thread(repair_lesson_plan, plan.model_dump(), report.summary, ai_backend)
            plan = ai_res.plan
            eta.refine_after_plan(len(plan.scenes), sum(len(s.turns) for s in plan.scenes))

        _emit(progress_hook, eta.enter_stage("audio", f"Synthesizing TTS for {', '.join(lg.upper() for lg in selected_langs)}..."))
        timings = await synthesize_multilang_audio(
            plan, lang_turns_map, audio_dir, tts_engine=tts_engine,
            on_progress=lambda d, t, m: _emit(progress_hook, eta.update_substep(d, t, m)),
        )

        _emit(progress_hook, eta.enter_stage("render", f"Rendering {len(plan.scenes)} Manim scenes concurrently & muxing..."))
        script_path = lesson_dir / "render_lesson.py"
        outputs = None
        for render_attempt in range(2):
            scene_classes = write_manim_script(plan, timings, script_path)
            try:
                outputs = await asyncio.to_thread(
                    render_and_mux_lesson, plan, script_path, scene_classes, audio_dir, timings, lesson_dir, quality_key,
                    lambda d, t, m: _emit(progress_hook, eta.update_substep(d, t, m)),
                )
                break
            except Exception as exc:
                if render_attempt == 1:
                    raise
                _emit(progress_hook, {"stage": "repair", "detail": f"Render interrupted ({str(exc)[:80]}) — notifying user & re-running automatically..."})
                # Clear custom_snippet fallback if a custom animation caused the runtime failure
                for sc in plan.scenes:
                    if sc.custom_snippet:
                        sc.custom_snippet = None
                        if sc.template == "custom":
                            sc.template = "step_diagram"
                            sc.params = {"nodes": [sc.title[:28], "Key Mechanism", "Result"], "descriptions": [t.caption[:80] for t in sc.turns[:3]]}

        eta.stage_actuals["render"] = round(time.time() - eta.stage_started_at, 2)
        total_elapsed = round(time.time() - eta.started_at, 1)
        waves = max(1, (len(plan.scenes) + 2) // 3)
        render_wave_sec = max(5.0, (eta.stage_actuals["render"] - len(selected_langs) * 4.5) / waves)
        _save_ema_stats(
            {
                "verify": eta.stage_actuals.get("verify", 0.0),
                "plan_ollama" if ai_res.provider == "ollama" else "plan_hf": eta.stage_actuals.get("plan", 0.0),
            },
            quality_key, render_wave_sec,
        )

        tel = {
            "peak_cpu_pct": round(max(cpu_samples), 1) if cpu_samples else 0.0,
            "avg_cpu_pct": round(sum(cpu_samples) / len(cpu_samples), 1) if cpu_samples else 0.0,
            "peak_ram_gb": round(max(ram_samples_gb), 2) if ram_samples_gb else 0.0,
            "samples": len(cpu_samples),
        }
        print(f"[TELEMETRY_SUMMARY] id={lesson_id} elapsed={total_elapsed}s avg_cpu={tel['avg_cpu_pct']}% peak_cpu={tel['peak_cpu_pct']}% peak_ram={tel['peak_ram_gb']} GB")

        manifest = {
            "id": lesson_id, "topic_title": plan.topic_title, "grade_hint": plan.grade_hint, "summary": plan.summary,
            "depth": depth, "languages": selected_langs, "lang_turns": lang_turns_map,
            "created_at": datetime.now(timezone.utc).isoformat(), "elapsed_sec": total_elapsed, "telemetry": tel,
            "source_kind": extracted.source_kind, "source_warnings": list(extracted.warnings),
            "ai_provider": ai_res.provider, "ai_model": ai_res.model, "repair_count": eta.repair_count,
            "tts_engine": timings["tts_engine_used"], "duration_sec": timings["total_duration"],
            "quality": quality_key, "files": outputs, "plan": plan.model_dump(),
        }
        (lesson_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        _emit(progress_hook, {
            "stage": "done", "stage_index": len(ETAEstimator.STAGE_ORDER),
            "detail": f"Ready in {total_elapsed}s ({outputs['size_mb']} MB, peak CPU {tel['peak_cpu_pct']}%)",
            "progress_pct": 100, "eta_sec": 0, "elapsed_sec": total_elapsed,
            "repair_count": eta.repair_count, "cpu_pct": tel["peak_cpu_pct"], "ram_gb": tel["peak_ram_gb"],
        })
        return manifest
    finally:
        stop_tel.set()
        await telemetry_task


def list_lessons() -> list[Dict[str, Any]]:
    """Load saved lessons ordered newest first."""
    ensure_dirs()
    items: list[Dict[str, Any]] = []
    for mpath in LESSONS_DIR.glob("*/manifest.json"):
        try:
            items.append(json.loads(mpath.read_text(encoding="utf-8")))
        except Exception:
            pass
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return items
