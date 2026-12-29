from __future__ import annotations

import json
import logging
import re
from typing import Any

from math_explainer.ai_provider import AIProvider, GeminiProvider, ProviderError
from math_explainer.models import SCHEMA_PATH, SolutionError, validate_solution


class SolverError(ValueError):
    """The solver response is incomplete or fails independent verification."""


LOGGER = logging.getLogger(__name__)
FALLBACK_MODELS = {
    "gemini-3.8-flash": "gemini-3.6-flash",
    "gemini-3.6-flash": "gemini-3.8-flash",
}


def _grouped_latex_to_sympy(expression: str) -> str:
    result = expression.strip()
    result = re.sub(r"\\(?:left|right)\b", "", result)
    result = re.sub(r"\\(?:,|;|!|quad\b|qquad\b|enspace\b)\s*", "", result)
    result = result.replace(r"\cdot", "*").replace(r"\times", "*")
    result = result.replace(r"\div", "/")

    # Reduce innermost braced fractions and roots without evaluating LaTeX.
    while True:
        updated = re.sub(
            r"\\(?:dfrac|tfrac|frac)\s*\{([^{}]+)\}\s*\{([^{}]+)\}",
            r"((\1)/(\2))",
            result,
        )
        if updated == result:
            break
        result = updated
    while True:
        updated = re.sub(r"\\sqrt\s*\{([^{}]+)\}", r"sqrt(\1)", result)
        if updated == result:
            break
        result = updated
    result = re.sub(r"\\(?:mathrm|text)\s*\{([^{}]*)\}", r"\1", result)
    result = result.replace("{", "(").replace("}", ")").replace("^", "**")
    result = result.replace("$", "").replace(r"\(", "").replace(r"\)", "")
    result = re.sub(r"\s+", "", result)
    if "\\" in result or not re.fullmatch(r"[A-Za-z0-9+\-*/().=*\s]+", result):
        raise SolverError("Cannot safely parse this LaTeX for symbolic verification.")
    words = re.findall(r"[A-Za-z]+", result)
    allowed = {"sqrt"}
    if any(word not in allowed and len(word) != 1 for word in words):
        raise SolverError("Symbolic verification supports single-letter variables only.")
    return result


def verify_substitution(problem_latex: str, answer_latex: str) -> tuple[bool, str]:
    try:
        import sympy as sp
        from sympy.parsing.sympy_parser import (
            convert_xor,
            implicit_multiplication_application,
            parse_expr,
            standard_transformations,
        )

        problem = _grouped_latex_to_sympy(problem_latex)
        answer = _grouped_latex_to_sympy(answer_latex)
        if problem.count("=") != 1 or answer.count("=") != 1:
            raise SolverError("Problem and final answer must each contain one equals sign.")
        symbol_names = set(re.findall(r"[A-Za-z]", problem + answer))
        symbol_names.discard("s")
        symbols = {name: sp.Symbol(name) for name in symbol_names if name != "q"}
        transformations = standard_transformations + (
            implicit_multiplication_application,
            convert_xor,
        )

        def parse_side(value: str) -> Any:
            return parse_expr(
                value,
                local_dict={**symbols, "sqrt": sp.sqrt},
                transformations=transformations,
                evaluate=True,
            )

        problem_left, problem_right = map(parse_side, problem.split("=", 1))
        answer_symbol, answer_value = map(parse_side, answer.split("=", 1))
        if not isinstance(answer_symbol, sp.Symbol):
            raise SolverError("The answer's left side must be a single variable.")
        passed = sp.simplify(
            (problem_left - problem_right).subs(answer_symbol, answer_value)
        ) == 0
        checked = sp.simplify(problem_left.subs(answer_symbol, answer_value))
        expected = sp.simplify(problem_right.subs(answer_symbol, answer_value))
        result = f"{sp.sstr(checked)} = {sp.sstr(expected)}"
        return bool(passed), result
    except SolverError:
        raise
    except (SyntaxError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise SolverError(f"Could not verify the proposed substitution: {exc}") from exc


def _normalize_problem(value: str) -> str:
    normalized = value.strip().replace(r"\(", "").replace(r"\)", "")
    normalized = normalized.replace(r"\[", "").replace(r"\]", "")
    normalized = normalized.strip("$")
    return re.sub(r"\s+", "", normalized)


def generate_solution(problem_latex: str, provider: AIProvider) -> dict[str, Any]:
    payload = {
        "problem_latex": problem_latex,
        "solution_schema": json.loads(SCHEMA_PATH.read_text(encoding="utf-8")),
        "requirements": [
            "Make a detailed 60-180 second teacher-style narrated lesson, normally 150-300 words.",
            "Use at least five beats and obey the supplied JSON Schema exactly.",
            "Beat one reads the problem aloud, says what is being found, and names relevant rules or formulas.",
            "Give every algebraic or arithmetic move its own beat; do not skip cancellation or simplification lines.",
            "For each operation, explain why it preserves equality and what changed.",
            "Use one intermediate equation line per beat, blue highlight_terms for active terms, and red red_terms for cancellations.",
            "Morph consecutive equations with transform_matching_tex where possible.",
            "Make the final beat substitute the answer into the original problem, evaluate both sides, and use box_answer.",
            "Copy the supplied problem exactly into problem_latex; do not alter it.",
            "Set audio_duration_sec to null in every generated beat.",
        ],
    }
    try:
        response = provider.request("solve", payload)
    except ProviderError as exc:
        fallback_model = (
            FALLBACK_MODELS.get(provider.model, "gemini-3.6-flash")
            if isinstance(provider, GeminiProvider)
            else None
        )
        if fallback_model is None or not re.search(r"\bHTTP 503\b", str(exc)):
            raise
        LOGGER.warning(
            "Gemini model %s remained overloaded after retries; retrying solve with fallback model %s.",
            provider.model,
            fallback_model,
        )
        response = provider.with_model(fallback_model).request("solve", payload)
    try:
        solution = validate_solution(response)
    except (SolutionError, KeyError) as exc:
        raise SolverError(f"Solver returned an invalid solution: {exc}") from exc
    if _normalize_problem(solution["problem_latex"]) != _normalize_problem(problem_latex):
        raise SolverError(
            "Solver changed the input problem. Correct the transcription and retry."
        )
    passed, result = verify_substitution(
        solution["problem_latex"], solution["final_answer_latex"]
    )
    if not passed:
        raise SolverError(
            "Final-answer substitution failed independent verification: " + result
        )
    phases = [beat["phase"] for beat in solution["beats"]]
    if phases[0] != "introduction" or phases[-1] != "verification":
        raise SolverError("Detailed lesson must start with an introduction and end with verification.")
    if any(phase not in {"concept", "calculation"} for phase in phases[1:-1]):
        raise SolverError("Every middle beat must contain a concept or calculation.")
    solution["verification"] = {
        "method": "local_symbolic_substitution",
        "expression_latex": solution["verification"]["expression_latex"],
        "result": result,
        "passed": True,
    }
    return solution
