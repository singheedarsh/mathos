from __future__ import annotations

from pathlib import Path
from textwrap import fill
from typing import Any


def _timestamp(seconds: float) -> str:
    millis = round(seconds * 1000)
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    whole_seconds, millis = divmod(millis, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{millis:03}"


def write_srt(solution: dict[str, Any], path: Path, buffer_sec: float = 0.4) -> None:
    lines: list[str] = []
    timeline = 0.0
    for index, beat in enumerate(solution["beats"], start=1):
        duration = beat["audio_duration_sec"]
        if duration is None:
            raise ValueError(f"Beat {beat['id']} has no measured narration duration.")
        lines.extend(
            [
                str(index),
                f"{_timestamp(timeline)} --> {_timestamp(timeline + duration)}",
                fill(" ".join(beat["narration_text"].split()), width=58),
                "",
            ]
        )
        timeline += duration + buffer_sec
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
