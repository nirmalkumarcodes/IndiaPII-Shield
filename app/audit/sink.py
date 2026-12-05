from __future__ import annotations

from app.audit.store import AuditStore


class HashChainedAuditSink:
    """AuditSink implementation that appends zero-PII events to an AuditStore."""

    def __init__(self, store: AuditStore) -> None:
        self._store = store

    def log(self, event: str, session_id: str, role: str, success: bool) -> None:
        """Append a vault operation event; raises on store failure (fail closed)."""
        self._store.append(
            event=event,
            session_id=session_id,
            role=role,
            success=success,
        )
