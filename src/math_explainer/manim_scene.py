from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from manim import (
    DOWN,
    LEFT,
    ORIGIN,
    UP,
    WHITE,
    Write,
    FadeOut,
    MathTex,
    MovingCameraScene,
    SurroundingRectangle,
    Text,
    TexTemplate,
    TransformMatchingTex,
    VGroup,
)

from math_explainer.models import load_solution

INK = "#111111"
ACTIVE = "#1D4ED8"
VERIFIED = "#059669"
CANCELLED = "#DC2626"
BUFFER_SEC = 0.4
MAX_VISIBLE_LINES = 4
EQUATION_WIDTH = 11.2
EQUATION_HEIGHT = 4.4
COLOR_TEX_TEMPLATE = TexTemplate()
COLOR_TEX_TEMPLATE.add_to_preamble(r"\usepackage{xcolor}")


def _color_latex_terms(
    latex: str,
    red_terms: list[str],
    highlight_terms: list[str],
    highlight_color: str,
) -> str:
    colors: dict[str, str] = {}
    for term in red_terms:
        if term and term in latex:
            colors.setdefault(term, CANCELLED)
    for term in highlight_terms:
        if term and term in latex:
            colors.setdefault(term, highlight_color)
    if not colors:
        return latex

    ordered_terms = sorted(colors, key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(term) for term in ordered_terms))
    return pattern.sub(
        lambda match: (
            r"\textcolor[HTML]{"
            + colors[match.group(0)].lstrip("#")
            + "}{"
            + match.group(0)
            + "}"
        ),
        latex,
    )


class WhiteboardScene(MovingCameraScene):
    def _mathtex(self, latex: str, beat_id: str, **kwargs: object) -> MathTex:
        try:
            return MathTex(latex, **kwargs)
        except Exception as exc:
            logs = Path(os.environ.get("MATH_EXPLAINER_LOGS", "logs"))
            logs.mkdir(parents=True, exist_ok=True)
            report = (
                f"beat_id: {beat_id}\n"
                f"latex: {latex!r}\n"
                f"exception: {type(exc).__name__}: {exc}\n\n"
            )
            with (logs / "mathtex-errors.log").open("a", encoding="utf-8") as stream:
                stream.write(report)
            logging.getLogger("math_explainer.renderer").exception(
                "MathTex failed for beat %s with expression %r", beat_id, latex
            )
            raise

    def construct(self) -> None:
        solution_path = Path(os.environ["MATH_EXPLAINER_SOLUTION"])
        solution = load_solution(solution_path)
        if not solution["verification"]["passed"]:
            raise ValueError("Cannot render a solution that did not pass verification.")

        self.camera.background_color = WHITE
        title = Text("Math, step by step", font="DejaVu Sans", font_size=26, color=INK)
        if title.width > 11.6:
            title.scale_to_fit_width(11.6)
        title.to_edge(UP, buff=0.28)
        self.add(title)

        equation_group = VGroup()
        line_objects: list[MathTex] = []
        for index, beat in enumerate(solution["beats"]):
            animation_elapsed = 0.0
            if len(line_objects) >= MAX_VISIBLE_LINES:
                self.play(FadeOut(equation_group), run_time=0.3)
                animation_elapsed += 0.3
                equation_group = VGroup()
                line_objects = []

            beat_title = Text(
                beat["title"],
                font="DejaVu Sans",
                font_size=26,
                color=INK,
            )
            if beat_title.width > 11.6:
                beat_title.scale_to_fit_width(11.6)
            title.become(beat_title.move_to(title))
            highlighted = [
                term
                for term in beat["highlight_terms"]
                if term and term in beat["display_latex"]
            ]
            red_terms = [
                term
                for term in beat["red_terms"]
                if term and term in beat["display_latex"]
            ]
            isolated = list(dict.fromkeys(red_terms + highlighted))
            color = VERIFIED if index == len(solution["beats"]) - 1 else ACTIVE
            colored_latex = _color_latex_terms(
                beat["display_latex"],
                red_terms,
                highlighted,
                color,
            )
            equation = self._mathtex(
                colored_latex,
                beat["id"],
                tex_template=COLOR_TEX_TEMPLATE,
                color=INK,
                font_size=38,
            )
            if not isolated:
                equation.set_color(color)

            action = beat["visual_action"]
            if action not in {
                "write",
                "write_then_highlight",
                "transform_matching_tex",
                "cancel",
                "box_answer",
            }:
                raise ValueError(
                    f"Unsupported visual_action {action!r} in beat {beat['id']}."
                )
            if action == "cancel":
                equation.set_color(CANCELLED)

            old_line = line_objects[-1] if line_objects else None
            transforming = action == "transform_matching_tex" and old_line is not None
            if transforming:
                equation.move_to(old_line)
                equation_group.remove(old_line)
                equation_group.add(equation)
                line_objects[-1] = equation
            else:
                equation_group.add(equation)
                line_objects.append(equation)

            equation_group.arrange(DOWN, buff=0.55, aligned_edge=LEFT)
            if equation_group.width > EQUATION_WIDTH:
                equation_group.scale_to_fit_width(EQUATION_WIDTH)
            if equation_group.height > EQUATION_HEIGHT:
                equation_group.scale_to_fit_height(EQUATION_HEIGHT)
            equation_group.move_to(ORIGIN + DOWN * 0.05)

            if transforming:
                self.play(TransformMatchingTex(old_line, equation), run_time=0.8)
            else:
                self.play(Write(equation), run_time=0.8)
            animation_elapsed += 0.8

            if action == "box_answer" or (
                index == len(solution["beats"]) - 1
                and solution["verification"]["passed"]
            ):
                box = SurroundingRectangle(
                    equation,
                    color=VERIFIED,
                    buff=0.18,
                    stroke_width=3,
                )
                self.play(Write(box), run_time=0.35)
                animation_elapsed += 0.35
                self.add(box)
            self.wait(
                max(
                    0.0,
                    beat["audio_duration_sec"] + BUFFER_SEC - animation_elapsed,
                )
            )
