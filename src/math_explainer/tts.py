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


def _fallback_duration(text: str) -> float:
    word_count = len(text.split())
    return max(1.8, round(word_count / 2.5, 2))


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
        from mutagen import File as MutagenFile

        audio = MutagenFile(path)
        if audio is None or audio.info is None or audio.info.length <= 0:
            raise RuntimeError(f"Cannot measure generated audio duration: {path}")
        return float(audio.info.length)


def _write_silence(path: Path, duration: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=24000:cl=mono",
                "-t",
                f"{duration:.3f}",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "64k",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=max(30, int(duration) + 10),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        details = exc.stderr.strip() if isinstance(exc, subprocess.CalledProcessError) else str(exc)
        raise RuntimeError(f"Could not create silent fallback audio: {details}") from exc


def _network_exception_types() -> tuple[type[BaseException], ...]:
    import aiohttp
    import edge_tts

    return (
        aiohttp.ClientError,
        OSError,
        TimeoutError,
        asyncio.TimeoutError,
        edge_tts.exceptions.NoAudioReceived,
    )


async def _synthesize(text: str, voice: str, path: Path) -> None:
    import edge_tts

    await edge_tts.Communicate(text, voice).save(str(path))


def generate_audio(
    solution: dict[str, Any],
    audio_dir: Path,
    solution_path: Path,
    srt_path: Path,
    voice: str = VOICE,
    silent_timed: bool = False,
) -> dict[str, Path]:
    audio_dir.mkdir(parents=True, exist_ok=True)
    audio_paths: dict[str, Path] = {}
    for beat in solution["beats"]:
        path = audio_dir / f"{beat['id']}.mp3"
        audio_paths[beat["id"]] = path
        if silent_timed:
            duration = beat["audio_duration_sec"] or _fallback_duration(
                beat["narration_text"]
            )
            _write_silence(path, duration)
            beat["audio_duration_sec"] = duration
            LOGGER.info("Using explicitly requested silent timing for beat %s.", beat["id"])
            continue

        try:
            asyncio.run(_synthesize(beat["narration_text"], voice, path))
        except _network_exception_types() as exc:
            LOGGER.warning(
                "TTS network failure for beat %s (%s); using silent-timed fallback.",
                beat["id"],
                exc,
            )
            duration = _fallback_duration(beat["narration_text"])
            _write_silence(path, duration)
            beat["audio_duration_sec"] = duration
        else:
            beat["audio_duration_sec"] = measure_audio_duration(path)

    write_solution(solution, solution_path)
    write_srt(solution, srt_path, BUFFER_SEC)
    return audio_paths
