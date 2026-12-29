from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.8-flash"
RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
LOGGER = logging.getLogger(__name__)

TEACHER_SYSTEM_PROMPT = """You are a patient, precise mathematics teacher writing a spoken
whiteboard lesson for a learner. Produce student-facing explanations, not hidden
internal reasoning. Return only a JSON object matching the requested solution
contract.

The lesson must be thorough and unhurried: target 60-180 seconds when read
naturally at about 130 words per minute (roughly 150-350 spoken words). Use at
least five beats. Beat one reads the exact problem aloud, says what is being
found, and names the relevant rule/formula. Make every distinct algebraic or
arithmetic operation its own middle beat; do not combine moving terms,
cancelling, simplifying arithmetic, or evaluating a result into one jump.
Narrate why each operation preserves equality and how the expression changes.
Each beat displays one clean intermediate equation line, uses blue
highlight_terms for the active term(s), red red_terms for terms being
cancelled, and has natural narration which explains the line. Use
transform_matching_tex for successive algebra lines when possible. The final
beat substitutes the proposed answer into the original problem, evaluates both
sides explicitly, states that they match, and uses box_answer.

Copy the supplied problem exactly into problem_latex. Do not invent steps,
skip arithmetic, change the problem, or claim a check passed unless it really
does. Set audio_duration_sec to null in every generated beat. Set
estimated_duration_sec to a realistic 60-180 second estimate. Use only these
visual_action values: write, write_then_highlight, transform_matching_tex,
cancel, box_answer. Use phases introduction for the first beat, concept or
calculation for all middle beats, and verification for the final beat. For
unsupported or ambiguous problems, return a valid response only if you can
derive and verify the answer; otherwise the caller will reject it."""

OCR_SYSTEM_PROMPT = """Transcribe only the mathematical problem shown in the
image into clean LaTeX. Preserve minus signs, fraction bars, exponents, and
grouping exactly. Do not solve or simplify it. Return only a JSON object with a
single string field named latex."""


class ProviderError(RuntimeError):
    """Gemini API request or response failed its contract."""


class AIProvider:
    def request(self, task: str, payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class GeminiProvider(AIProvider):
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        client: httpx.Client | None = None,
    ) -> None:
        if not api_key.strip():
            raise ProviderError(
                "GEMINI_API_KEY is empty. Add it under repository Settings → Secrets and variables → Actions."
            )
        if not model or not all(character.isalnum() or character in "._-" for character in model):
            raise ProviderError("GEMINI_MODEL contains unsupported characters.")
        self.api_key = api_key
        self.model = model
        self.url = f"{GEMINI_API_BASE}/{quote(model, safe='.-_')}:generateContent"
        self._client = client

    @classmethod
    def from_environment(cls) -> GeminiProvider:
        api_key = os.environ.get("GEMINI_API_KEY", "")
        if not api_key:
            raise ProviderError(
                "GEMINI_API_KEY is not available. Add it as a GitHub Actions repository secret."
            )
        return cls(api_key, os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL)

    def request(self, task: str, payload: dict[str, Any]) -> dict[str, Any]:
        if task == "solve":
            system_prompt = TEACHER_SYSTEM_PROMPT
            parts = [
                {
                    "text": (
                        "Create a detailed worked lesson for this exact input. "
                        "Return the fields required by the solution JSON schema:\n"
                        + json.dumps(payload, ensure_ascii=False)
                    )
                }
            ]
        elif task == "image_to_latex":
            system_prompt = OCR_SYSTEM_PROMPT
            mime_type = payload.get("mime_type")
            image_base64 = payload.get("image_base64")
            if not isinstance(mime_type, str) or not isinstance(image_base64, str):
                raise ProviderError("Gemini image input is missing MIME type or bytes.")
            parts = [
                {"text": OCR_SYSTEM_PROMPT},
                {
                    "inlineData": {
                        "mimeType": mime_type,
                        "data": image_base64,
                    }
                },
            ]
        else:
            raise ProviderError(f"Unsupported Gemini task: {task!r}")

        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.25 if task == "solve" else 0,
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
            },
        }
        client = self._client or httpx.Client(timeout=120, follow_redirects=False)
        try:
            for attempt in range(MAX_ATTEMPTS):
                response = client.post(
                    self.url,
                    json=body,
                    headers={
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                        "x-goog-api-key": self.api_key,
                    },
                )
                if (
                    response.status_code in RETRYABLE_STATUSES
                    and attempt < MAX_ATTEMPTS - 1
                ):
                    backoff = float(min(2**attempt, 30))
                    try:
                        retry_after = float(response.headers.get("Retry-After", 0))
                    except ValueError:
                        retry_after = 0
                    delay = min(max(backoff, retry_after), 30)
                    LOGGER.warning(
                        "Gemini %s returned HTTP %d; retry %d/%d in %.1f seconds.",
                        task,
                        response.status_code,
                        attempt + 1,
                        MAX_ATTEMPTS - 1,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                response.raise_for_status()
                envelope = response.json()
                break
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            detail = _safe_error_message(exc.response)
            raise ProviderError(
                f"Gemini {task} request failed with HTTP {status}: {detail}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(
                f"Gemini {task} request failed ({type(exc).__name__}): {exc}"
            ) from exc
        finally:
            if self._client is None:
                client.close()

        try:
            candidate = envelope["candidates"][0]
            finish_reason = candidate.get("finishReason", "")
            if finish_reason in {"SAFETY", "RECITATION", "MAX_TOKENS"}:
                raise ProviderError(
                    f"Gemini stopped the {task} response ({finish_reason}); retry with a clearer, shorter problem."
                )
            text = "".join(
                part.get("text", "")
                for part in candidate["content"]["parts"]
                if isinstance(part.get("text"), str)
            )
            result = json.loads(text)
        except ProviderError:
            raise
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ProviderError(
                f"Gemini returned no valid JSON content for {task}."
            ) from exc
        if not isinstance(result, dict):
            raise ProviderError("Gemini response must be a JSON object.")
        return result

    def with_model(self, model: str) -> GeminiProvider:
        return GeminiProvider(self.api_key, model, self._client)


def _safe_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return "request rejected"
    error = payload.get("error", {})
    message = error.get("message", "") if isinstance(error, dict) else ""
    return str(message)[:500] or "request rejected"
