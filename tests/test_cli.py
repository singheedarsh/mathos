from pathlib import Path
from unittest.mock import patch

from math_explainer.cli import _parser, main, run
from math_explainer.models import load_solution

ROOT = Path(__file__).resolve().parents[1]


def test_cli_writes_actionable_errors_to_run_log(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    logs_dir = tmp_path / "logs"
    result = main(
        [
            "--text",
            "x = 1",
            "--input-dir",
            str(tmp_path / "input"),
            "--output-dir",
            str(tmp_path / "output"),
            "--logs-dir",
            str(logs_dir),
        ]
    )
    assert result == 1
    log = (logs_dir / "math-explainer.log").read_text()
    assert "GEMINI_API_KEY is not available" in log


def test_run_passes_log_directory_to_video_assembler(tmp_path: Path) -> None:
    solution = load_solution(ROOT / "examples" / "solution.json")
    for beat in solution["beats"]:
        beat["audio_duration_sec"] = 10.0
    args = _parser().parse_args(
        [
            "--demo",
            "--input-dir",
            str(tmp_path / "input"),
            "--output-dir",
            str(tmp_path / "output"),
            "--logs-dir",
            str(tmp_path / "logs"),
        ]
    )
    audio_paths = {beat["id"]: tmp_path / f"{beat['id']}.mp3" for beat in solution["beats"]}
    with (
        patch("math_explainer.cli._select_solution", return_value=(solution, ROOT / "examples" / "solution.json")),
        patch("math_explainer.cli.generate_audio", return_value=audio_paths),
        patch("math_explainer.cli.render_video"),
        patch("math_explainer.cli.assemble_video") as assemble,
    ):
        output = run(args)

    assert output == tmp_path / "output" / "3-x-2-4-19.mp4"
    assert assemble.call_args.args[-1] == tmp_path / "logs"
