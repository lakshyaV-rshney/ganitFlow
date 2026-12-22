"""Compiles a verified LessonPlan + Mutagen timings into a safe-zone Manim script following SKILL.md."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from app.ai.schema import LessonPlan

MANIM_HEADER = '''"""Auto-generated verified SutraVision Manim script (reserved subtitle safe zone)."""

from __future__ import annotations

import math
import re
import subprocess
import sys
import numpy as np
from manim import *

if sys.platform == "win32":
    _ORIG_POPEN_INIT = subprocess.Popen.__init__

    def _silent_popen_init(self, args, *p_args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        si = kwargs.get("startupinfo") or subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        kwargs["startupinfo"] = si
        return _ORIG_POPEN_INIT(self, args, *p_args, **kwargs)

    subprocess.Popen.__init__ = _silent_popen_init

# Architectural Dark Mode + Semantic Blue / Red Highlights (SKILL.md Section 4)
BG_DARK = "#0a0a0c"
CARD_FILL = "#121216"
ELEVATED_FILL = "#1a1a20"
BORDER_INK = "#2f2f38"
CRISP_WHITE = "#f4f4f5"
MUTED_TEXT = "#a1a1aa"
ACCENT_BLUE = "#38bdf8"
ACCENT_RED = "#ef4444"
ACCENT_AMBER = "#fbbf24"
ACCENT_GREEN = "#34d399"
BLUSH_PINK = "#fb7185"

SAFE_WIDTH = 12.2
# Reserve bottom ~22% (y < -2.18) exclusively for WebVTT subtitles so text never collides
SUBTITLE_SAFE_MIN_Y = -2.15
STAGE_TOP_MAX_Y = 3.55
UI_FONT = "Segoe UI"


_SUP_MAP = str.maketrans("0123456789+-=()nijk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱʲᵏ")
_SUB_MAP = str.maketrans("0123456789+-=()", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎")


def _clean_tex(tex: str) -> str:
    """Repair accidental JSON control-escape collisions before passing to LaTeX."""
    bs = chr(92)
    s = (tex or "").replace(chr(8), bs + "b").replace(chr(12), bs + "f").replace(chr(13), bs + "r")
    s = re.sub("\\t(?=(?:ext|imes|heta|au|an|riangle|op|o)\\b)", bs + bs + "t", s)
    return s.replace(chr(9), " ").replace("$", "").strip()


def format_math_for_text(content: str) -> str:
    """Convert inline LaTeX / caret exponents into crisp Unicode math via pylatexenc + Unicode maps."""
    s = _clean_tex(content)
    s = re.sub(r"\\\\frac\\{([^{}]+)\\}\\{([^{}]+)\\}", r"(\\1)/(\\2)", s)
    s = re.sub(r"\\\\boxed\\{([^{}]+)\\}", r"[\\1]", s)
    s = re.sub(r"\\^\\{([0-9+\\-=()nijk]+)\\}", lambda m: m.group(1).translate(_SUP_MAP), s)
    s = re.sub(r"\\^([0-9nijk])", lambda m: m.group(1).translate(_SUP_MAP), s)
    s = re.sub(r"_\\{([0-9+\\-=()]+)\\}", lambda m: m.group(1).translate(_SUB_MAP), s)
    s = re.sub(r"_([0-9])", lambda m: m.group(1).translate(_SUB_MAP), s)
    try:
        from pylatexenc.latex2text import LatexNodes2Text

        s = LatexNodes2Text().latex_to_text(s)
    except Exception:
        pass
    return re.sub(r"\\s{2,}", " ", s).strip()


def safe_mathtex(tex: str, font_size: int = 36, color: str = CRISP_WHITE):
    """Render crisp vector MathTex (stroke_width=0.75) with safe Unicode Text fallback."""
    cleaned = _clean_tex(tex)
    try:
        mob = MathTex(cleaned, font_size=font_size, color=color, stroke_width=0.75, fill_opacity=1.0)
    except Exception:
        mob = Text(format_math_for_text(cleaned), font=UI_FONT, font_size=max(20, int(font_size * 0.62)), color=color)
    if mob.width > SAFE_WIDTH:
        mob.scale_to_fit_width(SAFE_WIDTH)
    return mob


def safe_text(content: str, font_size: int = 24, color: str = CRISP_WHITE, max_w: float = SAFE_WIDTH, weight=NORMAL):
    mob = Text(format_math_for_text(content), font=UI_FONT, font_size=font_size, color=color, weight=weight)
    if mob.width > max_w:
        mob.scale_to_fit_width(max_w)
    return mob


def clamp_to_safe_stage(mob, min_y: float = SUBTITLE_SAFE_MIN_Y, max_y: float = STAGE_TOP_MAX_Y):
    """Keep every visual mobject strictly above the reserved bottom subtitle zone."""
    avail_h = max(1.2, max_y - min_y)
    if mob.height > avail_h:
        mob.scale_to_fit_height(avail_h)
    if mob.get_bottom()[1] < min_y:
        mob.shift(UP * (min_y - mob.get_bottom()[1]))
    if mob.get_top()[1] > max_y:
        mob.shift(DOWN * (mob.get_top()[1] - max_y))
    return mob


def make_header(title: str, subtitle: str = ""):
    bar = safe_text(title, font_size=32, color=CRISP_WHITE, max_w=SAFE_WIDTH, weight=BOLD)
    bar.to_edge(UP, buff=0.35)
    rule = Line(LEFT * 5.8, RIGHT * 5.8, color=BORDER_INK, stroke_width=1.8).next_to(bar, DOWN, buff=0.14)
    grp = VGroup(bar, rule)
    if subtitle:
        sub = safe_text(subtitle, font_size=19, color=ACCENT_BLUE).next_to(rule, DOWN, buff=0.12)
        grp.add(sub)
    return grp


def build_pip_mascot() -> VGroup:
    """Compact origami fox-sprite companion aligned to SKILL.md Section 3C."""
    head = Circle(radius=0.22, fill_color="#18181f", fill_opacity=1, stroke_color=CRISP_WHITE, stroke_width=1.8)
    ear_l = Polygon([-0.19, 0.14, 0], [-0.07, 0.36, 0], [0.02, 0.19, 0], fill_color="#18181f", fill_opacity=1, stroke_color=BLUSH_PINK, stroke_width=1.5)
    ear_r = Polygon([0.19, 0.14, 0], [0.07, 0.36, 0], [-0.02, 0.19, 0], fill_color="#18181f", fill_opacity=1, stroke_color=BLUSH_PINK, stroke_width=1.5)
    eye_l = Dot([-0.075, 0.03, 0], radius=0.04, color=ACCENT_BLUE)
    eye_r = Dot([0.075, 0.03, 0], radius=0.04, color=ACCENT_BLUE)
    eyes = VGroup(eye_l, eye_r)
    collar = Line([-0.14, -0.20, 0], [0.14, -0.20, 0], color=ACCENT_RED, stroke_width=3)
    return VGroup(ear_l, ear_r, head, eyes, collar)


def make_pip_callout(question: str):
    """Dock Pip mascot + compact curiosity pill strictly above the bottom subtitle band."""
    mascot = build_pip_mascot()
    bubble_txt = safe_text(f"Pip: {question}", font_size=18, color=ACCENT_AMBER, max_w=9.2)
    box = SurroundingRectangle(bubble_txt, corner_radius=0.14, buff=0.14, color=ACCENT_BLUE, fill_color=ELEVATED_FILL, fill_opacity=0.95, stroke_width=1.6)
    pill = VGroup(box, bubble_txt)
    row = VGroup(mascot, pill).arrange(RIGHT, buff=0.22)
    row.move_to(np.array([0.0, SUBTITLE_SAFE_MIN_Y + 0.34, 0.0]))
    clamp_to_safe_stage(row, min_y=SUBTITLE_SAFE_MIN_Y)
    return row


class BaseExplainerScene(ThreeDScene):
    def setup_canvas(self):
        self.camera.background_color = BG_DARK

    def sync_end(self, target_duration: float):
        remaining = max(0.25, target_duration - float(self.renderer.time))
        self.wait(remaining)

    def show_pip_if_present(self, turns):
        for t in turns:
            if t.get("speaker") == "pip":
                callout = make_pip_callout(t.get("caption", "")[:88])
                self.play(FadeIn(callout, shift=UP * 0.12), run_time=0.55)
                eyes = callout[0][3]
                self.play(eyes.animate(run_time=0.18, rate_func=there_and_back).stretch(0.12, dim=1))
                return callout
        return None

    def _safe_eval_fn(self, expr: str):
        ns = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "exp": math.exp, "sqrt": math.sqrt, "abs": abs, "log": math.log, "pi": math.pi, "e": math.e}
        return lambda x_val: float(eval(expr, {"__builtins__": {}}, {**ns, "x": x_val}))

    def animate_tangent_slope(self, expr: str = "x**2", x0: float = 1.0, x1: float = 2.6, label: str = "f(x)=x^2", stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Animate a secant line smoothly approaching the instantaneous tangent slope at x0."""
        fn = self._safe_eval_fn(expr)
        axes = Axes(x_range=[-1, 4, 1], y_range=[-1, 10, 2], x_length=7.2, y_length=3.6, axis_config={"color": MUTED_TEXT, "include_numbers": True})
        axes.move_to(np.array([-0.6, 0.35, 0.0]))
        clamp_to_safe_stage(axes, min_y=stage_floor, max_y=max_top)
        curve = axes.plot(fn, x_range=[-0.5, 3.2], color=ACCENT_BLUE, stroke_width=3.0)
        dx = ValueTracker(max(0.15, x1 - x0))
        dot0 = Dot(axes.c2p(x0, fn(x0)), color=ACCENT_AMBER, radius=0.08)
        dot1 = always_redraw(lambda: Dot(axes.c2p(x0 + dx.get_value(), fn(x0 + dx.get_value())), color=ACCENT_RED, radius=0.08))
        secant = always_redraw(lambda: axes.get_secant_slope_group(x=x0, graph=curve, dx=dx.get_value(), dx_line_color=ACCENT_GREEN, dy_line_color=ACCENT_RED, secant_line_color=ACCENT_AMBER, secant_line_length=4.2))
        lbl = safe_text(label, font_size=22, color=ACCENT_BLUE).to_edge(RIGHT, buff=0.6).shift(UP * 1.1)
        self.play(Create(axes), Create(curve), FadeIn(lbl), run_time=1.0)
        self.play(FadeIn(dot0), FadeIn(dot1), Create(secant), run_time=0.8)
        self.play(dx.animate.set_value(0.05), run_time=2.0)

    def animate_area_under_curve(self, expr: str = "0.25*x**2", a: float = 0.5, b: float = 3.2, dx: float = 0.35, stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Animate Riemann rectangles refining to represent area under a curve."""
        fn = self._safe_eval_fn(expr)
        axes = Axes(x_range=[0, 4, 1], y_range=[0, 4, 1], x_length=7.4, y_length=3.5, axis_config={"color": MUTED_TEXT, "include_numbers": True})
        axes.move_to(np.array([0.0, 0.35, 0.0]))
        clamp_to_safe_stage(axes, min_y=stage_floor, max_y=max_top)
        curve = axes.plot(fn, x_range=[0.1, 3.6], color=ACCENT_BLUE, stroke_width=3.0)
        rects_coarse = axes.get_riemann_rectangles(curve, x_range=[a, b], dx=dx, color=[ACCENT_BLUE, ACCENT_GREEN], fill_opacity=0.45)
        rects_fine = axes.get_riemann_rectangles(curve, x_range=[a, b], dx=max(0.08, dx / 4.0), color=[ACCENT_BLUE, ACCENT_GREEN], fill_opacity=0.55)
        self.play(Create(axes), Create(curve), run_time=0.95)
        self.play(Create(rects_coarse), run_time=0.9)
        self.play(Transform(rects_coarse, rects_fine), run_time=1.3)

    def animate_pythagoras_squares(self, a: float = 3, b: float = 4, c: float = 5, stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Draw a right triangle with color-coded area squares on sides a, b, and hypotenuse c."""
        A, B, C = np.array([-0.7, -0.7, 0]), np.array([1.1, -0.7, 0]), np.array([-0.7, 0.65, 0])
        tri = Polygon(A, B, C, color=CRISP_WHITE, stroke_width=2.5, fill_color=ELEVATED_FILL, fill_opacity=0.6)
        sq_a = Square(side_length=1.35, color=ACCENT_BLUE, fill_color=ACCENT_BLUE, fill_opacity=0.28).next_to(Line(A, C), LEFT, buff=0)
        sq_b = Square(side_length=1.80, color=ACCENT_GREEN, fill_color=ACCENT_GREEN, fill_opacity=0.28).next_to(Line(A, B), DOWN, buff=0)
        sq_c = Square(side_length=2.25, color=ACCENT_AMBER, fill_color=ACCENT_AMBER, fill_opacity=0.28).rotate(math.atan2(-1.35, 1.80)).move_to(Line(B, C).get_center() + np.array([0.85, 1.12, 0]))
        lbl_a = safe_text(f"a={a}", font_size=20, color=ACCENT_BLUE).move_to(sq_a.get_center())
        lbl_b = safe_text(f"b={b}", font_size=20, color=ACCENT_GREEN).move_to(sq_b.get_center())
        lbl_c = safe_text(f"c={c}", font_size=20, color=ACCENT_AMBER).move_to(sq_c.get_center())
        grp = VGroup(tri, sq_a, sq_b, sq_c, lbl_a, lbl_b, lbl_c).move_to(UP * 0.4)
        clamp_to_safe_stage(grp, min_y=stage_floor, max_y=max_top)
        self.play(Create(tri), run_time=0.7)
        self.play(FadeIn(sq_a), Write(lbl_a), FadeIn(sq_b), Write(lbl_b), run_time=0.9)
        self.play(FadeIn(sq_c), Write(lbl_c), run_time=0.9)

    def animate_3d_surface(self, func_expr: str = "np.sin(x)*np.cos(y)"):
        """Render an interactive 3D surface plot with smooth camera orbit."""
        axes = ThreeDAxes(x_range=[-3, 3, 1], y_range=[-3, 3, 1], z_range=[-1.5, 1.5, 0.5], x_length=5.5, y_length=5.5, z_length=3.0)
        ns = {"np": np, "sin": np.sin, "cos": np.cos, "exp": np.exp, "sqrt": np.sqrt}
        surf = Surface(
            lambda u, v: axes.c2p(u, v, float(eval(func_expr, {"__builtins__": {}}, {**ns, "x": u, "y": v}))),
            u_range=[-2.5, 2.5], v_range=[-2.5, 2.5], resolution=(18, 18),
            fill_opacity=0.75, checkerboard_colors=[ACCENT_BLUE, ACCENT_GREEN],
        )
        self.set_camera_orientation(phi=62 * DEGREES, theta=-45 * DEGREES)
        self.play(Create(axes), Create(surf), run_time=1.6)
        self.begin_ambient_camera_rotation(rate=0.35)
        self.wait(1.6)
        self.stop_ambient_camera_rotation()

    def animate_vectors(self, vectors=None, show_sum: bool = True, stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Animate 2D vector addition tip-to-tail on a coordinate grid."""
        vecs = vectors or [(2.0, 1.0, "A"), (1.2, 1.8, "B")]
        plane = NumberPlane(x_range=[-4, 5, 1], y_range=[-2, 4, 1], x_length=7.4, y_length=3.7, background_line_style={"stroke_color": BORDER_INK, "stroke_opacity": 0.45})
        plane.move_to(UP * 0.4)
        clamp_to_safe_stage(plane, min_y=stage_floor, max_y=max_top)
        self.play(Create(plane), run_time=0.65)
        cx, cy = 0.0, 0.0
        palette = [ACCENT_BLUE, ACCENT_RED, ACCENT_GREEN]
        for idx, item in enumerate(vecs[:3]):
            vx, vy = float(item[0]), float(item[1])
            name = str(item[2]) if len(item) > 2 else f"v{idx+1}"
            arr = Arrow(plane.c2p(cx, cy), plane.c2p(cx + vx, cy + vy), buff=0, color=palette[idx % len(palette)])
            lbl = safe_text(name, font_size=18, color=palette[idx % len(palette)]).next_to(arr.get_center(), UP, buff=0.1)
            self.play(GrowArrow(arr), FadeIn(lbl), run_time=0.65)
            cx += vx
            cy += vy
        if show_sum and len(vecs) >= 2:
            res = Arrow(plane.c2p(0, 0), plane.c2p(cx, cy), buff=0, color=ACCENT_AMBER)
            rlbl = safe_text("Resultant", font_size=18, color=ACCENT_AMBER).next_to(res.get_center(), DOWN, buff=0.12)
            self.play(GrowArrow(res), FadeIn(rlbl), run_time=0.75)

    def animate_wave_motion(self, freq: float = 1.5, amp: float = 1.1, label: str = "y = A sin(kx - wt)", stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Animate a traveling sinusoidal wave with live phase progression."""
        axes = Axes(x_range=[0, 6.4, 1], y_range=[-1.8, 1.8, 0.9], x_length=7.8, y_length=3.3, axis_config={"color": MUTED_TEXT})
        axes.move_to(UP * 0.3)
        clamp_to_safe_stage(axes, min_y=stage_floor, max_y=max_top)
        phase = ValueTracker(0.0)
        wave = always_redraw(lambda: axes.plot(lambda x: amp * math.sin(freq * x - phase.get_value()), x_range=[0, 6.2], color=ACCENT_BLUE, stroke_width=3.0))
        lbl = safe_text(label, font_size=20, color=ACCENT_AMBER).next_to(axes, UP, buff=0.15)
        self.play(Create(axes), FadeIn(lbl), Create(wave), run_time=0.9)
        self.play(phase.animate.set_value(2.0 * math.pi), run_time=2.2, rate_func=linear)

    def animate_circle_theorems(self, radius: float = 1.45, angle_deg: float = 55.0, stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Animate a unit-circle phasor with live sine (vertical) and cosine (horizontal) projections."""
        circ = Circle(radius=radius, color=ACCENT_BLUE, stroke_width=2.4)
        theta = ValueTracker(math.radians(15.0))
        center = circ.get_center()
        arm = always_redraw(lambda: Line(center, center + np.array([radius * math.cos(theta.get_value()), radius * math.sin(theta.get_value()), 0]), color=ACCENT_AMBER, stroke_width=3.0))
        cos_leg = always_redraw(lambda: Line(center, center + np.array([radius * math.cos(theta.get_value()), 0, 0]), color=ACCENT_GREEN, stroke_width=3.0))
        sin_leg = always_redraw(lambda: Line(center + np.array([radius * math.cos(theta.get_value()), 0, 0]), center + np.array([radius * math.cos(theta.get_value()), radius * math.sin(theta.get_value()), 0]), color=ACCENT_RED, stroke_width=3.0))
        grp = VGroup(circ).move_to(UP * 0.4)
        clamp_to_safe_stage(grp, min_y=stage_floor, max_y=max_top)
        center = circ.get_center()
        self.play(Create(circ), Create(arm), Create(cos_leg), Create(sin_leg), run_time=0.9)
        self.play(theta.animate.set_value(math.radians(angle_deg)), run_time=1.8)

    def animate_matrix_transform(self, matrix=None, label: str = "Linear Transformation", stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Warp a 2D coordinate grid and basis vectors under a 2x2 matrix."""
        mat = matrix or [[1.0, 0.8], [0.0, 1.0]]
        plane = NumberPlane(x_range=[-3, 3, 1], y_range=[-2, 2, 1], x_length=6.8, y_length=3.4, background_line_style={"stroke_color": ACCENT_BLUE, "stroke_opacity": 0.45})
        plane.move_to(UP * 0.35)
        clamp_to_safe_stage(plane, min_y=stage_floor, max_y=max_top)
        i_hat = Arrow(plane.c2p(0, 0), plane.c2p(1, 0), buff=0, color=ACCENT_GREEN)
        j_hat = Arrow(plane.c2p(0, 0), plane.c2p(0, 1), buff=0, color=ACCENT_RED)
        lbl = safe_text(label, font_size=20, color=ACCENT_AMBER).next_to(plane, UP, buff=0.12)
        self.play(Create(plane), GrowArrow(i_hat), GrowArrow(j_hat), FadeIn(lbl), run_time=0.95)
        self.play(ApplyMatrix(mat, plane), ApplyMatrix(mat, i_hat), ApplyMatrix(mat, j_hat), run_time=1.8)

    def animate_binary_tree(self, values=None, highlight_path=None, stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Render a 3-level binary tree and animate a search path highlight."""
        vals = (values or [8, 4, 12, 2, 6, 10, 14])[:7]
        path = highlight_path or [0, 1, 4]
        coords = [
            np.array([0.0, 1.5, 0.0]),
            np.array([-2.2, 0.35, 0.0]), np.array([2.2, 0.35, 0.0]),
            np.array([-3.3, -0.8, 0.0]), np.array([-1.1, -0.8, 0.0]),
            np.array([1.1, -0.8, 0.0]), np.array([3.3, -0.8, 0.0]),
        ]
        nodes = []
        edges = []
        for i, v in enumerate(vals):
            c = Circle(radius=0.34, color=BORDER_INK, fill_color=CARD_FILL, fill_opacity=1.0, stroke_width=2.0).move_to(coords[i])
            t = safe_text(str(v), font_size=18, color=CRISP_WHITE, weight=BOLD).move_to(coords[i])
            nodes.append(VGroup(c, t))
            if i > 0:
                p = (i - 1) // 2
                edges.append(Line(coords[p], coords[i], color=BORDER_INK, stroke_width=2.0))
        tree = VGroup(*edges, *nodes).move_to(UP * 0.4)
        clamp_to_safe_stage(tree, min_y=stage_floor, max_y=max_top)
        self.play(*[Create(e) for e in edges], *[FadeIn(n) for n in nodes], run_time=0.95)
        for idx in path:
            if 0 <= idx < len(nodes):
                self.play(nodes[idx][0].animate.set_stroke(ACCENT_AMBER, width=3.2).set_fill(ELEVATED_FILL, opacity=1.0), run_time=0.55)

    def animate_pendulum_oscillation(self, angle_deg: float = 28.0, length: float = 2.2, stage_floor: float = SUBTITLE_SAFE_MIN_Y, max_top: float = 2.5):
        """Animate harmonic pendulum swing around a top pivot."""
        pivot = np.array([0.0, min(max_top - 0.25, 2.0), 0.0])
        piv_dot = Dot(pivot, color=CRISP_WHITE, radius=0.07)
        ang = ValueTracker(math.radians(angle_deg))
        rod = always_redraw(lambda: Line(pivot, pivot + np.array([length * math.sin(ang.get_value()), -length * math.cos(ang.get_value()), 0]), color=MUTED_TEXT, stroke_width=2.5))
        bob = always_redraw(lambda: Circle(radius=0.24, color=ACCENT_BLUE, fill_color=ACCENT_BLUE, fill_opacity=0.85).move_to(pivot + np.array([length * math.sin(ang.get_value()), -length * math.cos(ang.get_value()), 0])))
        self.play(FadeIn(piv_dot), Create(rod), FadeIn(bob), run_time=0.65)
        self.play(ang.animate.set_value(-math.radians(angle_deg)), run_time=1.1, rate_func=smooth)
        self.play(ang.animate.set_value(math.radians(angle_deg)), run_time=1.1, rate_func=smooth)

    def animate_3d_parametric_helix(self, turns: float = 3.0, radius: float = 1.2):
        """Render a 3D helical curve with smooth ambient camera rotation."""
        axes = ThreeDAxes(x_range=[-2, 2, 1], y_range=[-2, 2, 1], z_range=[-2, 2, 1], x_length=4.5, y_length=4.5, z_length=3.8)
        helix = ParametricFunction(
            lambda t: axes.c2p(radius * math.cos(t), radius * math.sin(t), -1.5 + 3.0 * t / (turns * 2 * math.pi)),
            t_range=[0, turns * 2 * math.pi], color=ACCENT_AMBER, stroke_width=3.2,
        )
        self.set_camera_orientation(phi=65 * DEGREES, theta=-45 * DEGREES)
        self.play(Create(axes), Create(helix), run_time=1.6)
        self.begin_ambient_camera_rotation(rate=0.4)
        self.wait(1.6)
        self.stop_ambient_camera_rotation()
'''


def _build_scene_code(s_idx: int, spec: Dict[str, Any], duration: float) -> str:
    cls_name = f"Scene_{s_idx:02d}_{spec['id']}"
    title_lit = json.dumps(spec["title"])
    params_lit = json.dumps(spec.get("params") or {})
    turns_lit = json.dumps(spec.get("turns") or [])
    tmpl = spec["template"]
    custom_code = (spec.get("custom_snippet") or "").strip()
    if custom_code:
        indented = "\n".join(f"        {ln}" for ln in custom_code.splitlines())
        return f'''

class {cls_name}(BaseExplainerScene):
    def construct(self):
        self.setup_canvas()
        title = {title_lit}
        params = {params_lit}
        turns = {turns_lit}
        target_dur = {duration:.3f}
        has_pip = any(t.get("speaker") == "pip" for t in turns)
        stage_floor = SUBTITLE_SAFE_MIN_Y + (0.85 if has_pip else 0.05)
        hdr = make_header(title)
        self.play(FadeIn(hdr), run_time=0.5)
        max_top = hdr.get_bottom()[1] - 0.25
{indented}
        self.show_pip_if_present(turns)
        self.sync_end(target_dur)
'''

    return f'''

class {cls_name}(BaseExplainerScene):
    def construct(self):
        self.setup_canvas()
        title = {title_lit}
        params = {params_lit}
        turns = {turns_lit}
        target_dur = {duration:.3f}
        template = {json.dumps(tmpl)}
        has_pip = any(t.get("speaker") == "pip" for t in turns)
        stage_floor = SUBTITLE_SAFE_MIN_Y + (0.85 if has_pip else 0.05)

        if template == "title_hook":
            sub = str(params.get("subtitle") or "Visual Intuition")
            tex = str(params.get("highlight_tex") or "")
            card = RoundedRectangle(width=11.4, height=3.85, corner_radius=0.22, fill_color=CARD_FILL, fill_opacity=1, stroke_color=ACCENT_BLUE, stroke_width=2.0)
            h_txt = safe_text(title, font_size=36, color=CRISP_WHITE, max_w=10.4, weight=BOLD).move_to(card.get_top() + DOWN * 0.85)
            s_txt = safe_text(sub, font_size=22, color=MUTED_TEXT, max_w=10.4).next_to(h_txt, DOWN, buff=0.30)
            hero_items = [card, h_txt, s_txt]
            if tex:
                m_tex = safe_mathtex(tex, font_size=40, color=ACCENT_AMBER).next_to(s_txt, DOWN, buff=0.38)
                hero_items.append(m_tex)
            hero = VGroup(*hero_items).move_to(UP * 0.55)
            clamp_to_safe_stage(hero, min_y=stage_floor)
            self.play(FadeIn(card), Write(h_txt), run_time=0.9)
            self.play(FadeIn(s_txt, shift=UP * 0.1), run_time=0.6)
            if tex:
                self.play(Write(hero_items[-1]), run_time=0.8)
            self.show_pip_if_present(turns)

        elif template == "equation_steps":
            hdr = make_header(title)
            self.play(FadeIn(hdr), run_time=0.55)
            steps = [str(x) for x in (params.get("steps") or ["a^2 + b^2 = c^2"])][:4]
            notes = [str(x) for x in (params.get("notes") or [])]
            mobs = [safe_mathtex(st, font_size=34, color=CRISP_WHITE) for st in steps]
            col = VGroup(*mobs).arrange(DOWN, buff=0.36).move_to(UP * 0.65)
            clamp_to_safe_stage(col, min_y=stage_floor + 0.65, max_y=hdr.get_bottom()[1] - 0.25)
            per_step = max(0.8, (target_dur - 2.0) / max(1, len(mobs)))
            prev_box = None
            note_mob = None
            note_y = stage_floor + 0.28
            for idx, mob in enumerate(mobs):
                box = SurroundingRectangle(mob, corner_radius=0.1, buff=0.12, color=ACCENT_BLUE, stroke_width=1.8)
                anims = [Write(mob), Create(box)]
                if prev_box is not None:
                    anims.append(FadeOut(prev_box))
                if idx < len(notes):
                    new_note = safe_text(notes[idx], font_size=20, color=ACCENT_AMBER, max_w=11.4).move_to(np.array([0.0, note_y, 0.0]))
                    clamp_to_safe_stage(new_note, min_y=stage_floor)
                    anims.append(ReplacementTransform(note_mob, new_note) if note_mob is not None else FadeIn(new_note))
                    note_mob = new_note
                self.play(*anims, run_time=min(1.2, per_step * 0.55))
                self.wait(max(0.2, per_step * 0.45))
                prev_box = box
            self.show_pip_if_present(turns)

        elif template == "graph_explorer":
            hdr = make_header(title)
            self.play(FadeIn(hdr), run_time=0.55)
            xr = params.get("x_range") or [-4, 4, 1]
            yr = params.get("y_range") or [-2, 8, 2]
            axes = Axes(x_range=xr, y_range=yr, x_length=7.4, y_length=3.7, axis_config={{"color": MUTED_TEXT, "include_numbers": True}})
            axes.move_to(np.array([-0.85, 0.45, 0.0]))
            clamp_to_safe_stage(axes, min_y=stage_floor, max_y=hdr.get_bottom()[1] - 0.25)
            self.play(Create(axes), run_time=0.85)
            exprs = [str(e) for e in (params.get("expressions") or ["x**2"])][:3]
            labels = [str(l) for l in (params.get("labels") or exprs)]
            palette = [ACCENT_BLUE, ACCENT_RED, ACCENT_AMBER]
            safe_ns = {{"sin": math.sin, "cos": math.cos, "tan": math.tan, "exp": math.exp, "sqrt": math.sqrt, "abs": abs, "log": math.log, "pi": math.pi, "e": math.e}}
            legend = VGroup()
            for idx, expr in enumerate(exprs):
                col = palette[idx % len(palette)]
                fn = lambda x_val, ex=expr: float(eval(ex, {{"__builtins__": {{}}}}, {{**safe_ns, "x": x_val}}))
                curve = axes.plot(fn, x_range=[xr[0] + 0.05, xr[1] - 0.05], color=col, use_smoothing=True)
                lbl = safe_text(labels[idx] if idx < len(labels) else expr, font_size=20, color=col, max_w=3.2)
                legend.add(lbl)
                self.play(Create(curve), run_time=1.0)
            legend.arrange(DOWN, aligned_edge=LEFT, buff=0.22).to_edge(RIGHT, buff=0.45).shift(UP * 0.3)
            clamp_to_safe_stage(legend, min_y=stage_floor, max_y=hdr.get_bottom()[1] - 0.25)
            self.play(FadeIn(legend), run_time=0.45)
            self.show_pip_if_present(turns)

        elif template == "geometry_board":
            hdr = make_header(title, str(params.get("caption") or ""))
            self.play(FadeIn(hdr), run_time=0.55)
            shape = str(params.get("shape") or "right_triangle")
            labels = [str(x) for x in (params.get("labels") or ["a", "b", "c"])]
            max_top = hdr.get_bottom()[1] - 0.25
            if shape == "circle_radius":
                circ = Circle(radius=1.65, color=ACCENT_BLUE, stroke_width=2.5)
                rad = Line(circ.get_center(), circ.get_right(), color=ACCENT_AMBER, stroke_width=2.5)
                r_lbl = safe_text(labels[0] if labels else "r", font_size=24, color=ACCENT_AMBER).next_to(rad, UP, buff=0.12)
                grp = VGroup(circ, rad, r_lbl).move_to(UP * 0.45)
                clamp_to_safe_stage(grp, min_y=stage_floor, max_y=max_top)
                self.play(Create(circ), run_time=0.85)
                self.play(Create(rad), Write(r_lbl), run_time=0.65)
            elif shape == "vector_add":
                plane = NumberPlane(x_range=[-4, 4, 1], y_range=[-3, 3, 1], x_length=6.8, y_length=3.7, background_line_style={{"stroke_color": BORDER_INK, "stroke_opacity": 0.4}})
                v1 = Arrow(plane.c2p(0, 0), plane.c2p(2, 1), buff=0, color=ACCENT_BLUE)
                v2 = Arrow(plane.c2p(2, 1), plane.c2p(3, 2.5), buff=0, color=ACCENT_RED)
                vr = Arrow(plane.c2p(0, 0), plane.c2p(3, 2.5), buff=0, color=ACCENT_AMBER)
                grp = VGroup(plane, v1, v2, vr).move_to(UP * 0.45)
                clamp_to_safe_stage(grp, min_y=stage_floor, max_y=max_top)
                self.play(Create(plane), run_time=0.65)
                self.play(GrowArrow(v1), GrowArrow(v2), run_time=0.9)
                self.play(GrowArrow(vr), run_time=0.75)
            else:
                A, B, C = np.array([-1.9, -1.3, 0]), np.array([1.9, -1.3, 0]), np.array([-1.9, 1.35, 0])
                tri = Polygon(A, B, C, color=ACCENT_BLUE, stroke_width=2.5)
                ra = RightAngle(Line(A, B), Line(A, C), length=0.32, color=ACCENT_AMBER)
                la = safe_text(labels[0] if len(labels) > 0 else "a", font_size=24, color=CRISP_WHITE).next_to(Line(A, C), LEFT, buff=0.18)
                lb = safe_text(labels[1] if len(labels) > 1 else "b", font_size=24, color=CRISP_WHITE).next_to(Line(A, B), DOWN, buff=0.16)
                lc = safe_text(labels[2] if len(labels) > 2 else "c", font_size=24, color=ACCENT_AMBER).move_to(Line(B, C).get_center() + UR * 0.25)
                grp = VGroup(tri, ra, la, lb, lc).move_to(UP * 0.45)
                clamp_to_safe_stage(grp, min_y=stage_floor, max_y=max_top)
                self.play(Create(tri), Create(ra), run_time=0.9)
                self.play(Write(la), Write(lb), Write(lc), run_time=0.75)
            self.show_pip_if_present(turns)

        elif template == "step_diagram":
            hdr = make_header(title)
            self.play(FadeIn(hdr), run_time=0.55)
            nodes = [str(n) for n in (params.get("nodes") or ["Input", "Process", "Output"])][:4]
            descs = [str(d) for d in (params.get("descriptions") or [])]
            cards = []
            for label in nodes:
                t = safe_text(label, font_size=20, color=CRISP_WHITE, max_w=2.2, weight=BOLD)
                r = RoundedRectangle(width=2.5, height=1.18, corner_radius=0.15, fill_color=CARD_FILL, fill_opacity=1, stroke_color=BORDER_INK, stroke_width=1.8)
                t.move_to(r.get_center())
                cards.append(VGroup(r, t))
            row = VGroup(*cards).arrange(RIGHT, buff=0.5).move_to(UP * 0.75)
            clamp_to_safe_stage(row, min_y=stage_floor + 0.65, max_y=hdr.get_bottom()[1] - 0.25)
            arrows = [Arrow(cards[i].get_right(), cards[i + 1].get_left(), buff=0.08, color=ACCENT_BLUE) for i in range(len(cards) - 1)]
            desc_mob = None
            desc_y = stage_floor + 0.28
            for i, card in enumerate(cards):
                anims = [FadeIn(card, shift=UP * 0.12), card[0].animate.set_stroke(ACCENT_BLUE, width=2.5)]
                if i > 0:
                    anims.append(GrowArrow(arrows[i - 1]))
                if i < len(descs):
                    nd = safe_text(descs[i], font_size=20, color=ACCENT_AMBER, max_w=11.4).move_to(np.array([0.0, desc_y, 0.0]))
                    clamp_to_safe_stage(nd, min_y=stage_floor)
                    anims.append(ReplacementTransform(desc_mob, nd) if desc_mob else FadeIn(nd))
                    desc_mob = nd
                self.play(*anims, run_time=0.85)
            self.show_pip_if_present(turns)

        else:  # recap_card
            hdr = make_header(title)
            self.play(FadeIn(hdr), run_time=0.55)
            bullets = [str(b) for b in (params.get("bullets") or ["Key intuition mastered"])][:4]
            practice = str(params.get("practice_prompt") or "")
            items = VGroup(*[safe_text(f"• {{b}}", font_size=22, color=CRISP_WHITE, max_w=10.8) for b in bullets])
            items.arrange(DOWN, aligned_edge=LEFT, buff=0.28).move_to(UP * 0.85)
            max_top = hdr.get_bottom()[1] - 0.25
            clamp_to_safe_stage(items, min_y=stage_floor + (0.85 if practice else 0.1), max_y=max_top)
            for item in items:
                self.play(FadeIn(item, shift=RIGHT * 0.12), run_time=0.65)
            if practice:
                p_txt = safe_text(f"Try this: {{practice}}", font_size=20, color=ACCENT_BLUE, max_w=10.6)
                p_txt.move_to(np.array([0.0, stage_floor + 0.34, 0.0]))
                p_box = SurroundingRectangle(p_txt, corner_radius=0.14, buff=0.14, color=ACCENT_BLUE, fill_color=ELEVATED_FILL, fill_opacity=0.95, stroke_width=1.8)
                p_grp = VGroup(p_box, p_txt)
                clamp_to_safe_stage(p_grp, min_y=stage_floor, max_y=items.get_bottom()[1] - 0.2)
                self.play(FadeIn(p_grp), run_time=0.75)

        self.sync_end(target_dur)
'''


def write_manim_script(plan: LessonPlan, timings: Dict[str, Any], out_script: Path) -> List[str]:
    """Compile LessonPlan + audio timings into a self-contained Manim script."""
    chunks: List[str] = [MANIM_HEADER]
    scene_classes: List[str] = []
    scenes_meta = timings.get("scenes", {})

    for s_idx, spec in enumerate(plan.scenes):
        meta = scenes_meta.get(spec.id, {})
        duration = float(meta.get("duration") or max(4.0, len(spec.turns) * 4.5))
        cls_name = f"Scene_{s_idx:02d}_{spec.id}"
        scene_classes.append(cls_name)
        chunks.append(_build_scene_code(s_idx, spec.model_dump(), duration))

    out_script.write_text("\n".join(chunks), encoding="utf-8")
    return scene_classes
