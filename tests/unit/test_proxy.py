from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.auth import ApiKeyStore
from app.api.main import create_app
from app.proxy.providers import MockProvider, Provider
from app.proxy.resilience import CircuitBreaker, CircuitOpenError, retry_with_jitter
from app.proxy.stream_buffer import StreamTokenBuffer


def _make_proxy_client(provider: Provider | None = None) -> TestClient:
    hmac_key = b"t12-proxy-hmac-key-32-bytes-ok!!"
    key_store = ApiKeyStore(hmac_key)
    key_store.register_key(
        "proxy-only-key",
        tenant_id="tenant_alpha",
        permissions=frozenset({"proxy"}),
    )
    key_store.register_key(
        "proxy-detok-key",
        tenant_id="tenant_alpha",
        permissions=frozenset({"proxy", "detokenize"}),
    )
    key_store.register_key(
        "no-proxy-key",
        tenant_id="tenant_alpha",
        permissions=frozenset({"sanitize"}),
    )
    app = create_app(
        audit_hmac_key=hmac_key,
        api_key_store=key_store,
        llm_provider=provider or MockProvider(),
    )
    return TestClient(app)


def test_proxy_unauthorized_401_and_forbidden_403() -> None:
    client = _make_proxy_client()
    body = {"model": "mock-gpt", "messages": [{"role": "user", "content": "hi"}]}
    assert client.post("/v1/chat/completions", json=body).status_code == 401
    assert (
        client.post(
            "/v1/chat/completions",
            json=body,
            headers={"Authorization": "Bearer no-proxy-key"},
        ).status_code
        == 403
    )
    # Requesting detokenize=True without 'detokenize' permission -> 403
    assert (
        client.post(
            "/v1/chat/completions",
            json={**body, "detokenize": True},
            headers={"Authorization": "Bearer proxy-only-key"},
        ).status_code
        == 403
    )


def test_non_streaming_proxy_sanitizes_messages_tool_calls_and_response() -> None:
    captured_messages: list[dict[str, Any]] = []

    class CapturingProvider:
        async def chat_completion(
            self,
            *,
            model: str,
            messages: Sequence[dict[str, Any]],
            tools: Sequence[dict[str, Any]] | None = None,
        ) -> dict[str, Any]:
            captured_messages.extend(messages)
            return {
                "id": "chatcmpl-1",
                "object": "chat.completion",
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": f"Echo: {messages[0]['content']} | Leaked: 200000000009",
                        },
                        "finish_reason": "stop",
                    }
                ],
            }

        async def stream_chat_completion(
            self,
            *,
            model: str,
            messages: Sequence[dict[str, Any]],
            tools: Sequence[dict[str, Any]] | None = None,
        ) -> AsyncIterator[str]:
            yield ""

    client = _make_proxy_client(CapturingProvider())
    raw_pan = "ABCPK0000F"
    resp = client.post(
        "/v1/chat/completions",
        json={
            "model": "mock-gpt",
            "session_id": "s-proxy",
            "messages": [
                {
                    "role": "user",
                    "content": f"My PAN is {raw_pan}",
                    "tool_calls": [
                        {"id": "tc1", "function": {"name": "lookup", "arguments": raw_pan}}
                    ],
                }
            ],
        },
        headers={"Authorization": "Bearer proxy-only-key"},
    )
    assert resp.status_code == 200
    assert raw_pan not in captured_messages[0]["content"]
    assert raw_pan not in captured_messages[0]["tool_calls"][0]["function"]["arguments"]

    reply_text = resp.json()["choices"][0]["message"]["content"]
    assert raw_pan not in reply_text
    assert "200000000009" not in reply_text

    # Authorized detokenize=True restores the caller's token
    detok_resp = client.post(
        "/v1/chat/completions",
        json={
            "model": "mock-gpt",
            "session_id": "s-proxy",
            "detokenize": True,
            "messages": [{"role": "user", "content": f"My PAN is {raw_pan}"}],
        },
        headers={"Authorization": "Bearer proxy-detok-key"},
    )
    assert detok_resp.status_code == 200
    assert raw_pan in detok_resp.json()["choices"][0]["message"]["content"]


def test_sse_streaming_with_split_tokens_across_chunks() -> None:
    class SplitStreamProvider:
        async def chat_completion(
            self,
            *,
            model: str,
            messages: Sequence[dict[str, Any]],
            tools: Sequence[dict[str, Any]] | None = None,
        ) -> dict[str, Any]:
            return {}

        async def stream_chat_completion(
            self,
            *,
            model: str,
            messages: Sequence[dict[str, Any]],
            tools: Sequence[dict[str, Any]] | None = None,
        ) -> AsyncIterator[str]:
            # Echo sanitized prompt split mid-token across chunks
            text = str(messages[0]["content"])
            for i in range(0, len(text), 3):
                yield text[i : i + 3]

    client = _make_proxy_client(SplitStreamProvider())
    raw_pan = "ABCPK0000F"
    with client.stream(
        "POST",
        "/v1/chat/completions",
        json={
            "model": "mock-gpt",
            "stream": True,
            "detokenize": True,
            "session_id": "s-stream",
            "messages": [{"role": "user", "content": f"PAN {raw_pan} ok"}],
        },
        headers={"Authorization": "Bearer proxy-detok-key"},
    ) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
    assert raw_pan in body
    assert "data: [DONE]" in body


def test_stream_buffer_caps_unclosed_angle_bracket() -> None:
    buf = StreamTokenBuffer(max_buffer_chars=16)
    emitted = buf.feed("hello <" + ("A" * 30))
    # Safe prefix + excess beyond 16 chars flushed; remaining buffer capped at 16
    assert emitted.startswith("hello ")
    assert len(buf.flush()) == 16


def test_stream_buffer_token_split_across_three_plus_chunks() -> None:
    buf = StreamTokenBuffer(detokenize_fn=lambda tok: "ABCPK0000F" if tok == "<PAN_0123456789>" else None)
    out = []
    for chunk in ("Your PAN is <PA", "N_0123", "4567", "89> today."):
        out.append(buf.feed(chunk))
    out.append(buf.flush())
    assert "".join(out) == "Your PAN is ABCPK0000F today."


def test_stream_buffer_flush_with_unclosed_angle_bracket() -> None:
    buf = StreamTokenBuffer()
    assert buf.feed("prefix <PAN_123") == "prefix "
    assert buf.flush() == "<PAN_123"


def test_stream_buffer_normal_math_and_html_angle_brackets() -> None:
    buf = StreamTokenBuffer()
    text = "if a < b and c > d"
    out = buf.feed(text) + buf.flush()
    assert out == text


def test_circuit_breaker_and_retries() -> None:
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout_seconds=60.0)
    attempts = 0

    async def flaky() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise ConnectionError("transient")
        return "ok"

    # Retries succeed on 3rd attempt
    res = asyncio.run(
        retry_with_jitter(flaky, max_retries=2, base_delay_seconds=0.001, breaker=breaker)
    )
    assert res == "ok"
    assert breaker.state == "closed"

    # Exhaust failures to open the circuit breaker
    async def always_fail() -> str:
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        asyncio.run(
            retry_with_jitter(always_fail, max_retries=1, base_delay_seconds=0.001, breaker=breaker)
        )
    assert breaker.state == "open"

    with pytest.raises(CircuitOpenError):
        asyncio.run(retry_with_jitter(always_fail, breaker=breaker))
