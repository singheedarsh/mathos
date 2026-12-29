from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from math_explainer.models import write_solution

LOGGER = logging.getLogger(__name__)


class RenderError(RuntimeError):
    """Manim could not render a requested whiteboard scene."""


def render_video(
    solution: dict[str, Any],
    solution_path: Path,
    output_path: Path,
    logs_dir: Path,
    media_dir: Path,
) -> Path:
    write_solution(solution, solution_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    media_dir.mkdir(parents=True, exist_ok=True)
    command = [
        "manim",
        str(Path(__file__).with_name("manim_scene.py")),
        "WhiteboardScene",
        "-ql",
        "--format",
        "mp4",
        "--media_dir",
        str(media_dir),
        "--output_file",
        "whiteboard",
        "--disable_caching",
    ]
    env = os.environ.copy()
    env["MATH_EXPLAINER_SOLUTION"] = str(solution_path.resolve())
    env["MATH_EXPLAINER_LOGS"] = str(logs_dir.resolve())
    env.pop("MATH_EXPLAINER_API_KEY", None)
    env.pop("GITHUB_TOKEN", None)
    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=1800,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        if isinstance(exc, subprocess.TimeoutExpired):
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            (logs_dir / "render.log").write_text(
                f"{stdout}\n--- STDERR ---\n{stderr}\nRender timed out.\n",
                encoding="utf-8",
            )
        else:
            (logs_dir / "render.log").write_text(
                f"Could not start Manim: {exc}\n",
                encoding="utf-8",
            )
        raise RenderError(f"Could not start or finish Manim: {exc}") from exc

    render_log = logs_dir / "render.log"
    render_log.write_text(
        result.stdout + ("\n--- STDERR ---\n" if result.stderr else "") + result.stderr,
        encoding="utf-8",
    )
    if result.returncode:
        raise RenderError(
            f"Manim exited with status {result.returncode}. "
            f"See {render_log} and {logs_dir / 'mathtex-errors.log'}."
        )
    candidates = list(media_dir.rglob("whiteboard.mp4"))
    if len(candidates) != 1:
        raise RenderError(
            f"Expected one whiteboard.mp4 output from Manim, found {len(candidates)}."
        )
    shutil.copyfile(candidates[0], output_path)
    LOGGER.info("Rendered whiteboard video: %s", output_path)
    return output_path
