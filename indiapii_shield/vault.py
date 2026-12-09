"""In-process AES-256-GCM token vault with TTL cleanup (zero external dependencies)."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


@dataclass
class _Entry:
    nonce: bytes
    ciphertext: bytes
    expires_at: float


class LocalAESVault:
    """Ephemeral per-instance AES-256-GCM vault implementing the Vault protocol."""

    def __init__(self, *, default_ttl_seconds: int = 3600) -> None:
        self._key = AESGCM.generate_key(bit_length=256)
        self._aes = AESGCM(self._key)
        self._default_ttl = default_ttl_seconds
        self._store: dict[tuple[str, str, str], _Entry] = {}

    def _purge_expired(self) -> None:
        now = time.monotonic()
        expired = [k for k, v in self._store.items() if v.expires_at <= now]
        for k in expired:
            del self._store[k]

    def put(
        self,
        tenant_id: str,
        session_id: str,
        token: str,
        value: str,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        self._purge_expired()
        nonce = os.urandom(12)
        aad = f"{tenant_id}:{session_id}:{token}".encode("utf-8")
        ct = self._aes.encrypt(nonce, value.encode("utf-8"), aad)
        ttl = ttl_seconds if ttl_seconds is not None else self._default_ttl
        self._store[(tenant_id, session_id, token)] = _Entry(
            nonce=nonce,
            ciphertext=ct,
            expires_at=time.monotonic() + max(1, ttl),
        )

    def store(
        self,
        session_id: str,
        token: str,
        value: str,
        *,
        tenant_id: str = "sdk",
        ttl_seconds: int | None = None,
    ) -> None:
        self.put(tenant_id, session_id, token, value, ttl_seconds=ttl_seconds)

    def retrieve(
        self,
        session_id: str,
        token: str,
        *,
        tenant_id: str = "sdk",
    ) -> str | None:
        return self.get(tenant_id, session_id, token)

    def get(self, tenant_id: str, session_id: str, token: str) -> str | None:
        self._purge_expired()
        entry = self._store.get((tenant_id, session_id, token))
        if entry is None:
            return None
        aad = f"{tenant_id}:{session_id}:{token}".encode("utf-8")
        pt = self._aes.decrypt(entry.nonce, entry.ciphertext, aad)
        return pt.decode("utf-8")
