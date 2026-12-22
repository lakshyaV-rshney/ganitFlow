"""Strict Pydantic schemas for prompt-grounded STEM lesson plans."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

SceneTemplateType = Literal[
    "custom",
    "title_hook",
    "equation_steps",
    "graph_explorer",
    "geometry_board",
    "step_diagram",
    "recap_card",
]


class NarrationTurn(BaseModel):
    """Single spoken + captioned turn aligned cleanly to neural TTS synthesis."""

    speaker: Literal["teacher", "pip"] = "teacher"
    spoken: str = Field(..., min_length=4, max_length=600)
    caption: str = Field(..., min_length=4, max_length=320)


class SceneSpec(BaseModel):
    """One self-contained visual module compiled onto a Manim template."""

    id: str = Field(..., min_length=1, max_length=40)
    title: str = Field(..., min_length=2, max_length=120)
    template: SceneTemplateType
    turns: List[NarrationTurn] = Field(..., min_length=1, max_length=5)
    params: Dict[str, Any] = Field(default_factory=dict)
    custom_snippet: Optional[str] = Field(default=None, max_length=2500)

    @field_validator("id")
    @classmethod
    def sanitize_id(cls, value: str) -> str:
        clean = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in value.strip())
        return clean or "scene"


class LessonPlan(BaseModel):
    """Complete multi-scene grounded lesson plan returned by the open-source LLM."""

    topic_title: str = Field(..., min_length=3, max_length=120)
    grade_hint: str = Field(default="General STEM", max_length=60)
    summary: str = Field(..., min_length=10, max_length=400)
    scenes: List[SceneSpec] = Field(..., min_length=2, max_length=6)
