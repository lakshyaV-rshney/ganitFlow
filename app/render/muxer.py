"""Parallel isolated Manim scene rendering and per-language clean MP4 + VTT/SRT packaging."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.ai.schema import LessonPlan
from app.config import QUALITY_PROFILES, find_ffmpeg, silent_subprocess_kwargs
from app.render.audio_engine import SUPPORTED_LANGUAGES


def render_and_mux_lesson(
    plan: LessonPlan,
    script_path: Path,
    scene_classes: List[str],
    audio_dir: Path,
    timings: Dict[str, Any],
    lesson_dir: Path,
    quality_key: str = "low",
    on_progress: Optional[Callable[[int, int, str], None]] = None,
) -> Dict[str, Any]:
    """Render shared Manim scenes concurrently once, then emit clean MP4 + VTT/SRT per selected language."""
    profile = QUALITY_PROFILES.get(quality_key, QUALITY_PROFILES["low"])
    ffmpeg_bin = find_ffmpeg()
    media_dir, segments_dir = lesson_dir / "media", lesson_dir / "media" / "segments"
    segments_dir.mkdir(parents=True, exist_ok=True)

    langs_meta: Dict[str, Any] = timings["languages"]
    total_steps = len(scene_classes) + len(langs_meta)
    done_steps = 0
    max_workers = min(3, max(1, len(scene_classes)), max(1, (os.cpu_count() or 4) // 3))
    if on_progress:
        on_progress(0, total_steps, f"Rendering {len(scene_classes)} Manim scenes ({max_workers}x parallel)...")

    def _render_scene(s_idx: int) -> Tuple[int, Path]:
        cls_name = scene_classes[s_idx]
        w_media = media_dir / f"w_{s_idx:02d}"
        w_media.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [sys.executable, "-m", "manim", profile.flag, "-v", "ERROR", "--progress_bar", "none", "--media_dir", str(w_media), str(script_path), cls_name],
            capture_output=True, text=True, timeout=600, **silent_subprocess_kwargs(),
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Manim render failed on {cls_name}:\n{(proc.stderr or proc.stdout)[-1500:]}")
        raw_mp4 = w_media / "videos" / script_path.stem / profile.manim_folder / f"{cls_name}.mp4"
        if not raw_mp4.exists():
            raise FileNotFoundError(f"Rendered Manim output missing: {raw_mp4}")
        return s_idx, raw_mp4

    raw_map: Dict[int, Path] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for fut in as_completed(pool.submit(_render_scene, i) for i in range(len(scene_classes))):
            idx, raw_path = fut.result()
            raw_map[idx] = raw_path
            done_steps += 1
            if on_progress:
                on_progress(done_steps, total_steps, f"Rendered Manim scene {done_steps}/{len(scene_classes)}")

    # Mux clean MP4 + VTT/SRT for each selected language cleanly from the same raw Manim renders
    lang_outputs: Dict[str, Any] = {}
    for lg, lg_meta in langs_meta.items():
        seg_paths: List[Path] = []
        for s_idx, spec in enumerate(plan.scenes):
            sc_audio = audio_dir / lg_meta["scenes"][spec.id]["audio_file"]
            seg_mp4 = segments_dir / f"seg_{lg}_{s_idx:02d}_{spec.id}.mp4"
            subprocess.run(
                [
                    ffmpeg_bin, "-y", "-loglevel", "error", "-nostats", "-i", str(raw_map[s_idx]), "-i", str(sc_audio),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(profile.crf), "-pix_fmt", "yuv420p",
                    "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-af", "apad", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-sn", "-shortest", str(seg_mp4),
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **silent_subprocess_kwargs(),
            )
            seg_paths.append(seg_mp4)

        concat_txt = segments_dir / f"concat_{lg}.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_paths), encoding="utf-8")

        clean_mp4 = lesson_dir / f"lesson_clean_{lg}.mp4"
        srt_dst = lesson_dir / f"lesson_{lg}.srt"
        vtt_dst = lesson_dir / f"lesson_{lg}.vtt"
        shutil.copy2(audio_dir / lg_meta["srt"], srt_dst)
        shutil.copy2(audio_dir / lg_meta["vtt"], vtt_dst)

        subprocess.run(
            [ffmpeg_bin, "-y", "-loglevel", "error", "-nostats", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", "-sn", "-movflags", "+faststart", str(clean_mp4)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **silent_subprocess_kwargs(),
        )
        done_steps += 1
        if on_progress:
            on_progress(done_steps, total_steps, f"Muxed clean MP4 [{lg.upper()}]")

        lang_outputs[lg] = {
            "label": SUPPORTED_LANGUAGES.get(lg, {}).get("label", lg.upper()),
            "clean_mp4": clean_mp4.name,
            "vtt": vtt_dst.name,
            "srt": srt_dst.name,
            "size_mb": round(clean_mp4.stat().st_size / (1024 * 1024), 2),
        }

    primary_lg = next(iter(lang_outputs))
    primary = lang_outputs[primary_lg]
    return {
        "clean_mp4": primary["clean_mp4"],
        "vtt": primary["vtt"],
        "srt": primary["srt"],
        "size_mb": primary["size_mb"],
        "languages": lang_outputs,
    }
