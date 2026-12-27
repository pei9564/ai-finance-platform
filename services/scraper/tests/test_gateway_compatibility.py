import json

import httpx
import pytest

from finance_scraper.domain import AIConfig
from finance_scraper.infrastructure import llm_gateway


def test_only_explicit_optional_extension_rejection_is_retried(monkeypatch):
    monkeypatch.setenv("VLLM_BASE_URL", "https://gateway.example/v1")
    monkeypatch.setenv("VLLM_MODEL", "fixture")
    monkeypatch.setenv("VLLM_API_KEY", "fixture")
    monkeypatch.setattr(llm_gateway, "_unsupported_template_gateways", set())
    requests = []

    def handle(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if "chat_template_kwargs" in payload:
            return httpx.Response(
                400, json={"error": {"message": 'Unknown name "chat_template_kwargs"'}}
            )
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "中文結果"}, "finish_reason": "stop"}]}
        )

    client = httpx.Client
    monkeypatch.setattr(
        llm_gateway.httpx,
        "Client",
        lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs),
    )
    assert llm_gateway.LLMGatewayClient(AIConfig()).chat("test", 900) == "中文結果"
    assert llm_gateway.LLMGatewayClient(AIConfig()).chat("test", 900) == "中文結果"
    assert len(requests) == 3 and "chat_template_kwargs" not in requests[-1]


@pytest.mark.parametrize(
    "status,message",
    [
        (400, "Invalid token limit"),
        (401, "Unauthorized"),
        (429, "Rate limit"),
        (500, "Unknown chat_template_kwargs"),
    ],
)
def test_other_gateway_errors_are_not_retried(monkeypatch, status, message):
    monkeypatch.setenv("VLLM_BASE_URL", "https://gateway.example/v1")
    monkeypatch.setenv("VLLM_MODEL", "fixture")
    monkeypatch.setenv("VLLM_API_KEY", "fixture")
    monkeypatch.setattr(llm_gateway, "_unsupported_template_gateways", set())
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(status, json={"error": {"message": message}})

    client = httpx.Client
    monkeypatch.setattr(
        llm_gateway.httpx,
        "Client",
        lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs),
    )
    with pytest.raises(httpx.HTTPStatusError):
        llm_gateway.LLMGatewayClient(AIConfig()).chat("test", 900)
    assert len(calls) == 1
