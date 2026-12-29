from __future__ import annotations

import base64
import re
from pathlib import Path

from math_explainer.ai_provider import AIProvider

MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_SIGNATURES = {
    "png": (b"\x89PNG\r\n\x1a\n", "image/png"),
    "jpeg": (b"\xff\xd8\xff", "image/jpeg"),
    "gif": (b"GIF87a", "image/gif"),
    "webp": (b"RIFF", "image/webp"),
}


class OCRInputError(ValueError):
    """The supplied image or recognized LaTeX is invalid."""


def normalize_problem_text(text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        raise OCRInputError("Provide pasted math text or corrected LaTeX.")
    if len(cleaned) > 12000:
        raise OCRInputError("Math text exceeds the 12,000-character limit.")
    return cleaned


def _read_image(path: Path) -> tuple[bytes, str]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise OCRInputError(f"Cannot read image {path}: {exc}") from exc
    if not data:
        raise OCRInputError("The uploaded image is empty.")
    if len(data) > MAX_IMAGE_BYTES:
        raise OCRInputError("Image exceeds the 10 MiB size limit.")
    mime = None
    for kind, (signature, content_type) in IMAGE_SIGNATURES.items():
        if data.startswith(signature) and (
            kind != "webp" or data[8:12] == b"WEBP"
        ):
            mime = content_type
            break
    if mime is None:
        raise OCRInputError("Image must be PNG, JPEG, GIF, or WebP.")
    return data, mime


def image_to_latex(path: Path, provider: AIProvider) -> str:
    data, mime = _read_image(path)
    response = provider.request(
        "image_to_latex",
        {
            "mime_type": mime,
            "image_base64": base64.b64encode(data).decode("ascii"),
            "instruction": (
                "Transcribe only the math problem into LaTeX. Preserve minus signs, "
                "fraction bars, exponents, and grouping exactly. Return JSON with "
                "one string field named latex. Do not solve the problem."
            ),
        },
    )
    latex = response.get("latex")
    if not isinstance(latex, str):
        raise OCRInputError("OCR provider response must contain a string field 'latex'.")
    return normalize_problem_text(latex)


def extract_image_urls(markdown: str) -> list[str]:
    return re.findall(
        r"!\[[^\]]{0,500}\]\((https://[^)\s]{1,2048})\)",
        markdown,
        flags=re.IGNORECASE,
    )


def strip_image_markup(markdown: str) -> str:
    text = re.sub(r"!\[[^\]]{0,500}\]\(https://[^)\s]{1,2048}\)", "", markdown)
    return text.strip()
