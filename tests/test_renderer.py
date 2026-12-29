import os
from pathlib import Path
from unittest.mock import patch

from math_explainer.manim_scene import ACTIVE, _color_latex_terms
from math_explainer.models import load_solution
from math_explainer.renderer import render_video


def test_colors_terms_inside_fraction_without_breaking_latex() -> None:
    source = r"\frac{3(x - 2)}{3} = \frac{15}{3}"
    result = _color_latex_terms(source, ["3"], ["x - 2"], ACTIVE)
    assert r"\textcolor[HTML]{DC2626}{3}" in result
    assert r"\textcolor[HTML]{1D4ED8}{x - 2}" in result
    assert result.count("{") == result.count("}")


def test_renderer_removes_tokens_and_copies_manim_output(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    solution_path = tmp_path / "input" / "solution.json"
    output_path = tmp_path / "logs" / "whiteboard.mp4"
    logs_dir = tmp_path / "logs"
    media_dir = logs_dir / "media"
    manim_output = media_dir / "videos" / "manim_scene" / "480p15" / "whiteboard.mp4"
    manim_output.parent.mkdir(parents=True)
    manim_output.write_bytes(b"mp4")
    solution = load_solution(root / "examples" / "solution.json")
    secret_env = {
        "GEMINI_API_KEY": "test-key",
        "GITHUB_TOKEN": "test-github-token",
    }

    with patch.dict(os.environ, secret_env), patch(
        "math_explainer.renderer.subprocess.run"
    ) as run:
        run.return_value.returncode = 0
        run.return_value.stdout = "rendered"
        run.return_value.stderr = ""
        render_video(solution, solution_path, output_path, logs_dir, media_dir)

    child_env = run.call_args.kwargs["env"]
    assert "GEMINI_API_KEY" not in child_env
    assert "GITHUB_TOKEN" not in child_env
    assert output_path.read_bytes() == b"mp4"
    assert (logs_dir / "render.log").read_text() == "rendered"
