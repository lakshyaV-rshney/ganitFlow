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
import numpy as np
from manim import *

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


class BaseExplainerScene(Scene):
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
                # Safe single-call blink per SKILL.md anti-glitch rig rule
                eyes = callout[0][3]
                self.play(eyes.animate(run_time=0.18, rate_func=there_and_back).stretch(0.12, dim=1))
                return callout
        return None
'''


def _build_scene_code(s_idx: int, spec: Dict[str, Any], duration: float) -> str:
    cls_name = f"Scene_{s_idx:02d}_{spec['id']}"
    title_lit = json.dumps(spec["title"])
    params_lit = json.dumps(spec.get("params") or {})
    turns_lit = json.dumps(spec.get("turns") or [])
    tmpl = spec["template"]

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
