from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.detection.pipeline import detect
from app.policy.engine import apply_policy
from app.policy.models import PolicyConfig
from app.vault.base import Vault

_TOKEN_RE = re.compile(r"<[A-Z0-9_]+_[0-9a-fA-F]{6,}(?:_\d+)?>")


def sanitize_text_for_proxy(
    text: str,
    *,
    policy: PolicyConfig,
    tenant_id: str,
    session_id: str,
    vault: Vault,
) -> str:
    """Detect and sanitize PII in a single string using the tenant's policy and vault."""
    if not text:
        return text
    candidates = detect(text, use_ner=False)
    if not candidates:
        return text
    secret = vault.get_token_hmac_key(session_id, tenant_id=tenant_id)
    res = apply_policy(
        text,
        candidates,
        policy,
        session_id=session_id,
        tenant_id=tenant_id,
        session_secret=secret,
        vault=vault,
    )
    return res.text


def sanitize_messages(
    messages: Sequence[dict[str, Any]],
    *,
    policy: PolicyConfig,
    tenant_id: str,
    session_id: str,
    vault: Vault,
) -> list[dict[str, Any]]:
    """Sanitize message content and tool_calls[*].function.arguments."""
    sanitized: list[dict[str, Any]] = []
    for msg in messages:
        copy_msg = dict(msg)
        content = copy_msg.get("content")
        if isinstance(content, str):
            copy_msg["content"] = sanitize_text_for_proxy(
                content,
                policy=policy,
                tenant_id=tenant_id,
                session_id=session_id,
                vault=vault,
            )

        tool_calls = copy_msg.get("tool_calls")
        if isinstance(tool_calls, list):
            new_calls: list[dict[str, Any]] = []
            for tc in tool_calls:
                tc_copy = dict(tc)
                fn = tc_copy.get("function")
                if isinstance(fn, dict):
                    fn_copy = dict(fn)
                    args = fn_copy.get("arguments")
                    if isinstance(args, str):
                        fn_copy["arguments"] = sanitize_text_for_proxy(
                            args,
                            policy=policy,
                            tenant_id=tenant_id,
                            session_id=session_id,
                            vault=vault,
                        )
                    tc_copy["function"] = fn_copy
                new_calls.append(tc_copy)
            copy_msg["tool_calls"] = new_calls

        sanitized.append(copy_msg)
    return sanitized


def detokenize_text(
    text: str,
    *,
    tenant_id: str,
    session_id: str,
    vault: Vault,
) -> str:
    """Replace ``<TYPE_xxxx>`` tokens in text with their stored values for authorized callers."""

    def _repl(match: re.Match[str]) -> str:
        tok = match.group(0)
        resolved = vault.resolve(session_id, tok, tenant_id=tenant_id)
        return resolved if resolved is not None else tok

    return _TOKEN_RE.sub(_repl, text)
