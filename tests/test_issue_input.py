import pytest

from math_explainer.issue_input import IssueInputError, parse_issue_content


def test_image_issue_uses_attachment_without_treating_title_as_math() -> None:
    text, image = parse_issue_content(
        "Math explainer",
        "Please transcribe this photo: ![problem](https://github.com/user-attachments/assets/id)",
    )
    assert text is None
    assert image == "https://github.com/user-attachments/assets/id"


def test_corrected_issue_text_overrides_original_image() -> None:
    text, image = parse_issue_content(
        "Math explainer",
        "![problem](https://github.com/user-attachments/assets/id)\n\n"
        "## Corrected LaTeX\n```latex\n2x + 3 = 11\n```\n",
    )
    assert text == "2x + 3 = 11"
    assert image is None


def test_issue_rejects_multiple_image_attachments() -> None:
    with pytest.raises(IssueInputError, match="only one image"):
        parse_issue_content(
            "Math",
            "![one](https://github.com/user-attachments/assets/one)\n"
            "![two](https://github.com/user-attachments/assets/two)",
        )
