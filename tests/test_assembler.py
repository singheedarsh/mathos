from pathlib import Path
from unittest.mock import patch

from math_explainer.assembler import assemble_video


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
    with patch("math_explainer.assembler.subprocess.run") as run:
        assemble_video(
            solution,
            video,
            {"step-one": audio, "step-two": audio},
            srt,
            output,
        )
    command = run.call_args.args[0]
    assert command[command.index("-filter_complex") + 1].count("concat=n=2") == 1
    assert command[-2:] == ["+faststart", str(output)]
    assert "mov_text" in command
