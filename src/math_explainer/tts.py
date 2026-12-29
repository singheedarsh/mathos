from __future__ import annotations

import asyncio
import logging
import subprocess
from pathlib import Path
from typing import Any

from math_explainer.models import write_solution
from math_explainer.subtitles import write_srt

LOGGER = logging.getLogger(__name__)
VOICE = "en-US-AriaNeural"
BUFFER_SEC = 0.4
MIN_LESSON_SEC = 60.0
MAX_LESSON_SEC = 180.0


class TTSError(RuntimeError):
    """Edge TTS or audio measurement failed; no silent substitute is produced."""


def measure_audio_duration(path: Path) -> float:
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        duration = float(result.stdout.strip())
        if duration > 0:
            return duration
        raise ValueError("ffprobe returned a non-positive duration.")
    except (OSError, subprocess.SubprocessError, ValueError):
        try:
            from mutagen import File as MutagenFile

            audio = MutagenFile(path)
        except (OSError, ValueError) as exc:
            raise TTSError(f"Could not measure TTS audio {path}: {exc}") from exc
        if audio is None or audio.info is None or audio.info.length <= 0:
            raise TTSError(f"Could not measure a positive duration for TTS audio {path}.")
        return float(audio.info.length)


async def _synthesize(text: str, voice: str, path: Path) -> None:
    import edge_tts

    await edge_tts.Communicate(text, voice).save(str(path))


def generate_audio(
    solution: dict[str, Any],
    audio_dir: Path,
    solution_path: Path,
    srt_path: Path,
    voice: str = VOICE,
) -> dict[str, Path]:
    audio_dir.mkdir(parents=True, exist_ok=True)
    audio_paths: dict[str, Path] = {}
    for beat in solution["beats"]:
        path = audio_dir / f"{beat['id']}.mp3"
        audio_paths[beat["id"]] = path
        try:
            asyncio.run(_synthesize(beat["narration_text"], voice, path))
            if not path.is_file() or path.stat().st_size == 0:
                raise TTSError("Edge TTS returned without writing an audio file.")
            beat["audio_duration_sec"] = measure_audio_duration(path)
        except Exception as exc:
            raise TTSError(
                f"edge-tts failed for beat {beat['id']} using voice {voice}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        LOGGER.info(
            "TTS beat=%s voice=%s measured_audio_duration_sec=%.3f",
            beat["id"],
            voice,
            beat["audio_duration_sec"],
        )

    total_duration = sum(beat["audio_duration_sec"] for beat in solution["beats"])
    if not MIN_LESSON_SEC <= total_duration <= MAX_LESSON_SEC:
        raise TTSError(
            f"Measured lesson narration is {total_duration:.1f} seconds; "
            f"required duration is {MIN_LESSON_SEC:.0f}-{MAX_LESSON_SEC:.0f} seconds. "
            "Expand or shorten the explanation and render again."
        )
    solution["estimated_duration_sec"] = round(total_duration, 1)
    write_solution(solution, solution_path)
    write_srt(solution, srt_path, BUFFER_SEC)
    LOGGER.info(
        "TTS complete: %d voiced beats, total=%.3f sec, voice=%s",
        len(audio_paths),
        total_duration,
        voice,
    )
    return audio_paths
