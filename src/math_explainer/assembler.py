from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from math_explainer.tts import BUFFER_SEC


class AssemblyError(RuntimeError):
    """FFmpeg could not mux the rendered video, narration, and captions."""


def assemble_video(
    solution: dict[str, Any],
    video_path: Path,
    audio_paths: dict[str, Path],
    srt_path: Path,
    output_path: Path,
) -> Path:
    if not video_path.is_file():
        raise AssemblyError(f"Rendered video does not exist: {video_path}")
    if not srt_path.is_file():
        raise AssemblyError(f"Subtitle file does not exist: {srt_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video_path)]
    for beat in solution["beats"]:
        audio = audio_paths.get(beat["id"])
        if audio is None or not audio.is_file():
            raise AssemblyError(f"Audio is missing for beat {beat['id']}.")
        command.extend(["-i", str(audio)])
    subtitle_input_index = len(solution["beats"]) + 1
    command.extend(["-i", str(srt_path)])

    filters: list[str] = []
    labels: list[str] = []
    for index, beat in enumerate(solution["beats"], start=1):
        duration = beat["audio_duration_sec"]
        if duration is None or duration <= 0:
            raise AssemblyError(f"Beat {beat['id']} has no positive audio duration.")
        padded_duration = duration + BUFFER_SEC
        label = f"a{index - 1}"
        filters.append(
            f"[{index}:a]aresample=48000,apad=pad_dur={BUFFER_SEC:.3f},"
            f"atrim=duration={padded_duration:.6f},asetpts=PTS-STARTPTS[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append(
        "".join(labels)
        + f"concat=n={len(labels)}:v=0:a=1[aout]"
    )
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-map",
            f"{subtitle_input_index}:s:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-c:s",
            "mov_text",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )
    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=1800,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        details = exc.stderr.strip() if isinstance(exc, subprocess.CalledProcessError) else str(exc)
        raise AssemblyError(f"FFmpeg video assembly failed: {details}") from exc
    return output_path
