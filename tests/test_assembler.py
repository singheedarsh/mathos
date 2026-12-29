from pathlib import Path
import subprocess
from unittest.mock import patch

import pytest

from math_explainer.assembler import AssemblyError, _verify_audio_stream, assemble_video


def test_assembler_concatenates_per_beat_audio_and_embeds_srt(tmp_path: Path) -> None:
    video = tmp_path / "video.mp4"
    audio = tmp_path / "one.mp3"
    srt = tmp_path / "captions.srt"
    output = tmp_path / "final.mp4"
    for path in (video, audio, srt):
        path.write_bytes(b"fixture")
    solution = {
        "beats": [
            {"id": "step-one", "audio_duration_sec": 2.0},
            {"id": "step-two", "audio_duration_sec": 3.0},
        ]
    }
    calls = [
        subprocess.CompletedProcess([], 0, stdout="", stderr=""),
        subprocess.CompletedProcess(
            [],
            0,
            stdout='{"streams":[{"codec_type":"audio","codec_name":"aac","duration":"5"}]}',
            stderr="",
        ),
        subprocess.CompletedProcess(
            [],
            0,
            stdout="",
            stderr="[Parsed_volumedetect_0] mean_volume: -20.0 dB\n"
            "[Parsed_volumedetect_0] max_volume: -2.0 dB\n",
        ),
    ]
    with patch("math_explainer.assembler.subprocess.run", side_effect=calls) as run:
        assemble_video(
            solution,
            video,
            {"step-one": audio, "step-two": audio},
            srt,
            output,
            tmp_path / "logs",
        )
    command = run.call_args_list[0].args[0]
    assert command[command.index("-filter_complex") + 1].count("concat=n=2") == 1
    assert command[command.index("-vf") + 1].startswith("subtitles=filename=")
    assert command[-2:] == ["+faststart", str(output)]
    assert (tmp_path / "logs" / "audio-analysis.log").is_file()


def test_assembler_rejects_an_silent_final_audio_stream(tmp_path: Path) -> None:
    probe = subprocess.CompletedProcess(
        [],
        0,
        stdout='{"streams":[{"codec_type":"audio","codec_name":"aac"}]}',
        stderr="",
    )
    silent_analysis = subprocess.CompletedProcess(
        [],
        0,
        stdout="",
        stderr="[Parsed_volumedetect_0] mean_volume: -inf dB\n"
        "[Parsed_volumedetect_0] max_volume: -inf dB\n",
    )
    with patch(
        "math_explainer.assembler.subprocess.run",
        side_effect=[probe, silent_analysis],
    ):
        with pytest.raises(AssemblyError, match="audio is silent"):
            _verify_audio_stream(tmp_path / "video.mp4", tmp_path / "logs")
