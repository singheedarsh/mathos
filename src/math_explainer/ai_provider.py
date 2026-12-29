from __future__ import annotations

import os
from urllib.parse import urlparse
from typing import Any

import httpx


class ProviderError(RuntimeError):
    """An API-backed OCR or solution provider failed its contract."""


class AIProvider:
    def request(self, task: str, payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class HTTPJSONProvider(AIProvider):
    """Minimal provider adapter for an endpoint accepting task/input JSON."""

    def __init__(
        self,
        endpoint: str,
        api_key: str | None,
        model: str | None = None,
        timeout: float = 90,
        client: httpx.Client | None = None,
    ) -> None:
        parsed = urlparse(endpoint)
        if (
            parsed.scheme != "https"
            and parsed.hostname not in {"localhost", "127.0.0.1"}
        ):
            raise ProviderError("MATH_EXPLAINER_API_URL must use HTTPS.")
        if not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ProviderError("MATH_EXPLAINER_API_URL must be an absolute URL.")
        self.endpoint = endpoint
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self._client = client

    @classmethod
    def from_environment(cls) -> HTTPJSONProvider:
        endpoint = os.environ.get("MATH_EXPLAINER_API_URL", "").strip()
        if not endpoint:
            raise ProviderError(
                "Set MATH_EXPLAINER_API_URL to enable OCR or solution generation."
            )
        return cls(
            endpoint=endpoint,
            api_key=os.environ.get("MATH_EXPLAINER_API_KEY"),
            model=os.environ.get("MATH_EXPLAINER_MODEL"),
        )

    def request(self, task: str, payload: dict[str, Any]) -> dict[str, Any]:
        body: dict[str, Any] = {"task": task, "input": payload}
        if self.model:
            body["model"] = self.model
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        client = self._client or httpx.Client(timeout=self.timeout, follow_redirects=False)
        try:
            response = client.post(self.endpoint, json=body, headers=headers)
            response.raise_for_status()
            result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(
                f"Provider request for task {task!r} failed: {exc}"
            ) from exc
        finally:
            if self._client is None:
                client.close()
        if not isinstance(result, dict):
            raise ProviderError("Provider response must be a JSON object.")
        if "result" in result:
            result = result["result"]
        if not isinstance(result, dict):
            raise ProviderError("Provider response 'result' must be a JSON object.")
        return result
