from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.api.auth import require_permission
from app.policy.models import PolicyBlockedError, PolicyConfig
from app.proxy.providers import Provider
from app.proxy.resilience import CircuitBreaker, CircuitOpenError, retry_with_jitter
from app.proxy.service import detokenize_text, sanitize_messages, sanitize_text_for_proxy
from app.proxy.stream_buffer import StreamTokenBuffer
from app.vault.base import Vault

router = APIRouter(prefix="/v1", tags=["proxy"])


class ChatCompletionRequest(BaseModel):
    """OpenAI-compatible chat completion request (tenant_id derived from API key)."""

    model: str = "mock-gpt"
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]] | None = None
    stream: bool = False
    session_id: str = Field(default="default")
    detokenize: bool = False


@router.post("/chat/completions")
async def chat_completions(
    payload: ChatCompletionRequest,
    request: Request,
) -> Any:
    """Sanitize prompt, proxy to LLM provider, scan response, and optionally detokenize."""
    auth = require_permission("proxy")(request)
    if payload.detokenize and "detokenize" not in auth.permissions:
        raise HTTPException(status_code=403, detail="Permission 'detokenize' required")

    policy: PolicyConfig = request.app.state.policy
    vault: Vault = request.app.state.vault
    provider: Provider = request.app.state.llm_provider
    breaker: CircuitBreaker = request.app.state.proxy_circuit_breaker
    semaphore: asyncio.Semaphore = request.app.state.proxy_semaphore

    try:
        safe_messages = await run_in_threadpool(
            sanitize_messages,
            payload.messages,
            policy=policy,
            tenant_id=auth.tenant_id,
            session_id=payload.session_id,
            vault=vault,
        )
    except PolicyBlockedError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.stream:
        if not breaker.allow_request():
            raise HTTPException(status_code=503, detail="Upstream provider circuit open")

        def _detok(tok: str) -> str | None:
            return vault.resolve(payload.session_id, tok, tenant_id=auth.tenant_id)

        buf = StreamTokenBuffer(detokenize_fn=_detok if payload.detokenize else None)

        async def _sse_generator() -> AsyncIterator[str]:
            try:
                async with semaphore:
                    async for raw_chunk in provider.stream_chat_completion(
                        model=payload.model,
                        messages=safe_messages,
                        tools=payload.tools,
                    ):
                        emitted = buf.feed(raw_chunk)
                        if emitted:
                            if payload.detokenize:
                                safe_out = emitted
                            else:
                                safe_out = await run_in_threadpool(
                                    sanitize_text_for_proxy,
                                    emitted,
                                    policy=policy,
                                    tenant_id=auth.tenant_id,
                                    session_id=payload.session_id,
                                    vault=vault,
                                )
                            sse_obj = {
                                "object": "chat.completion.chunk",
                                "model": payload.model,
                                "choices": [{"index": 0, "delta": {"content": safe_out}}],
                            }
                            yield f"data: {json.dumps(sse_obj)}\n\n"
                tail = buf.flush()
                if tail:
                    sse_obj = {
                        "object": "chat.completion.chunk",
                        "model": payload.model,
                        "choices": [{"index": 0, "delta": {"content": tail}}],
                    }
                    yield f"data: {json.dumps(sse_obj)}\n\n"
                breaker.record_success()
                yield "data: [DONE]\n\n"
            except Exception:
                breaker.record_failure()
                yield "data: [DONE]\n\n"

        return StreamingResponse(_sse_generator(), media_type="text/event-stream")

    try:
        upstream = await retry_with_jitter(
            lambda: provider.chat_completion(
                model=payload.model,
                messages=safe_messages,
                tools=payload.tools,
            ),
            breaker=breaker,
            semaphore=semaphore,
        )
    except CircuitOpenError as exc:
        raise HTTPException(status_code=503, detail="Upstream provider circuit open") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Upstream provider error") from exc

    # Scan upstream response for leaked PII, then optionally detokenize for authorized callers.
    choices = upstream.get("choices", [])
    for choice in choices:
        msg = choice.get("message")
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            scanned = await run_in_threadpool(
                sanitize_text_for_proxy,
                msg["content"],
                policy=policy,
                tenant_id=auth.tenant_id,
                session_id=payload.session_id,
                vault=vault,
            )
            if payload.detokenize:
                scanned = await run_in_threadpool(
                    detokenize_text,
                    scanned,
                    tenant_id=auth.tenant_id,
                    session_id=payload.session_id,
                    vault=vault,
                )
            msg["content"] = scanned

    return upstream
