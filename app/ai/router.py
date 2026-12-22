"""Hybrid open-source AI router: Local Ollama GGUF + Hugging Face Inference API."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional

import httpx
import json_repair

from app.config import (
    get_hf_model,
    get_ollama_base_url,
    get_ollama_model,
    load_hf_tokens,
)
from app.ai.schema import LessonPlan

BackendChoice = Literal["auto", "ollama", "hf"]

SYSTEM_PROMPT = """You are ganitFlow, an expert STEM visual-explainer planner and Manim scene architect.
Ground EVERY mathematical fact, formula, and concept strictly in the user-supplied textbook/topic input.
Use simple, clear, pedagogical English. Include occasional short curiosity questions from speaker "pip" ("Wait—why does...?") answered clearly by speaker "teacher".

PEDAGOGICAL DEPTH RULES (CRITICAL):
- NEVER merely restate the topic title or repeat the user's prompt. Every scene must add real teaching value:
  1. Intuition & Motivation ("title_hook"): Why the concept works or why naive guesses fail.
  2. Visual Mechanism ("geometry_board", "graph_explorer", or "step_diagram"): Show how the parts relate visually.
  3. Concrete Worked Example ("equation_steps"): Walk through an actual numerical example step-by-step, explaining why each transformation holds.
  4. Key Takeaways & Practice ("recap_card"): 3-4 distinct insights (not repeating the title) plus a concrete numerical practice question.
- In JSON strings, ALWAYS double-escape LaTeX backslashes (e.g. "\\\\frac{a}{b}", "\\\\sqrt{25}", "\\\\boxed{5}", "\\\\text{ or }").

Return ONLY a valid JSON object matching this exact structure (do NOT put "|" choices inside values — pick ONE concrete value):
{
  "topic_title": "Pythagorean Theorem",
  "grade_hint": "Class 8-10",
  "summary": "1-2 sentence overview explaining the core mechanism and why it works.",
  "scenes": [
    {
      "id": "scene_1_hook",
      "title": "Why Does a^2 + b^2 = c^2?",
      "template": "title_hook",
      "turns": [
        {
          "speaker": "teacher",
          "spoken": "In any right triangle, the squares built on the two shorter legs always have the exact same combined area as the square on the longest side.",
          "caption": "Area of squares on legs a and b equals square on c: a^2 + b^2 = c^2."
        },
        {
          "speaker": "pip",
          "spoken": "Wait, why do we square the sides instead of just adding a plus b?",
          "caption": "Why square a and b instead of adding a + b?"
        }
      ],
      "params": {"subtitle": "Right Triangle Area Balance", "highlight_tex": "a^2 + b^2 = c^2"}
    }
  ]
}

CRITICAL VOICEOVER vs SUBTITLE RULE (Decoupled spoken vs caption):
- "spoken" is fed directly to English text-to-speech. NEVER put raw math symbols (=, +, *, /, ^, _), backslashes, or glued letter pairs like "ab=c" or "(1/2)ab" or "f(x)" inside "spoken". Write full spoken English words: e.g., "a times b equals c", "one half times a times b", "a squared plus b squared equals c squared", "f of x". Use natural punctuation (!, ?, —) for lively pacing.
- "caption" is shown visually in WebVTT subtitles. Put exact mathematical notation inside "caption": e.g., "ab = c", "(1/2)ab", "a^2 + b^2 = c^2", "f(x)".

Allowed values for "speaker": ONLY "teacher" or "pip" (pick ONE).
Allowed values for "template" and required "params" keys:
1. "title_hook": {"subtitle": "Hook question", "highlight_tex": "short LaTeX or text"}
2. "equation_steps": {"steps": ["x^2 - 5x + 6 = 0", "(x - 2)(x - 3) = 0", "x = 2 \\\\text{ or } x = 3"], "notes": ["Start with standard form", "Factor binomials", "Solve roots"]} (valid LaTeX, 2-4 steps)
3. "graph_explorer": {"expressions": ["x**2", "2*x"], "labels": ["f(x)=x^2", "f'(x)=2x"], "x_range": [-4, 4, 1], "y_range": [-2, 10, 2]} (Python math in x using + - * / ** sin cos tan exp sqrt abs pi)
4. "geometry_board": {"shape": "right_triangle", "labels": ["a", "b", "c"], "caption": "Visual relation"} (shape must be ONE of: "right_triangle", "circle_radius", "vector_add")
5. "step_diagram": {"nodes": ["Step 1", "Step 2", "Step 3"], "descriptions": ["Detail 1", "Detail 2", "Detail 3"]} (2-4 nodes)
6. "recap_card": {"bullets": ["Takeaway 1", "Takeaway 2", "Takeaway 3"], "practice_prompt": "Quick self-check question"}

Plan 4 to 5 focused scenes starting with "title_hook" and ending with "recap_card"."""

HF_FALLBACK_MODELS = [
    "Qwen/Qwen2.5-Coder-32B-Instruct",
    "Qwen/Qwen2.5-7B-Instruct",
    "meta-llama/Llama-3.1-8B-Instruct",
]


@dataclass
class AIResult:
    """Output and provenance of a lesson plan or repair generation call."""

    plan: LessonPlan
    provider: str
    model: str
    raw_text: str


def _repair_latex_escapes(value: Any) -> Any:
    """Restore JSON control-escape collisions like \\boxed -> \\x08oxed or \\frac -> \\x0crac."""
    if isinstance(value, str):
        s = value.replace("\x08", "\\b").replace("\x0c", "\\f").replace("\r", "\\r")
        s = re.sub(r"\t(?=(?:ext|imes|heta|au|an|riangle|op|o)\b)", r"\\t", s)
        return s.replace("\t", " ")
    if isinstance(value, list):
        return [_repair_latex_escapes(v) for v in value]
    if isinstance(value, dict):
        return {k: _repair_latex_escapes(v) for k, v in value.items()}
    return value


def extract_json_object(raw: str) -> Dict[str, Any]:
    """Parse strict, fenced, or slightly malformed JSON returned by open-source LLMs."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("Model returned an empty response.")
    for fn in (json.loads, json_repair.loads):
        try:
            obj = fn(text)
            if isinstance(obj, dict):
                return _repair_latex_escapes(obj)
        except Exception:
            pass
    raise ValueError(f"Model did not return a JSON object: {text[:240]}")


def check_backends() -> Dict[str, Any]:
    """Inspect reachability of local Ollama and Hugging Face Inference API config."""
    ollama_url = get_ollama_base_url()
    ollama_model = get_ollama_model()
    ollama_up = False
    installed_models: List[str] = []
    try:
        resp = httpx.get(f"{ollama_url}/api/tags", timeout=2.0)
        if resp.is_success:
            ollama_up = True
            installed_models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
    except Exception:
        pass

    hf_tokens = load_hf_tokens()
    return {
        "ollama": {
            "reachable": ollama_up,
            "base_url": ollama_url,
            "configured_model": ollama_model,
            "model_ready": any(ollama_model.split(":")[0] in m for m in installed_models),
            "installed_models": installed_models,
        },
        "huggingface": {
            "token_configured": bool(hf_tokens),
            "token_count": len(hf_tokens),
            "configured_model": get_hf_model(),
        },
    }


def _call_ollama(messages: List[Dict[str, str]], model: Optional[str] = None, timeout: int = 120, use_schema: bool = True) -> tuple[str, str]:
    base_url = get_ollama_base_url()
    target_model = model or get_ollama_model()
    payload = {
        "model": target_model,
        "messages": messages,
        "stream": False,
        "format": LessonPlan.model_json_schema() if use_schema else "json",
        "options": {"temperature": 0.2, "num_ctx": 4096},
    }
    resp = httpx.post(f"{base_url}/api/chat", json=payload, timeout=timeout)
    resp.raise_for_status()
    content = resp.json()["message"]["content"]
    return content, target_model


def _call_huggingface(messages: List[Dict[str, str]], model: Optional[str] = None) -> tuple[str, str]:
    token_entries = load_hf_tokens()
    if not token_entries:
        raise RuntimeError("No HF_TOKEN configured in .env; add a Hugging Face read token to use HF API.")

    from huggingface_hub import InferenceClient

    preferred = model or get_hf_model()
    candidates = [preferred] + [m for m in HF_FALLBACK_MODELS if m != preferred]
    last_err: Optional[Exception] = None

    for key_name, token in token_entries:
        for candidate in candidates:
            try:
                client = InferenceClient(model=candidate, token=token)
                resp = client.chat_completion(
                    messages=messages,
                    max_tokens=2200,
                    temperature=0.25,
                )
                content = resp.choices[0].message.content or ""
                if content.strip():
                    return content, candidate
            except Exception as exc:
                last_err = exc
                msg = str(exc).lower()
                # If token itself has 401/402/403 quota/auth issues, immediately rotate to next HF token
                if "402" in msg or "401" in msg or "403" in msg or "payment required" in msg:
                    break
    raise RuntimeError(f"All Hugging Face tokens/models failed: {last_err}")


def generate_lesson_plan(
    grounded_context: str,
    backend: BackendChoice = "auto",
    depth: str = "simple",
) -> AIResult:
    """Generate a structured LessonPlan from grounded textbook input at simple or deep depth."""
    depth_instruction = (
        "Explanation Depth = SIMPLE: Create EXACTLY 3 concise scenes (title_hook -> 1 core visual scene -> recap_card). Use everyday intuition, brief turns, minimal equations."
        if depth == "simple"
        else "Explanation Depth = DEEP: Create 5 thorough scenes (title_hook -> visual intuition -> formal equation_steps derivation -> worked numerical example -> recap_card). Cover edge cases and rigorous reasoning."
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"{depth_instruction}\n\n"
                "Create a structured educational animation plan strictly from this input:\n\n"
                f"{grounded_context}"
            ),
        },
    ]
    return _run_plan_messages(messages, backend=backend)


def _has_target_script(text: str, lang_code: str) -> bool:
    """Verify translated text actually uses the target script (Devanagari for hi/mr, Tamil for ta)."""
    if lang_code in ("hi", "mr"):
        return bool(re.search(r"[\u0900-\u097F]", text))
    if lang_code == "ta":
        return bool(re.search(r"[\u0B80-\u0BFF]", text))
    return True


def _gtx_translate(text: str, lang_code: str) -> str:
    """Zero-key fallback translator when local 3B coding models return untranslated English."""
    if not text.strip():
        return text
    resp = httpx.get(
        "https://translate.googleapis.com/translate_a/single",
        params={"client": "gtx", "sl": "en", "tl": lang_code, "dt": "t", "q": text},
        timeout=8.0,
    )
    resp.raise_for_status()
    data = resp.json()
    return "".join(seg[0] for seg in (data[0] or []) if seg and seg[0]) or text


def translate_turns_for_language(
    plan: LessonPlan,
    lang_code: str,
    backend: BackendChoice = "auto",
) -> Dict[str, List[Dict[str, str]]]:
    """Translate scene turns into natural regional prose (hi/mr/ta) without coding-LLM gibberish."""
    from app.render.audio_engine import math_to_spoken

    source_turns = {
        sc.id: [{"speaker": t.speaker, "spoken": math_to_spoken(t.spoken, "en"), "caption": math_to_spoken(t.caption or t.spoken, "en")} for t in sc.turns]
        for sc in plan.scenes
    }

    # Primary: direct neural translation of clean English math prose (fast, fluent hi/mr/ta)
    gtx_out: Dict[str, List[Dict[str, str]]] = {}
    gtx_ok = True
    for sc in plan.scenes:
        t_list: List[Dict[str, str]] = []
        for trn in source_turns[sc.id]:
            try:
                sp = _gtx_translate(trn["spoken"], lang_code)
                cp = _gtx_translate(trn["caption"], lang_code)
                if not _has_target_script(sp, lang_code):
                    gtx_ok = False
                t_list.append({"speaker": trn["speaker"], "spoken": sp, "caption": cp})
            except Exception:
                gtx_ok = False
                break
        if not gtx_ok:
            break
        gtx_out[sc.id] = t_list
    if gtx_ok and gtx_out:
        return gtx_out

    # Offline fallback: LLM translation if GTX is unreachable
    lang_names = {"hi": "Hindi (Devanagari)", "mr": "Marathi (Devanagari)", "ta": "Tamil (Tamil script)"}
    target_desc = lang_names.get(lang_code, lang_code)
    messages = [
        {
            "role": "system",
            "content": (
                f"Translate all 'spoken' and 'caption' strings into natural {target_desc}. "
                "Keep 'speaker' unchanged. Return ONLY valid JSON mapping each scene id to its turn list."
            ),
        },
        {"role": "user", "content": json.dumps(source_turns, ensure_ascii=False)},
    ]
    order = ["hf", "ollama"] if (backend == "auto" and load_hf_tokens()) else (["ollama", "hf"] if backend == "auto" else [backend])
    for provider in order:
        try:
            raw, _ = _call_ollama(messages, use_schema=False) if provider == "ollama" else _call_huggingface(messages)
            parsed = extract_json_object(raw)
            out: Dict[str, List[Dict[str, str]]] = {}
            valid_script = True
            for sc in plan.scenes:
                items = parsed.get(sc.id)
                if isinstance(items, list) and len(items) == len(sc.turns):
                    out[sc.id] = []
                    for i in range(len(sc.turns)):
                        sp = str(items[i].get("spoken") or source_turns[sc.id][i]["spoken"])
                        cp = str(items[i].get("caption") or source_turns[sc.id][i]["caption"])
                        if not _has_target_script(sp, lang_code):
                            valid_script = False
                        out[sc.id].append({"speaker": sc.turns[i].speaker, "spoken": sp, "caption": cp})
                else:
                    valid_script = False
                    break
            if valid_script and out:
                return out
        except Exception:
            continue
    return source_turns


def repair_lesson_plan(
    previous_json: Dict[str, Any],
    error_trace: str,
    backend: BackendChoice = "auto",
) -> AIResult:
    """Feed deterministic AST/LaTeX/Manim error trace back to open-source AI for targeted repair."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "The following LessonPlan JSON failed verification/rendering with this error:\n"
                f"ERROR:\n{error_trace[:1200]}\n\n"
                "Fix the invalid LaTeX/math expression/template parameters and return ONLY the corrected complete JSON:\n"
                f"{json.dumps(previous_json, indent=2)}"
            ),
        },
    ]
    return _run_plan_messages(messages, backend=backend)


def _run_plan_messages(messages: List[Dict[str, str]], backend: BackendChoice) -> AIResult:
    order = ["ollama", "hf"] if backend == "auto" else [backend]
    errors: List[str] = []

    for provider in order:
        try:
            raw_text, used_model = (
                _call_ollama(messages) if provider == "ollama" else _call_huggingface(messages)
            )
            parsed = extract_json_object(raw_text)
            plan = LessonPlan.model_validate(parsed)
            return AIResult(plan=plan, provider=provider, model=used_model, raw_text=raw_text)
        except Exception as exc:
            errors.append(f"{provider}: {exc}")

    raise RuntimeError("Open-source AI planning failed -> " + " | ".join(errors))
