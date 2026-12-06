from __future__ import annotations

import json
from collections.abc import AsyncIterator, Sequence
from typing import Any, Protocol

import httpx


class Provider(Protocol):
    """Upstream OpenAI-compatible chat completion provider."""

    async def chat_completion(
        self,
        *,
        model: str,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> dict[str, Any]: ...

    def stream_chat_completion(
        self,
        *,
        model: str,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> AsyncIterator[str]: ...


class MockProvider:
    """Deterministic local provider used when LLM_PROVIDER=mock."""

    async def chat_completion(
        self,
        *,
        model: str,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        last_content = str(messages[-1].get("content", "")) if messages else ""
        return {
            "id": "chatcmpl-mock-001",
            "object": "chat.completion",
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": f"Mock response: {last_content}",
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
        last_content = str(messages[-1].get("content", "")) if messages else ""
        reply = f"Mock stream: {last_content}"
        step = max(1, len(reply) // 4)
        for idx in range(0, len(reply), step):
            yield reply[idx : idx + step]


class OpenAICompatibleProvider:
    """Async httpx adapter for OpenAI-compatible /v1/chat/completions endpoints."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._client = client

    async def chat_completion(
        self,
        *,
        model: str,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"model": model, "messages": list(messages), "stream": False}
        if tools is not None:
            payload["tools"] = list(tools)
        headers = {"Authorization": f"Bearer {self._api_key}"}

        if self._client is not None:
            resp = await self._client.post(
                f"{self._base_url}/v1/chat/completions",
                json=payload,
                headers=headers,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            return dict(resp.json())

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/v1/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            return dict(resp.json())

    async def stream_chat_completion(
        self,
        *,
        model: str,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> AsyncIterator[str]:
        payload: dict[str, Any] = {"model": model, "messages": list(messages), "stream": True}
        if tools is not None:
            payload["tools"] = list(tools)
        headers = {"Authorization": f"Bearer {self._api_key}"}

        async with (
            httpx.AsyncClient(timeout=self._timeout) as client,
            client.stream(
                "POST",
                f"{self._base_url}/v1/chat/completions",
                json=payload,
                headers=headers,
            ) as resp,
        ):
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                delta = chunk.get("choices", [{}])[0].get("delta", {})
                if "content" in delta and delta["content"]:
                    yield str(delta["content"])
