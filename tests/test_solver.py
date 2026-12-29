import json
from pathlib import Path
from unittest.mock import patch

import pytest

from math_explainer.ai_provider import GeminiProvider, ProviderError
from math_explainer.solver import (
    SolverError,
    generate_solution,
    verify_substitution,
)

ROOT = Path(__file__).resolve().parents[1]


class ExampleProvider:
    def request(self, task: str, payload: dict) -> dict:
        assert task == "solve"
        assert len(payload["requirements"]) >= 5
        return json.loads((ROOT / "examples" / "solution.json").read_text())


def test_solver_returns_detailed_multi_beat_lesson() -> None:
    solution = generate_solution("3(x - 2) + 4 = 19", ExampleProvider())
    assert len(solution["beats"]) >= 10
    assert solution["beats"][0]["phase"] == "introduction"
    assert solution["beats"][-1]["phase"] == "verification"
    assert solution["verification"]["passed"] is True
    assert solution["verification"]["result"] == "19 = 19"


def test_solver_falls_back_to_alternate_model_after_gemini_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []
    sample = json.loads((ROOT / "examples" / "solution.json").read_text())

    def request(provider: GeminiProvider, task: str, _payload: dict) -> dict:
        assert task == "solve"
        calls.append(provider.model)
        if provider.model == "gemini-3.8-flash":
            raise ProviderError("Gemini solve request failed with HTTP 503: overloaded")
        return sample

    monkeypatch.setattr(GeminiProvider, "request", request)
    with patch("math_explainer.solver.LOGGER.warning") as warning:
        solution = generate_solution(
            "3(x - 2) + 4 = 19",
            GeminiProvider("test-key", "gemini-3.8-flash"),
        )
    assert calls == ["gemini-3.8-flash", "gemini-3.6-flash"]
    assert solution["verification"]["passed"] is True
    warning.assert_called_once()


def test_verifies_a_correct_linear_solution() -> None:
    passed, result = verify_substitution("2x + 3 = 11", "x = 4")
    assert passed is True
    assert result == "11 = 11"


def test_rejects_an_incorrect_linear_solution() -> None:
    passed, _ = verify_substitution("2x + 3 = 11", "x = 3")
    assert passed is False


def test_verifies_nested_latex_fractions() -> None:
    passed, _ = verify_substitution(r"\frac{x}{2} = 3", "x = 6")
    assert passed is True


def test_rejects_unsafe_or_unsupported_latex() -> None:
    with pytest.raises(SolverError, match="safely parse"):
        verify_substitution(r"\input{x}", "x = 1")
