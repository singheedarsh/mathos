from pathlib import Path
from unittest.mock import patch

import aiohttp

from math_explainer.models import load_solution
from math_explainer.subtitles import write_srt
from math_explainer.tts import _fallback_duration, generate_audio

ROOT = Path(__file__).resolve().parents[1]


def test_srt_uses_measured_beat_durations_and_padding(tmp_path: Path) -> None:
    solution = {
        "beats": [
            {"id": "one", "narration_text": "First step.", "audio_duration_sec": 2.0},
            {"id": "two", "narration_text": "Second step.", "audio_duration_sec": 3.0},
        ]
    }
    output = tmp_path / "captions.srt"
    write_srt(solution, output)
    text = output.read_text()
    assert "00:00:00,000 --> 00:00:02,000" in text
    assert "00:00:02,400 --> 00:00:05,400" in text


def test_silent_fallback_is_nonzero_and_scales_with_words() -> None:
    assert _fallback_duration("one two") == 1.8
    assert _fallback_duration("one two three four five") == 2.0


def test_tts_network_failure_uses_logged_silent_timing(tmp_path: Path) -> None:
    solution = load_solution(ROOT / "tests" / "fixtures" / "solution.json")
    solution["beats"][0]["audio_duration_sec"] = None

    async def network_blocked(*_args: object) -> None:
        raise aiohttp.ClientError("network blocked")

    def create_silence(path: Path, _duration: float) -> None:
        path.write_bytes(b"silent-audio-fixture")

    with patch("math_explainer.tts._synthesize", side_effect=network_blocked), patch(
        "math_explainer.tts._write_silence", side_effect=create_silence
    ):
        audio_paths = generate_audio(
            solution,
            tmp_path / "audio",
            tmp_path / "solution.json",
            tmp_path / "captions.srt",
        )

    assert audio_paths["sample-equation"].read_bytes() == b"silent-audio-fixture"
    assert solution["beats"][0]["audio_duration_sec"] == 2.4
    assert "00:00:00,000 --> 00:00:02,400" in (tmp_path / "captions.srt").read_text()
