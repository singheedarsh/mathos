from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from math_explainer.tts import BUFFER_SEC


class AssemblyError(RuntimeError):
    """FFmpeg could not mux the rendered video, narration, and captions."""


def _escape_filter_path(path: Path) -> str:
    return (
        str(path.resolve())
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def _verify_audio_stream(video_path: Path, logs_dir: Path) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    try:
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name,duration",
                "-of",
                "json",
                str(video_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        streams = json.loads(probe.stdout).get("streams", [])
        audio_streams = [stream for stream in streams if stream.get("codec_type") == "audio"]
        if not audio_streams:
            raise AssemblyError("Final MP4 contains no audio stream.")
        analysis = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-i",
                str(video_path),
                "-map",
                "0:a:0",
                "-af",
                "volumedetect",
                "-f",
                "null",
                "-",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=180,
        )
    except AssemblyError:
        raise
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        details = (
            exc.stderr.strip()
            if isinstance(exc, subprocess.CalledProcessError) and exc.stderr
            else str(exc)
        )
        raise AssemblyError(f"Could not verify final MP4 audio: {details}") from exc

    report = analysis.stderr
    mean_match = re.search(r"mean_volume:\s*(-inf|[-+]?\d+(?:\.\d+)?)\s*dB", report)
    max_match = re.search(r"max_volume:\s*(-inf|[-+]?\d+(?:\.\d+)?)\s*dB", report)
    if mean_match is None or max_match is None or max_match.group(1) == "-inf":
        (logs_dir / "audio-analysis.log").write_text(
            "Audio stream has no measurable non-zero volume.\n" + report,
            encoding="utf-8",
        )
        raise AssemblyError("Final MP4 audio is silent; refusing to publish it.")

    stats = (
        f"codec={audio_streams[0].get('codec_name', 'unknown')}\n"
        f"duration_sec={audio_streams[0].get('duration', 'unknown')}\n"
        f"mean_volume_db={mean_match.group(1)}\n"
        f"max_volume_db={max_match.group(1)}\n"
    )
    (logs_dir / "audio-analysis.log").write_text(stats + report, encoding="utf-8")
    import logging

    logging.getLogger("math_explainer.assembler").info(
        "Final MP4 audio verified: codec=%s duration=%s sec mean=%s dB peak=%s dB",
        audio_streams[0].get("codec_name", "unknown"),
        audio_streams[0].get("duration", "unknown"),
        mean_match.group(1),
        max_match.group(1),
    )


def assemble_video(
    solution: dict[str, Any],
    video_path: Path,
    audio_paths: dict[str, Path],
    srt_path: Path,
    output_path: Path,
    logs_dir: Path,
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
    filters.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1[aout]")
    subtitle_path = _escape_filter_path(srt_path)
    video_filter = (
        f"subtitles=filename='{subtitle_path}':"
        "force_style='FontName=DejaVu Sans,FontSize=22,Outline=2,"
        "Shadow=1,Alignment=2,MarginV=28'"
    )
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-vf",
            video_filter,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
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
        details = (
            exc.stderr.strip()
            if isinstance(exc, subprocess.CalledProcessError) and exc.stderr
            else str(exc)
        )
        raise AssemblyError(f"FFmpeg video assembly failed: {details}") from exc
    _verify_audio_stream(output_path, logs_dir)
    return output_path
