from pathlib import Path

from math_explainer.cli import main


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
