import json

import httpx
import pytest

from math_explainer.ai_provider import GeminiProvider, ProviderError


def test_gemini_provider_uses_api_key_header_and_parses_json() -> None:
    result = {"latex": "2x + 3 = 11"}
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": json.dumps(result)}]},
                    }
                ]
            },
        )

    provider = GeminiProvider(
        "secret-key",
        model="gemini-test",
        client=httpx.Client(transport=httpx.MockTransport(respond)),
    )

    assert provider.request(
        "image_to_latex",
        {"mime_type": "image/png", "image_base64": "aW1hZ2U="},
    ) == result
    assert requests[0].headers["x-goog-api-key"] == "secret-key"
    assert "secret-key" not in str(requests[0].url)
    body = json.loads(requests[0].content)
    assert body["contents"][0]["parts"][1]["inlineData"] == {
        "mimeType": "image/png",
        "data": "aW1hZ2U=",
    }


def test_gemini_provider_rejects_non_json_response() -> None:
    provider = GeminiProvider(
        "secret-key",
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(
                    200,
                    json={
                        "candidates": [
                            {
                                "finishReason": "STOP",
                                "content": {"parts": [{"text": "not json"}]},
                            }
                        ]
                    },
                )
            )
        ),
    )
    with pytest.raises(ProviderError, match="no valid JSON"):
        provider.request("solve", {"problem_latex": "x = 1"})


def test_gemini_provider_retries_transient_service_errors() -> None:
    attempts = 0
    waits = []

    def respond(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503, json={"error": {"message": "try again"}})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": '{"ok": true}'}]},
                    }
                ]
            },
        )

    provider = GeminiProvider(
        "secret-key",
        client=httpx.Client(transport=httpx.MockTransport(respond)),
    )
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr("math_explainer.ai_provider.time.sleep", waits.append)
        assert provider.request("solve", {"problem_latex": "x = 1"}) == {"ok": True}
    assert attempts == 3
    assert waits == [1, 2]


def test_gemini_provider_rejects_missing_api_key() -> None:
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        GeminiProvider("")


def test_gemini_provider_uses_default_model_for_empty_environment_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from math_explainer.ai_provider import DEFAULT_MODEL

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "")
    assert GeminiProvider.from_environment().model == DEFAULT_MODEL
