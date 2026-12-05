from __future__ import annotations

from typing import Protocol


class Vault(Protocol):
    """Session-scoped reversible token store."""

    def store(self, session_id: str, token: str, value: str) -> None:
        """Persist a token -> original value mapping for a session."""
        ...

    def resolve(self, session_id: str, token: str) -> str | None:
        """Look up the original value for a token within a session."""
        ...

    def delete_session(self, session_id: str) -> None:
        """Remove all stored mappings for a session."""
        ...

    def rotate_kek(self, new_kek_id: str) -> int:
        """Rotate KEK by re-wrapping all session DEKs."""
        ...


class InMemoryVault:
    """In-memory Vault implementation for unit tests and local development."""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, str]] = {}

    def store(self, session_id: str, token: str, value: str) -> None:
        bucket = self._store.setdefault(session_id, {})
        bucket[token] = value

    def resolve(self, session_id: str, token: str) -> str | None:
        bucket = self._store.get(session_id)
        if bucket is None:
            return None
        return bucket.get(token)

    def delete_session(self, session_id: str) -> None:
        self._store.pop(session_id, None)

    def rotate_kek(self, new_kek_id: str) -> int:
        raise NotImplementedError("InMemoryVault does not support KEK rotation")
