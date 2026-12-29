from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "schemas" / "solution.schema.json"
ALLOWED_TEX_COMMANDS = {
    "abs",
    "alpha",
    "angle",
    "approx",
    "bar",
    "begin",
    "beta",
    "binom",
    "boldsymbol",
    "boxed",
    "cdot",
    "cdots",
    "cos",
    "dfrac",
    "delta",
    "div",
    "dots",
    "end",
    "epsilon",
    "equiv",
    "exists",
    "exp",
    "forall",
    "frac",
    "gamma",
    "geq",
    "hat",
    "in",
    "infty",
    "int",
    "lambda",
    "ldots",
    "leq",
    "Longrightarrow",
    "left",
    "lim",
    "ln",
    "log",
    "mathbb",
    "mathbf",
    "mathit",
    "mp",
    "mu",
    "neq",
    "not",
    "omega",
    "operatorname",
    "overline",
    "parallel",
    "phi",
    "pi",
    "pm",
    "perp",
    "prod",
    "quad",
    "qquad",
    "rho",
    "right",
    "sigma",
    "sim",
    "sin",
    "sqrt",
    "subset",
    "sum",
    "tan",
    "text",
    "theta",
    "times",
    "tfrac",
    "underline",
    "vec",
    "mathrm",
}


def _validate_safe_latex(value: str, field: str) -> None:
    commands = re.findall(r"\\([A-Za-z]+)", value)
    unsupported = sorted(set(commands) - ALLOWED_TEX_COMMANDS)
    if unsupported:
        raise SolutionError(
            f"{field} contains unsupported LaTeX commands: "
            + ", ".join(f"\\{command}" for command in unsupported)
        )
    if re.search(r"\\(?![A-Za-z]+|[{}%#_$&])", value):
        raise SolutionError(f"{field} contains an unsupported TeX escape.")
    if len(value) > 4000:
        raise SolutionError(f"{field} exceeds the 4,000-character rendering limit.")
    depth = 0
    for character in value:
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth < 0:
                raise SolutionError(f"{field} has unbalanced LaTeX braces.")
    if depth:
        raise SolutionError(f"{field} has unbalanced LaTeX braces.")


class SolutionError(ValueError):
    """Raised when a solution document is invalid or unsafe to render."""


def load_solution(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=lambda value: (_ for _ in ()).throw(
                ValueError(f"Invalid JSON numeric constant: {value}")
            ),
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise SolutionError(f"Cannot read solution JSON at {path}: {exc}") from exc
    return validate_solution(raw)


def validate_solution(solution: Any) -> dict[str, Any]:
    if not isinstance(solution, dict):
        raise SolutionError("The solution document must be a JSON object.")
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(schema).iter_errors(solution),
        key=lambda error: list(error.absolute_path),
    )
    if errors:
        details = "; ".join(
            f"{'.'.join(map(str, error.absolute_path)) or '<root>'}: {error.message}"
            for error in errors
        )
        raise SolutionError(f"Invalid solution JSON: {details}")

    if not solution["verification"]["passed"]:
        raise SolutionError("Solution verification failed; refusing to render.")
    if sum(len(beat["narration_text"]) for beat in solution["beats"]) > 12000:
        raise SolutionError("Combined narration exceeds the 12,000-character run limit.")
    _validate_safe_latex(solution["problem_latex"], "problem_latex")
    _validate_safe_latex(solution["final_answer_latex"], "final_answer_latex")
    for index, beat in enumerate(solution["beats"], start=1):
        duration = beat["audio_duration_sec"]
        if duration is not None and (
            not math.isfinite(duration) or duration <= 0 or duration > 600
        ):
            raise SolutionError(
                f"Beat {index} ({beat['id']}) audio_duration_sec must be "
                "finite and between 0 and 600 seconds."
            )
        if not beat["narration_text"].strip():
            raise SolutionError(f"Beat {index} ({beat['id']}) narration is empty.")
        if not beat["display_latex"].strip():
            raise SolutionError(f"Beat {index} ({beat['id']}) display_latex is empty.")
        _validate_safe_latex(beat["display_latex"], f"beats[{index - 1}].display_latex")
    total_audio = sum(
        beat["audio_duration_sec"] or 0 for beat in solution["beats"]
    )
    if total_audio > 1800:
        raise SolutionError("Combined narration duration exceeds the 30-minute run limit.")
    return solution


def write_solution(solution: dict[str, Any], path: Path) -> None:
    validated = validate_solution(solution)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(validated, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def slugify(value: str, max_length: int = 64) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return (slug[:max_length].rstrip("-") or "math-explainer")
