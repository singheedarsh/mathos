import json
from pathlib import Path

import pytest

from math_explainer.models import SolutionError, load_solution, validate_solution

ROOT = Path(__file__).resolve().parents[1]


def test_example_matches_the_contract() -> None:
    solution = load_solution(ROOT / "examples" / "solution.json")
    assert solution["verification"]["passed"] is True
    assert len(solution["beats"]) >= 5
    assert solution["beats"][0]["phase"] == "introduction"
    assert solution["beats"][-1]["phase"] == "verification"


def test_rejects_failed_verification() -> None:
    solution = json.loads((ROOT / "examples" / "solution.json").read_text())
    solution["verification"]["passed"] = False
    with pytest.raises(SolutionError, match="verification failed"):
        validate_solution(solution)


def test_rejects_unsafe_tex_commands() -> None:
    solution = json.loads((ROOT / "examples" / "solution.json").read_text())
    solution["beats"][0]["display_latex"] = r"\input{/etc/passwd}"
    with pytest.raises(SolutionError, match="unsupported LaTeX commands"):
        validate_solution(solution)


def test_rejects_non_finite_audio_timing(tmp_path: Path) -> None:
    path = tmp_path / "solution.json"
    path.write_text(
        (ROOT / "examples" / "solution.json")
        .read_text()
        .replace('"audio_duration_sec": null', '"audio_duration_sec": NaN', 1)
    )
    with pytest.raises(SolutionError, match="Invalid JSON numeric constant"):
        load_solution(path)
