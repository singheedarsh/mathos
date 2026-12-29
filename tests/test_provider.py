import httpx
import pytest

from math_explainer.ai_provider import HTTPJSONProvider, ProviderError


def test_provider_requires_tls_for_remote_endpoints() -> None:
    with pytest.raises(ProviderError, match="HTTPS"):
        HTTPJSONProvider("http://api.example.test/math", "token")


def test_provider_rejects_credentials_in_endpoint_url() -> None:
    with pytest.raises(ProviderError, match="absolute URL"):
        HTTPJSONProvider("https://user:token@api.example.test/math", "token")


def test_provider_uses_a_generic_task_json_contract() -> None:
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"result": {"latex": "x + 1"}})

    client = httpx.Client(transport=httpx.MockTransport(respond))
    provider = HTTPJSONProvider(
        "https://api.example.test/math",
        "test-token",
        model="example-model",
        client=client,
    )
    assert provider.request("image_to_latex", {"image_base64": "AA=="}) == {
        "latex": "x + 1"
    }
    assert requests[0].headers["authorization"] == "Bearer test-token"
    assert requests[0].read().decode() == (
        '{"task":"image_to_latex","input":{"image_base64":"AA=="},'
        '"model":"example-model"}'
    )
    client.close()
