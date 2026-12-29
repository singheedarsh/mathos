from pathlib import Path

import pytest

from math_explainer.ocr import OCRInputError, extract_image_urls, image_to_latex


class FakeProvider:
    def __init__(self, result: dict[str, str]) -> None:
        self.result = result

    def request(self, task: str, payload: dict) -> dict[str, str]:
        assert task == "image_to_latex"
        assert payload["mime_type"] == "image/png"
        return self.result


def test_ocr_passes_image_to_pluggable_backend(tmp_path: Path) -> None:
    image = tmp_path / "problem.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\nexample")
    assert image_to_latex(image, FakeProvider({"latex": "2x + 3 = 11"})) == "2x + 3 = 11"


def test_ocr_requires_a_latex_response(tmp_path: Path) -> None:
    image = tmp_path / "problem.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\nexample")
    with pytest.raises(OCRInputError, match="string field 'latex'"):
        image_to_latex(image, FakeProvider({}))


def test_extracts_only_markdown_image_attachments() -> None:
    issue = "Solve this: ![math](https://github.com/user-attachments/assets/abc)"
    assert extract_image_urls(issue) == [
        "https://github.com/user-attachments/assets/abc"
    ]
