from __future__ import annotations

import hashlib
import hmac
from collections import Counter
from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.detection.models import Candidate
from app.policy.models import EntityPolicy, PolicyBlockedError, PolicyConfig, PolicyResult

if TYPE_CHECKING:
    from app.vault.base import Vault


def make_hmac_token(
    entity_type: str,
    value: str,
    session_secret: bytes,
    *,
    hex_chars: int = 8,
) -> str:
    """Derive a deterministic per-session ``<TYPE_xxxx>`` token using keyed HMAC-SHA256."""
    if not session_secret:
        raise ValueError("session_secret must be non-empty")
    mac = hmac.new(
        session_secret,
        f"{entity_type}:{value}".encode(),
        hashlib.sha256,
    ).hexdigest()[:hex_chars]
    return f"<{entity_type}_{mac}>"


def _mask_value(value: str, *, mask_char: str, keep_last: int) -> str:
    if keep_last > 0 and len(value) > keep_last:
        return (mask_char * (len(value) - keep_last)) + value[-keep_last:]
    return mask_char * max(4, min(len(value), 8))


def apply_policy(
    text: str,
    candidates: Sequence[Candidate],
    policy: PolicyConfig,
    *,
    session_id: str = "default",
    tenant_id: str = "default",
    session_secret: bytes = b"",
    vault: Vault | None = None,
) -> PolicyResult:
    """Apply policy actions to detected spans right-to-left without leaking original values."""
    applicable: list[tuple[Candidate, EntityPolicy]] = []
    blocked_counts: Counter[str] = Counter()

    for cand in candidates:
        rule = policy.entities.get(cand.entity_type, EntityPolicy(action=policy.default_action))
        if cand.confidence < rule.min_confidence:
            continue
        if rule.action == "block":
            blocked_counts[cand.entity_type] += 1
        applicable.append((cand, rule))

    if blocked_counts:
        raise PolicyBlockedError(dict(blocked_counts))

    entity_counts: Counter[str] = Counter()
    action_counts: Counter[str] = Counter()
    tokens_created = 0
    out_text = text

    # Replace right-to-left so earlier character offsets remain valid.
    for cand, rule in sorted(applicable, key=lambda item: item[0].start, reverse=True):
        entity_counts[cand.entity_type] += 1
        action_counts[rule.action] += 1

        if rule.action == "allow":
            continue

        raw_value = text[cand.start : cand.end]
        if rule.action == "redact":
            replacement = f"[REDACTED:{cand.entity_type}]"
        elif rule.action == "mask":
            replacement = _mask_value(
                raw_value,
                mask_char=rule.mask_char,
                keep_last=rule.keep_last,
            )
        elif rule.action == "tokenize":
            replacement = make_hmac_token(cand.entity_type, raw_value, session_secret)
            if vault is not None:
                vault.store(session_id, replacement, raw_value, tenant_id=tenant_id)
            tokens_created += 1
        else:
            raise ValueError(f"Unsupported policy action: {rule.action}")

        out_text = out_text[: cand.start] + replacement + out_text[cand.end :]

    return PolicyResult(
        text=out_text,
        entity_counts=dict(entity_counts),
        action_counts=dict(action_counts),
        tokens_created=tokens_created,
    )
