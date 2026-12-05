from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from app.audit.models import AuditCheckpoint, AuditEvent, ChainVerificationResult

GENESIS_HASH = "0" * 64


def canonical_payload(
    *,
    seq: int,
    created_at: str,
    event: str,
    session_id: str,
    role: str,
    success: bool,
    tenant_id: str = "default",
    policy_version: int = 1,
    doc_id: str | None = None,
    entity_counts: Mapping[str, int],
) -> str:
    """Serialize audit event fields into deterministic canonical JSON."""
    payload = {
        "seq": seq,
        "created_at": created_at,
        "event": event,
        "session_id": session_id,
        "role": role,
        "success": success,
        "tenant_id": tenant_id,
        "policy_version": policy_version,
        "doc_id": doc_id,
        "entity_counts": {k: int(v) for k, v in sorted(entity_counts.items())},
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_event_hash(hmac_key: bytes, prev_hash: str, payload_json: str) -> str:
    """Compute keyed HMAC-SHA256 over ``prev_hash|canonical_json``."""
    if not hmac_key:
        raise ValueError("hmac_key must be non-empty")
    message = f"{prev_hash}|{payload_json}".encode()
    return hmac.new(hmac_key, message, hashlib.sha256).hexdigest()


def write_checkpoint(path: Path, event: AuditEvent) -> None:
    """Persist the latest verified chain head to a checkpoint file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"seq": event.seq, "event_hash": event.event_hash}),
        encoding="utf-8",
    )


def read_checkpoint(path: Path) -> AuditCheckpoint:
    """Read a persisted chain-head checkpoint file."""
    obj = json.loads(path.read_text(encoding="utf-8"))
    return AuditCheckpoint(seq=int(obj["seq"]), event_hash=str(obj["event_hash"]))


def verify_chain(
    events: Sequence[AuditEvent],
    hmac_key: bytes,
    *,
    checkpoint: AuditCheckpoint | None = None,
) -> ChainVerificationResult:
    """Verify sequence continuity, prev_hash linkage, keyed HMAC, and optional checkpoint."""
    if not hmac_key:
        return ChainVerificationResult(
            valid=False,
            total_events=len(events),
            first_invalid_seq=None,
            error="AUDIT_HMAC_KEY is empty",
        )

    expected_prev = GENESIS_HASH
    for expected_seq, ev in enumerate(events, start=1):
        if ev.seq != expected_seq:
            return ChainVerificationResult(
                valid=False,
                total_events=len(events),
                first_invalid_seq=expected_seq,
                error=f"Sequence gap or reorder at expected seq={expected_seq} (got {ev.seq})",
            )
        if not hmac.compare_digest(ev.prev_hash, expected_prev):
            return ChainVerificationResult(
                valid=False,
                total_events=len(events),
                first_invalid_seq=ev.seq,
                error=f"prev_hash mismatch at seq={ev.seq}",
            )
        payload = canonical_payload(
            seq=ev.seq,
            created_at=ev.created_at,
            event=ev.event,
            session_id=ev.session_id,
            role=ev.role,
            success=ev.success,
            tenant_id=ev.tenant_id,
            policy_version=ev.policy_version,
            doc_id=ev.doc_id,
            entity_counts=ev.entity_counts,
        )
        expected_hash = compute_event_hash(hmac_key, ev.prev_hash, payload)
        if not hmac.compare_digest(ev.event_hash, expected_hash):
            return ChainVerificationResult(
                valid=False,
                total_events=len(events),
                first_invalid_seq=ev.seq,
                error=f"HMAC mismatch at seq={ev.seq}",
            )
        expected_prev = ev.event_hash

    if checkpoint is not None and checkpoint.seq > 0:
        if len(events) < checkpoint.seq:
            return ChainVerificationResult(
                valid=False,
                total_events=len(events),
                first_invalid_seq=len(events) + 1,
                error=f"Chain truncated before checkpoint seq={checkpoint.seq}",
            )
        cp_event = events[checkpoint.seq - 1]
        if not hmac.compare_digest(cp_event.event_hash, checkpoint.event_hash):
            return ChainVerificationResult(
                valid=False,
                total_events=len(events),
                first_invalid_seq=checkpoint.seq,
                error=f"Checkpoint hash mismatch at seq={checkpoint.seq}",
            )

    return ChainVerificationResult(valid=True, total_events=len(events))
