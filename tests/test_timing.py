from pathlib import Path
from unittest.mock import patch

import aiohttp
import pytest

from math_explainer.models import load_solution
from math_explainer.subtitles import write_srt
from math_explainer.tts import TTSError, generate_audio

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


def test_tts_network_failure_fails_loudly_without_silent_audio(tmp_path: Path) -> None:
    solution = load_solution(ROOT / "examples" / "solution.json")

    async def network_blocked(*_args: object) -> None:
        raise aiohttp.ClientError("network blocked")

    with patch("math_explainer.tts._synthesize", side_effect=network_blocked):
        with pytest.raises(TTSError, match="network blocked"):
            generate_audio(
                solution,
                tmp_path / "audio",
                tmp_path / "solution.json",
                tmp_path / "captions.srt",
            )
    assert not list((tmp_path / "audio").glob("*.mp3"))
