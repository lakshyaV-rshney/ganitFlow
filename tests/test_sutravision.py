"""Unit and integration smoke tests for ganitFlow."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ai.router import extract_json_object  # noqa: E402
from app.ai.schema import LessonPlan  # noqa: E402
from app.ai.verifier import audit_python_ast, dry_run_manim_file, validate_math_expression, verify_lesson_plan  # noqa: E402
from app.ingestion.extractor import merge_grounded_inputs  # noqa: E402
from app.pipeline import ETAEstimator  # noqa: E402
from app.render.audio_engine import SUPPORTED_LANGUAGES, math_to_spoken  # noqa: E402
from app.render.scene_builder import write_manim_script  # noqa: E402


SAMPLE_PLAN_DICT = {
    "topic_title": "Pythagorean Theorem Intuition",
    "grade_hint": "Class 8-10",
    "summary": "Visual proof and numeric example of a^2 + b^2 = c^2 on a right triangle.",
    "scenes": [
        {
            "id": "hook",
            "title": "Why Does a^2 + b^2 = c^2?",
            "template": "title_hook",
            "turns": [
                {
                    "speaker": "teacher",
                    "spoken": "Let us see how the sides of a right triangle balance each other visually.",
                    "caption": "Right triangles always obey a^2 + b^2 = c^2.",
                },
                {
                    "speaker": "pip",
                    "spoken": "Wait, why does squaring the two shorter sides match the long side?",
                    "caption": "Why does a^2 + b^2 equal c^2?",
                },
            ],
            "params": {"subtitle": "Right Triangle Area Balance", "highlight_tex": "a^2 + b^2 = c^2"},
        },
        {
            "id": "triangle",
            "title": "Right Triangle Anatomy",
            "template": "geometry_board",
            "turns": [
                {
                    "speaker": "teacher",
                    "spoken": "Label the perpendicular legs a and b, and the hypotenuse c.",
                    "caption": "Legs a, b meet at 90 degrees opposite hypotenuse c.",
                }
            ],
            "params": {"shape": "right_triangle", "labels": ["a = 3", "b = 4", "c = 5"], "caption": "3-4-5 Right Triangle"},
        },
        {
            "id": "steps",
            "title": "Solving 3-4-5 Example",
            "template": "equation_steps",
            "turns": [
                {
                    "speaker": "teacher",
                    "spoken": "Plug in three and four, add nine and sixteen to get twenty five, so c is five.",
                    "caption": "3^2 + 4^2 = 9 + 16 = 25 => c = 5.",
                }
            ],
            "params": {
                "steps": ["a^2 + b^2 = c^2", "3^2 + 4^2 = 9 + 16 = 25", "c = \\sqrt{25} = 5"],
                "notes": ["Start with identity", "Substitute a=3, b=4", "Take positive square root"],
            },
        },
        {
            "id": "recap",
            "title": "Quick Recap",
            "template": "recap_card",
            "turns": [
                {
                    "speaker": "teacher",
                    "spoken": "Remember the hypotenuse is always across from the ninety degree corner.",
                    "caption": "Hypotenuse c is always opposite the 90-degree angle.",
                }
            ],
            "params": {
                "bullets": ["Only applies to right-angled triangles", "Sum of leg squares equals hypotenuse square"],
                "practice_prompt": "Find c when a = 6 and b = 8.",
            },
        },
    ],
}


class TestAIExtractionAndVerification(unittest.TestCase):
    def test_extract_json_fenced_and_prose(self):
        raw = "Sure! Here is the plan:\n```json\n{\"topic_title\": \"Test\", \"scenes\": []}\n```\nHope this helps."
        obj = extract_json_object(raw)
        self.assertEqual(obj["topic_title"], "Test")

    def test_verifier_passes_valid_plan(self):
        plan = LessonPlan.model_validate(SAMPLE_PLAN_DICT)
        report = verify_lesson_plan(plan)
        self.assertTrue(report.ok, report.summary)

    def test_verifier_blocks_unbalanced_latex_and_unsafe_ast(self):
        bad = LessonPlan.model_validate({
            **SAMPLE_PLAN_DICT,
            "scenes": [
                {
                    "id": "bad_eq",
                    "title": "Bad LaTeX",
                    "template": "equation_steps",
                    "turns": [{"speaker": "teacher", "spoken": "Oops equation.", "caption": "Oops."}],
                    "params": {"steps": ["\\frac{1}{2"]},
                },
                SAMPLE_PLAN_DICT["scenes"][1],
            ],
        })
        report = verify_lesson_plan(bad)
        self.assertFalse(report.ok)

        self.assertTrue(audit_python_ast("import os\nos.system('whoami')"))
        self.assertTrue(validate_math_expression("__import__('os').system('ls')"))
        self.assertEqual(validate_math_expression("sin(x) + 2*x**2"), [])


class TestIngestionPDFAndOCR(unittest.TestCase):
    def test_pymupdf_extraction(self):
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Newton Second Law: Force equals mass times acceleration, F = m * a.")
        pdf_bytes = doc.tobytes()
        doc.close()

        extracted = merge_grounded_inputs(topic_prompt="Explain F=ma", filename="physics.pdf", file_bytes=pdf_bytes)
        self.assertEqual(extracted.source_kind, "mixed")
        self.assertIn("Newton Second Law", extracted.text)

    def test_rapidocr_extraction_smoke(self):
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (520, 120), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.text((24, 42), "Pythagoras Theorem a2 + b2 = c2", fill=(0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="PNG")

        extracted = merge_grounded_inputs(filename="board.png", file_bytes=buf.getvalue())
        self.assertEqual(extracted.source_kind, "image")
        self.assertGreater(extracted.char_count, 10)


class TestManimDryRunAndAPI(unittest.TestCase):
    def test_manim_script_compile_and_dry_run(self):
        plan = LessonPlan.model_validate(SAMPLE_PLAN_DICT)
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            script = tmp / "sample_scene.py"
            dry_timings = {"scenes": {s["id"]: {"duration": 1.0} for s in SAMPLE_PLAN_DICT["scenes"]}}
            classes = write_manim_script(plan, dry_timings, script)
            report = dry_run_manim_file(script, tmp / "media", classes)
            self.assertTrue(report.ok, report.summary)

    def test_fastapi_routes_load_and_delete(self):
        from fastapi.testclient import TestClient
        from app.config import LESSONS_DIR
        from app.main import app

        client = TestClient(app)
        res = client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("hi", body["languages"])
        self.assertIn("mr", body["languages"])

        index_res = client.get("/")
        self.assertEqual(index_res.status_code, 200)
        self.assertIn("ganitFlow", index_res.text)
        self.assertIn("eta-pill", index_res.text)
        self.assertIn("lang-chips", index_res.text)
        self.assertIn("settings-modal", index_res.text)
        self.assertIn("delete-modal", index_res.text)
        self.assertIn("delete-hold-btn", index_res.text)
        self.assertIn("file-dropzone", index_res.text)
        self.assertIn("lesson-search", index_res.text)
        self.assertEqual(client.get("/favicon.ico").status_code, 200)

        settings_res = client.get("/api/settings")
        self.assertEqual(settings_res.status_code, 200)
        self.assertIn("env_path", settings_res.json())
        self.assertIn("ollama_model", settings_res.json())

        # Create a temporary dummy lesson folder and verify DELETE /api/lessons/{id} removes it safely
        dummy_id = "unit-test-temp-delete"
        dummy_dir = LESSONS_DIR / dummy_id
        dummy_dir.mkdir(parents=True, exist_ok=True)
        (dummy_dir / "manifest.json").write_text("{}", encoding="utf-8")
        del_res = client.delete(f"/api/lessons/{dummy_id}")
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(dummy_dir.exists())

    def test_eta_estimator_progress_and_refinement(self):
        eta = ETAEstimator(has_file=True, ai_backend="ollama", quality_key="low", depth="deep", num_langs=2)
        s1 = eta.snapshot()
        self.assertGreater(s1["eta_sec"], 60)
        eta.refine_after_plan(num_scenes=5, num_turns=8)
        s2 = eta.enter_stage("render", "Rendering 5 scenes...")
        self.assertEqual(s2["stage_index"], 4)
        s3 = eta.update_substep(4, 7, "Rendered Manim scene 4/5")
        self.assertGreater(s3["progress_pct"], s2["progress_pct"])

    def test_math_to_spoken_and_languages(self):
        self.assertGreaterEqual(len(SUPPORTED_LANGUAGES), 3)
        self.assertEqual(math_to_spoken("ab=c"), "A times B equals C")
        self.assertEqual(math_to_spoken("Area is (1/2)ab"), "Area is one half times A times B")
        self.assertEqual(math_to_spoken("a^2 + b^2 = c^2"), "A squared plus B squared equals C squared")
        self.assertEqual(math_to_spoken("a ^ 2 + b ^ 2"), "A squared plus B squared")
        self.assertNotIn("^", math_to_spoken("x ^ y"))
        self.assertIn("A equals 5. B equals 7", math_to_spoken("a = 5, b = 7"))
        self.assertIn("3, 4, 5", math_to_spoken("Check a 3-4-5 triangle."))
        self.assertIn("is at", math_to_spoken("The box is at rest as we check."))

        from app.render.audio_engine import sanitize_subtitle_text
        sub = sanitize_subtitle_text("Car's speed obeys a^2 + b^2 = c^2!", speaker="pip")
        self.assertEqual(sub, "Pip: Car's speed obeys A squared plus B squared equals C squared!")
        self.assertNotIn("^", sub)
        hi_sub = sanitize_subtitle_text("पाइथागोरस प्रमेय लागू होता है।", speaker="teacher", lang="hi")
        self.assertIn("पाइथागोरस", hi_sub)
        self.assertIn("प्रमेय", hi_sub)

        import subprocess
        from app.config import find_ffmpeg, silent_subprocess_kwargs
        from app.render.audio_engine import _concat_scene_turns
        ff = find_ffmpeg()
        with tempfile.TemporaryDirectory() as td:
            p1, p2, out = Path(td) / "a.mp3", Path(td) / "b.mp3", Path(td) / "out.mp3"
            for p in (p1, p2):
                subprocess.run([ff, "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.4", "-ar", "48000", "-ac", "2", "-c:a", "libmp3lame", str(p)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **silent_subprocess_kwargs())
            _concat_scene_turns([p1, p2], out, ff)
            self.assertTrue(out.exists() and out.stat().st_size > 500)

    def test_latex_escape_recovery_and_guardrails(self):
        # Single-backslash \boxed{5} inside JSON turns into \x08oxed{5} -> must be recovered
        raw = '{"topic_title": "Test", "scenes": [], "step": "\\boxed{5}"}'
        obj = extract_json_object(raw)
        self.assertEqual(obj["step"], "\\boxed{5}")

        bad_plan = LessonPlan.model_validate(SAMPLE_PLAN_DICT)
        bad_plan.scenes[2].params["steps"] = ["c = \x08oxed{5}"]
        report = verify_lesson_plan(bad_plan)
        self.assertFalse(report.ok)
        self.assertTrue(any("control character" in i or "corrupted escape" in i for i in report.issues))

        from app.render.scene_builder import MANIM_HEADER

        ns = {}
        exec(compile(MANIM_HEADER, "<manim_header>", "exec"), ns)
        formatted = ns["format_math_for_text"]("Pythagorean Theorem: a^2 + b^2 = c^2")
        self.assertEqual(formatted, "Pythagorean Theorem: a² + b² = c²")
        self.assertNotIn("^", formatted)
        self.assertEqual(ns["_clean_tex"]("c = \x08oxed{5}"), r"c = \boxed{5}")
        for helper in (
            "animate_tangent_slope", "animate_area_under_curve", "animate_pythagoras_squares",
            "animate_3d_surface", "animate_3d_parametric_helix", "animate_vectors",
            "animate_wave_motion", "animate_circle_theorems", "animate_matrix_transform",
            "animate_binary_tree", "animate_pendulum_oscillation",
        ):
            self.assertTrue(hasattr(ns["BaseExplainerScene"], helper), f"Missing helper: {helper}")

        # Verify custom Manim scene using composable animate_tangent_slope helper dry-runs cleanly
        custom_plan = LessonPlan.model_validate({
            **SAMPLE_PLAN_DICT,
            "scenes": [
                {
                    "id": "custom_tangent",
                    "title": "Derivative as Tangent Slope",
                    "template": "custom",
                    "turns": [{"speaker": "teacher", "spoken": "Watch the secant line approach the tangent slope.", "caption": "Secant approaches tangent."}],
                    "params": {},
                    "custom_snippet": "self.animate_tangent_slope(expr='x**2', x0=1.0, x1=2.4, label='f(x)=x^2', stage_floor=stage_floor, max_top=max_top)",
                },
                *SAMPLE_PLAN_DICT["scenes"][1:],
            ],
        })
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "custom_test.py"
            classes = write_manim_script(custom_plan, {"scenes": {s.id: {"duration": 2.0} for s in custom_plan.scenes}}, sp)
            dry_rep = dry_run_manim_file(sp, Path(td) / "media", classes)
            self.assertTrue(dry_rep.ok, dry_rep.summary)

    def test_local_env_settings_roundtrip_and_masking(self):
        import os
        from app.config import get_settings_snapshot, update_local_env

        orig_gem = os.environ.get("GEMINI_API_KEY")
        orig_gem1 = os.environ.get("GEMINI_API_KEY_1")
        try:
            with tempfile.TemporaryDirectory() as tmp_str:
                tmp_env = Path(tmp_str) / ".env"
                snap = update_local_env(
                    gemini_keys="AIzaSyTestKey123456, AIzaSySecondKey9876",
                    env_path=tmp_env,
                )
                self.assertTrue(snap["gemini_configured"])
                self.assertEqual(snap["gemini_count"], 2)
                self.assertTrue(all("••••" in m for m in snap["gemini_masked"]))
                self.assertNotIn("AIzaSyTestKey123456", str(snap))
                content = tmp_env.read_text(encoding="utf-8")
                self.assertIn("GEMINI_API_KEY", content)
                self.assertIn("GEMINI_API_KEY_1", content)

                cleared = update_local_env(clear_gemini=True, env_path=tmp_env)
                self.assertFalse(cleared["gemini_configured"])
                self.assertEqual(get_settings_snapshot(tmp_env)["gemini_count"], 0)
        finally:
            if orig_gem is None:
                os.environ.pop("GEMINI_API_KEY", None)
            else:
                os.environ["GEMINI_API_KEY"] = orig_gem
            if orig_gem1 is None:
                os.environ.pop("GEMINI_API_KEY_1", None)
            else:
                os.environ["GEMINI_API_KEY_1"] = orig_gem1


if __name__ == "__main__":
    unittest.main()
