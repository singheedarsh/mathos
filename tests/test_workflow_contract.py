import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_phone_ui_dispatch_inputs_match_render_workflow() -> None:
    workflow = (ROOT / ".github" / "workflows" / "render_video.yml").read_text()
    workflow_inputs = workflow.split("    inputs:\n", maxsplit=1)[1].split(
        "  issues:\n", maxsplit=1
    )[0]
    expected = set(re.findall(r"^      ([a-z][a-z0-9_]*):", workflow_inputs, re.MULTILINE))

    ui = (ROOT / "docs" / "index.html").read_text()
    dispatched = re.search(r"inputs:\s*\{([^}]+)\}", ui)
    assert dispatched is not None
    actual = set(re.findall(r"\b([a-z][a-z0-9_]*)\s*:", dispatched.group(1)))
    assert actual == expected


def test_workflow_steps_do_not_repeat_environment_mappings() -> None:
    workflow = (ROOT / ".github" / "workflows" / "render_video.yml").read_text()
    steps = re.split(r"^      - name:", workflow, flags=re.MULTILINE)[1:]
    for step in steps:
        assert len(re.findall(r"^        env:", step, re.MULTILINE)) <= 1


def test_checked_in_example_is_explicitly_a_sample_not_live_solve() -> None:
    cli = (ROOT / "src" / "math_explainer" / "cli.py").read_text()
    readme = (ROOT / "README.md").read_text()
    workflow = (ROOT / ".github" / "workflows" / "render_video.yml").read_text()
    assert "checked-in sample solution (not a live Gemini solve)" in " ".join(cli.split())
    assert "checked-in sample (not a live Gemini solve)" in " ".join(readme.split())
    assert "checked-in sample (not a live Gemini solve)" in workflow
