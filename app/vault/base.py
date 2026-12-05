from __future__ import annotations

import os
from typing import Protocol, runtime_checkable


@runtime_checkable
class Vault(Protocol):
    """Tenant- and session-scoped reversible token store."""

    def store(
        self,
        session_id: str,
        token: str,
        value: str,
        *,
        tenant_id: str = "default",
    ) -> None:
        """Persist a token -> original value mapping for a session."""
        ...

    def resolve(
        self,
        session_id: str,
        token: str,
        *,
        tenant_id: str = "default",
    ) -> str | None:
        """Look up the original value for a token within a session."""
        ...

    def delete_session(self, session_id: str, *, tenant_id: str = "default") -> None:
        """Remove all stored mappings for a session."""
        ...

    def get_token_hmac_key(self, session_id: str, *, tenant_id: str = "default") -> bytes:
        """Return the per-session 32-byte HMAC key derived from the session DEK."""
        ...


@runtime_checkable
class RotatableVault(Vault, Protocol):
    """Vault extension supporting KEK rotation by re-wrapping session DEKs."""

    def rotate_kek(self, new_kek_id: str) -> int:
        """Re-wrap all session DEKs with ``new_kek_id`` and return rotated session count."""
        ...


class InMemoryVault:
    """In-memory Vault implementation for unit tests and local development."""

    def __init__(self) -> None:
        self._store: dict[tuple[str, str], dict[str, str]] = {}
        self._hmac_keys: dict[tuple[str, str], bytes] = {}

    def get_token_hmac_key(self, session_id: str, *, tenant_id: str = "default") -> bytes:
        scope = (tenant_id, session_id)
        key = self._hmac_keys.get(scope)
        if key is None:
            key = os.urandom(32)
            self._hmac_keys[scope] = key
        return key

    def store(
        self,
        session_id: str,
        token: str,
        value: str,
        *,
        tenant_id: str = "default",
    ) -> None:
        bucket = self._store.setdefault((tenant_id, session_id), {})
        bucket[token] = value

    def resolve(
        self,
        session_id: str,
        token: str,
        *,
        tenant_id: str = "default",
    ) -> str | None:
        bucket = self._store.get((tenant_id, session_id))
        if bucket is None:
            return None
        return bucket.get(token)

    def delete_session(self, session_id: str, *, tenant_id: str = "default") -> None:
        scope = (tenant_id, session_id)
        self._store.pop(scope, None)
        self._hmac_keys.pop(scope, None)
