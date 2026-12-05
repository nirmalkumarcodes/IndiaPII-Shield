from __future__ import annotations

import json
import threading
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy import BigInteger, Boolean, Column, Integer, MetaData, Table, Text, select, text
from sqlalchemy.engine import Engine

from app.audit.chain import GENESIS_HASH, canonical_payload, compute_event_hash, write_checkpoint
from app.audit.models import AuditEvent

_AUDIT_ADVISORY_LOCK_ID = 739104281

audit_metadata = MetaData()

audit_events_table = Table(
    "audit_events",
    audit_metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("seq", BigInteger, nullable=False, unique=True),
    Column("created_at", Text, nullable=False),
    Column("event", Text, nullable=False),
    Column("session_id", Text, nullable=False),
    Column("role", Text, nullable=False),
    Column("success", Boolean, nullable=False),
    Column("tenant_id", Text, nullable=False, default="default"),
    Column("policy_version", Integer, nullable=False, default=1),
    Column("doc_id", Text, nullable=True),
    Column("entity_counts", Text, nullable=False),
    Column("prev_hash", Text, nullable=False),
    Column("event_hash", Text, nullable=False),
)


class AuditStore(Protocol):
    """Append-only audit store interface."""

    def append(
        self,
        *,
        event: str,
        session_id: str,
        role: str,
        success: bool,
        tenant_id: str = "default",
        policy_version: int = 1,
        doc_id: str | None = None,
        entity_counts: Mapping[str, int] | None = None,
    ) -> AuditEvent:
        """Append a new hash-chained event and return it."""
        ...

    def fetch_all(self) -> list[AuditEvent]:
        """Return all audit events ordered by ``seq`` ascending."""
        ...


class InMemoryAuditStore:
    """Thread-safe in-memory hash-chained audit store for unit and concurrency tests."""

    def __init__(self, hmac_key: bytes, *, checkpoint_path: Path | None = None) -> None:
        if not hmac_key:
            raise ValueError("hmac_key must be non-empty")
        self._hmac_key = hmac_key
        self._checkpoint_path = checkpoint_path
        self._lock = threading.Lock()
        self._events: list[AuditEvent] = []

    def append(
        self,
        *,
        event: str,
        session_id: str,
        role: str,
        success: bool,
        tenant_id: str = "default",
        policy_version: int = 1,
        doc_id: str | None = None,
        entity_counts: Mapping[str, int] | None = None,
    ) -> AuditEvent:
        counts = dict(entity_counts or {})
        with self._lock:
            seq = len(self._events) + 1
            prev_hash = self._events[-1].event_hash if self._events else GENESIS_HASH
            created_at = datetime.now(UTC).isoformat()
            payload = canonical_payload(
                seq=seq,
                created_at=created_at,
                event=event,
                session_id=session_id,
                role=role,
                success=success,
                tenant_id=tenant_id,
                policy_version=policy_version,
                doc_id=doc_id,
                entity_counts=counts,
            )
            event_hash = compute_event_hash(self._hmac_key, prev_hash, payload)
            record = AuditEvent(
                seq=seq,
                created_at=created_at,
                event=event,
                session_id=session_id,
                role=role,
                success=success,
                tenant_id=tenant_id,
                policy_version=policy_version,
                doc_id=doc_id,
                entity_counts=counts,
                prev_hash=prev_hash,
                event_hash=event_hash,
            )
            self._events.append(record)
            if self._checkpoint_path is not None:
                write_checkpoint(self._checkpoint_path, record)
            return record

    def fetch_all(self) -> list[AuditEvent]:
        with self._lock:
            return list(self._events)


class PostgresAuditStore:
    """Transaction-safe PostgreSQL audit store using pg_advisory_xact_lock."""

    def __init__(
        self,
        engine: Engine,
        hmac_key: bytes,
        *,
        checkpoint_path: Path | None = None,
    ) -> None:
        if not hmac_key:
            raise ValueError("hmac_key must be non-empty")
        self._engine = engine
        self._hmac_key = hmac_key
        self._checkpoint_path = checkpoint_path

    def append(
        self,
        *,
        event: str,
        session_id: str,
        role: str,
        success: bool,
        tenant_id: str = "default",
        policy_version: int = 1,
        doc_id: str | None = None,
        entity_counts: Mapping[str, int] | None = None,
    ) -> AuditEvent:
        counts = dict(entity_counts or {})
        created_at = datetime.now(UTC).isoformat()

        with self._engine.begin() as conn:
            # Advisory lock serializes concurrent writers even when audit_events is empty.
            conn.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"),
                {"lock_id": _AUDIT_ADVISORY_LOCK_ID},
            )
            tail = conn.execute(
                select(audit_events_table.c.seq, audit_events_table.c.event_hash)
                .order_by(audit_events_table.c.seq.desc())
                .limit(1)
            ).first()
            seq = (int(tail[0]) + 1) if tail is not None else 1
            prev_hash = str(tail[1]) if tail is not None else GENESIS_HASH

            payload = canonical_payload(
                seq=seq,
                created_at=created_at,
                event=event,
                session_id=session_id,
                role=role,
                success=success,
                tenant_id=tenant_id,
                policy_version=policy_version,
                doc_id=doc_id,
                entity_counts=counts,
            )
            event_hash = compute_event_hash(self._hmac_key, prev_hash, payload)

            conn.execute(
                audit_events_table.insert().values(
                    seq=seq,
                    created_at=created_at,
                    event=event,
                    session_id=session_id,
                    role=role,
                    success=success,
                    tenant_id=tenant_id,
                    policy_version=policy_version,
                    doc_id=doc_id,
                    entity_counts=json.dumps(counts, sort_keys=True, separators=(",", ":")),
                    prev_hash=prev_hash,
                    event_hash=event_hash,
                )
            )

        record = AuditEvent(
            seq=seq,
            created_at=created_at,
            event=event,
            session_id=session_id,
            role=role,
            success=success,
            tenant_id=tenant_id,
            policy_version=policy_version,
            doc_id=doc_id,
            entity_counts=counts,
            prev_hash=prev_hash,
            event_hash=event_hash,
        )
        if self._checkpoint_path is not None:
            write_checkpoint(self._checkpoint_path, record)
        return record

    def fetch_all(self) -> list[AuditEvent]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                select(
                    audit_events_table.c.seq,
                    audit_events_table.c.created_at,
                    audit_events_table.c.event,
                    audit_events_table.c.session_id,
                    audit_events_table.c.role,
                    audit_events_table.c.success,
                    audit_events_table.c.tenant_id,
                    audit_events_table.c.policy_version,
                    audit_events_table.c.doc_id,
                    audit_events_table.c.entity_counts,
                    audit_events_table.c.prev_hash,
                    audit_events_table.c.event_hash,
                ).order_by(audit_events_table.c.seq.asc())
            ).all()

        return [
            AuditEvent(
                seq=int(r[0]),
                created_at=str(r[1]),
                event=str(r[2]),
                session_id=str(r[3]),
                role=str(r[4]),
                success=bool(r[5]),
                tenant_id=str(r[6]),
                policy_version=int(r[7]),
                doc_id=str(r[8]) if r[8] is not None else None,
                entity_counts=dict(json.loads(str(r[9]))),
                prev_hash=str(r[10]),
                event_hash=str(r[11]),
            )
            for r in rows
        ]
