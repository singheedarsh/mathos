import pytest

from math_explainer.solver import SolverError, verify_substitution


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
