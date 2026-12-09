"""Standalone zero-server SDK and OpenAI-compatible client wrapper."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from app.detection.pipeline import detect
from app.policy.engine import apply_policy
from app.policy.loader import load_default_policy
from app.policy.models import PolicyConfig
from indiapii_shield.vault import LocalAESVault

_TOKEN_RE = re.compile(r"<[A-Z_]+_[0-9a-f]{8}>")
_DEFAULT_VAULT = LocalAESVault()
_DEFAULT_SECRET = os.urandom(32)


class _StreamTokenBuffer:
    """Buffer streaming text chunks so split `<TYPE_xxxxxxxx>` tokens are restored cleanly."""

    def __init__(self, resolver: Any) -> None:
        self._resolver = resolver
        self._buf = ""

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        last_open = self._buf.rfind("<")
        last_close = self._buf.rfind(">")
        if last_open > last_close:
            emit = self._buf[:last_open]
            self._buf = self._buf[last_open:]
        else:
            emit = self._buf
            self._buf = ""
        return self._resolver(emit) if emit else ""

    def flush(self) -> str:
        if not self._buf:
            return ""
        out = self._resolver(self._buf)
        self._buf = ""
        return out


@dataclass(frozen=True)
class SanitizeResult:
    """Result of in-process PII sanitization."""

    text: str
    entity_counts: dict[str, int]
    action_counts: dict[str, int]
    tokens_created: int
    tokens: list[str]

    @property
    def entities(self) -> dict[str, int]:
        return self.entity_counts


def _resolve_policy(policy: dict[str, Any] | PolicyConfig | None) -> PolicyConfig:
    if policy is None:
        return load_default_policy()
    if isinstance(policy, PolicyConfig):
        return policy
    return PolicyConfig.model_validate(policy)


def sanitize(
    text: str,
    *,
    policy: dict[str, Any] | PolicyConfig | None = None,
    use_ner: bool = True,
    session_id: str = "default",
    vault: LocalAESVault | None = None,
) -> SanitizeResult:
    """Detect and sanitize Indian PII in-process without a running server."""
    cfg = _resolve_policy(policy)
    active_vault = vault or _DEFAULT_VAULT
    try:
        candidates = detect(text, use_ner=use_ner)
    except Exception:
        if use_ner:
            candidates = detect(text, use_ner=False)
        else:
            raise
    res = apply_policy(
        text,
        candidates,
        cfg,
        session_id=session_id,
        tenant_id="sdk",
        session_secret=_DEFAULT_SECRET,
        vault=active_vault,
    )
    return SanitizeResult(
        text=res.text,
        entity_counts=dict(res.entity_counts),
        action_counts=dict(res.action_counts),
        tokens_created=res.tokens_created,
        tokens=_TOKEN_RE.findall(res.text),
    )


def detokenize(
    text: str,
    *,
    session_id: str = "default",
    vault: LocalAESVault | None = None,
) -> str:
    """Restore reversible tokens in text using the local AES-256-GCM vault."""
    active_vault = vault or _DEFAULT_VAULT

    def _replace(match: re.Match[str]) -> str:
        tok = match.group(0)
        val = active_vault.get("sdk", session_id, tok)
        return val if val is not None else tok

    return _TOKEN_RE.sub(_replace, text)


class _CompletionsProxy:
    def __init__(self, shield: ShieldClient) -> None:
        self._shield = shield

    def create(self, **kwargs: Any) -> Any:
        return self._shield._chat_completions_create(**kwargs)


class _ChatProxy:
    def __init__(self, shield: ShieldClient) -> None:
        self.completions = _CompletionsProxy(shield)


class ShieldClient:
    """Wrap any OpenAI-compatible client (OpenAI, Groq, Ollama) with PII protection."""

    def __init__(
        self,
        client: Any = None,
        *,
        restore_tokens: bool = True,
        policy: dict[str, Any] | PolicyConfig | None = None,
        use_ner: bool = True,
        server_url: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self._client = client
        self._restore_tokens = restore_tokens
        self._policy = policy
        self._use_ner = use_ner
        self._server_url = server_url.rstrip("/") if server_url else None
        self._api_key = api_key
        self._vault = LocalAESVault()
        self.chat = _ChatProxy(self)

    def _sanitize_messages(self, messages: list[dict[str, Any]], session_id: str) -> list[dict[str, Any]]:
        sanitized: list[dict[str, Any]] = []
        for msg in messages:
            copied = dict(msg)
            content = copied.get("content")
            if isinstance(content, str):
                copied["content"] = sanitize(
                    content,
                    policy=self._policy,
                    use_ner=self._use_ner,
                    session_id=session_id,
                    vault=self._vault,
                ).text
            sanitized.append(copied)
        return sanitized

    def _chat_completions_create(self, **kwargs: Any) -> Any:
        session_id = str(kwargs.pop("session_id", "sdk-session"))
        if self._server_url is not None:
            import httpx

            headers = {"Authorization": f"Bearer {self._api_key or ''}"}
            resp = httpx.post(
                f"{self._server_url}/v1/chat/completions",
                headers=headers,
                json=kwargs,
                timeout=30.0,
            )
            resp.raise_for_status()
            return resp.json()

        if self._client is None:
            raise RuntimeError("ShieldClient requires either an upstream client or server_url")

        call_kwargs = dict(kwargs)
        if "messages" in call_kwargs and isinstance(call_kwargs["messages"], list):
            call_kwargs["messages"] = self._sanitize_messages(call_kwargs["messages"], session_id)

        response = self._client.chat.completions.create(**call_kwargs)
        if not self._restore_tokens:
            return response

        if call_kwargs.get("stream"):
            return self._wrap_stream(response, session_id)

        choices = getattr(response, "choices", None)
        if choices:
            for ch in choices:
                msg = getattr(ch, "message", None)
                if msg is not None and isinstance(getattr(msg, "content", None), str):
                    msg.content = detokenize(msg.content, session_id=session_id, vault=self._vault)
        return response

    def _wrap_stream(self, stream: Iterable[Any], session_id: str) -> Iterator[Any]:
        buf = _StreamTokenBuffer(lambda tok: detokenize(tok, session_id=session_id, vault=self._vault))
        for chunk in stream:
            choices = getattr(chunk, "choices", None)
            if choices:
                delta = getattr(choices[0], "delta", None)
                content = getattr(delta, "content", None) if delta is not None else None
                if isinstance(content, str):
                    delta.content = buf.feed(content)
            yield chunk
        tail = buf.flush()
        if tail:
            yield tail
