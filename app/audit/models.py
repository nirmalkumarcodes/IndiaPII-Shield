from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AuditEvent:
    """Tamper-evident, zero-PII audit log record (never stores values or tokens)."""

    seq: int
    created_at: str
    event: str
    session_id: str
    role: str
    success: bool
    tenant_id: str = "default"
    policy_version: int = 1
    doc_id: str | None = None
    entity_counts: dict[str, int] = field(default_factory=dict)
    prev_hash: str = ""
    event_hash: str = ""


@dataclass(frozen=True)
class AuditCheckpoint:
    """Persisted chain-head checkpoint used to detect tail truncation."""

    seq: int
    event_hash: str


@dataclass(frozen=True)
class ChainVerificationResult:
    """Outcome of verifying an audit event hash chain."""

    valid: bool
    total_events: int
    first_invalid_seq: int | None = None
    error: str | None = None
