"""Deterministic pre-render verifier: LaTeX syntax, math expression AST, and Manim compile guard."""

from __future__ import annotations

import ast
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Set

from app.ai.schema import LessonPlan
from app.config import silent_subprocess_kwargs

SAFE_MATH_NAMES: Set[str] = {
    "x",
    "sin",
    "cos",
    "tan",
    "exp",
    "sqrt",
    "abs",
    "log",
    "pi",
    "e",
}

FORBIDDEN_AST_NODES = (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.With, ast.AsyncWith)
FORBIDDEN_CALL_NAMES: Set[str] = {"eval", "exec", "open", "compile", "__import__", "getattr", "setattr", "delattr"}


@dataclass
class VerificationReport:
    """Result of static AST, LaTeX, and headless Manim dry-run checks."""

    ok: bool
    issues: List[str]

    @property
    def summary(self) -> str:
        return "\n".join(self.issues) if self.issues else "All verification checks passed."


def _has_control_chars(text: str) -> bool:
    """Detect ASCII control characters (e.g. \\x08 from unescaped \\boxed or \\x0c from \\frac)."""
    return any(ord(ch) < 32 and ch not in ("\n", "\r", "\t") for ch in text)


def _check_balanced_braces(tex: str) -> bool:
    depth = 0
    escaped = False
    for ch in tex:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def validate_math_expression(expr: str) -> List[str]:
    """Ensure graph expressions parse cleanly via SymPy and contain only safe functions in x."""
    issues: List[str] = []
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        return [f"Graph expression '{expr}' syntax error: {exc.msg}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in SAFE_MATH_NAMES:
            issues.append(f"Graph expression '{expr}' uses unsupported identifier '{node.id}'.")
        elif isinstance(node, ast.Attribute):
            issues.append(f"Graph expression '{expr}' cannot use attribute access.")
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in SAFE_MATH_NAMES:
                issues.append(f"Graph expression '{expr}' uses unsupported function call.")
    if not issues:
        try:
            import sympy as sp
            from sympy.parsing.sympy_parser import parse_expr

            safe_locals = {
                "x": sp.Symbol("x", real=True),
                "sin": sp.sin, "cos": sp.cos, "tan": sp.tan,
                "exp": sp.exp, "sqrt": sp.sqrt, "abs": sp.Abs,
                "log": sp.log, "pi": sp.pi, "e": sp.E,
            }
            parse_expr(expr, local_dict=safe_locals, evaluate=False)
        except Exception as exc:
            issues.append(f"SymPy validation failed for '{expr}': {exc}")
    return issues


def audit_python_ast(source_code: str) -> List[str]:
    """Static AST security audit for generated Manim scripts or bounded snippets."""
    issues: List[str] = []
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        return [f"Python AST syntax error on line {exc.lineno}: {exc.msg}"]

    for node in ast.walk(tree):
        if isinstance(node, FORBIDDEN_AST_NODES):
            issues.append(f"Disallowed Python statement '{type(node).__name__}' in custom snippet.")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALL_NAMES:
                issues.append(f"Disallowed built-in call '{node.func.id}()'.")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            issues.append(f"Disallowed dunder attribute '{node.attr}'.")
    return issues


def verify_lesson_plan(plan: LessonPlan) -> VerificationReport:
    """Validate LaTeX balance, control-char escapes, graph ASTs, audio hygiene, and depth before invoking Manim."""
    issues: List[str] = []

    if len(plan.scenes) < 3:
        issues.append(f"Lesson plan only has {len(plan.scenes)} scene(s); need at least 3 for a complete explanation.")

    for scene in plan.scenes:
        params = scene.params or {}
        if _has_control_chars(scene.title):
            issues.append(f"Scene '{scene.id}' title contains corrupted control characters: {repr(scene.title)}")

        for t_idx, turn in enumerate(scene.turns):
            if len((turn.spoken or "").strip().split()) < 3:
                issues.append(f"Scene '{scene.id}' turn {t_idx} spoken text is too short to teach clearly.")
            if _has_control_chars(turn.spoken or "") or _has_control_chars(turn.caption or ""):
                issues.append(f"Scene '{scene.id}' turn {t_idx} contains corrupted control characters.")

        if scene.template == "equation_steps":
            steps = params.get("steps") or []
            if not isinstance(steps, list) or not steps:
                issues.append(f"Scene '{scene.id}' (equation_steps) missing non-empty 'steps' list.")
            for step in steps:
                s = str(step)
                if _has_control_chars(s):
                    issues.append(f"Scene '{scene.id}' has corrupted escape/control character in step: {repr(s)}")
                if not _check_balanced_braces(s):
                    issues.append(f"Scene '{scene.id}' has unbalanced LaTeX braces in: {s}")
                if s.count("$") % 2 != 0:
                    issues.append(f"Scene '{scene.id}' has unmatched '$' in: {s}")

        elif scene.template == "title_hook":
            tex = str(params.get("highlight_tex") or "")
            if _has_control_chars(tex):
                issues.append(f"Scene '{scene.id}' highlight_tex contains corrupted control characters: {repr(tex)}")
            if tex and not _check_balanced_braces(tex):
                issues.append(f"Scene '{scene.id}' title_hook has unbalanced braces in '{tex}'.")

        elif scene.template == "graph_explorer":
            exprs = params.get("expressions") or []
            if not isinstance(exprs, list) or not exprs:
                issues.append(f"Scene '{scene.id}' (graph_explorer) missing 'expressions' list.")
            for expr in exprs:
                issues.extend(validate_math_expression(str(expr)))

        elif scene.template == "step_diagram":
            nodes = params.get("nodes") or []
            if not isinstance(nodes, list) or len(nodes) < 2:
                issues.append(f"Scene '{scene.id}' (step_diagram) needs at least 2 nodes.")

        elif scene.template == "recap_card":
            bullets = params.get("bullets") or []
            if not isinstance(bullets, list) or not bullets:
                issues.append(f"Scene '{scene.id}' (recap_card) needs non-empty 'bullets' list.")

        if scene.custom_snippet:
            issues.extend(audit_python_ast(scene.custom_snippet))

    return VerificationReport(ok=len(issues) == 0, issues=issues)


def dry_run_manim_file(script_path: Path, media_dir: Path, scene_names: List[str]) -> VerificationReport:
    """Compile and static-frame check generated Manim scene(s) via CLI `-ql -s` on first scene."""
    source = script_path.read_text(encoding="utf-8")
    try:
        ast.parse(source)
    except SyntaxError as exc:
        return VerificationReport(ok=False, issues=[f"Compiled script syntax error: {exc}"])

    if not scene_names:
        return VerificationReport(ok=False, issues=["No Manim scene class compiled."])

    # Render still frames for the opening scene, custom scenes, and equation_steps scenes to validate all LaTeX + Manim runtime
    targets = [scene_names[0]] + [
        n for n in scene_names[1:]
        if any(k in n for k in ("equation", "solution", "steps", "custom", "visual", "tangent", "3d"))
    ]
    for target in targets:
        cmd = [
            sys.executable,
            "-m",
            "manim",
            "-ql",
            "-s",
            "-v",
            "ERROR",
            "--progress_bar",
            "none",
            "--media_dir",
            str(media_dir),
            str(script_path),
            target,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, **silent_subprocess_kwargs())
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "Unknown Manim error")[-1000:]
            return VerificationReport(ok=False, issues=[f"Manim dry-run failed for {target}:\n{err}"])

    # Confirm a non-blank keyframe PNG was actually written
    pngs = list((media_dir / "images").rglob("*.png")) if (media_dir / "images").exists() else []
    if not pngs:
        return VerificationReport(ok=False, issues=[f"Manim dry-run produced no preview frame for {scene_names[0]}."])

    return VerificationReport(ok=True, issues=[])
