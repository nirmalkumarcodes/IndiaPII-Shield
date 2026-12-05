from __future__ import annotations

import base64
import os
from typing import Protocol

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


class KeyProvider(Protocol):
    """Key encryption key (KEK) provider for envelope encryption."""

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(<redacted>)"

    def get_kek(self, kek_id: str) -> bytes:
        """Return the raw KEK bytes for the given key ID."""
        ...

    def wrap_dek(self, dek: bytes, kek_id: str) -> bytes:
        """Wrap a data encryption key (DEK) with the KEK identified by kek_id."""
        ...

    def unwrap_dek(self, wrapped_dek: bytes, kek_id: str) -> bytes:
        """Unwrap a DEK using the KEK identified by kek_id."""
        ...


class LocalKeyProvider:
    """Local KEK provider deriving keys from VAULT_MASTER_KEY via HKDF.

    The master key is expected as a base64-encoded 32-byte value in the
    VAULT_MASTER_KEY environment variable. Per-key KEKs are derived using
    HKDF-SHA256 with the kek_id as the info parameter.
    """

    _MASTER_KEY_ENV = "VAULT_MASTER_KEY"
    _KEK_LENGTH = 32

    def __init__(self) -> None:
        master_b64 = os.environ.get(self._MASTER_KEY_ENV)
        if not master_b64:
            raise RuntimeError(f"{self._MASTER_KEY_ENV} environment variable not set")
        try:
            self._master_key = base64.b64decode(master_b64)
        except Exception as exc:
            raise RuntimeError(f"Invalid {self._MASTER_KEY_ENV}: not valid base64") from exc
        if len(self._master_key) != self._KEK_LENGTH:
            raise RuntimeError(
                f"{self._MASTER_KEY_ENV} must decode to exactly {self._KEK_LENGTH} bytes "
                f"(got {len(self._master_key)})"
            )

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(<redacted>)"

    def get_kek(self, kek_id: str) -> bytes:
        """Derive a KEK from the master key using HKDF with kek_id as info."""
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=self._KEK_LENGTH,
            salt=None,
            info=kek_id.encode(),
        )
        return hkdf.derive(self._master_key)

    def wrap_dek(self, dek: bytes, kek_id: str) -> bytes:
        """Wrap DEK using AES-256-GCM with a random nonce (KEK as key)."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        kek = self.get_kek(kek_id)
        aesgcm = AESGCM(kek)
        nonce = os.urandom(12)
        ciphertext = aesgcm.encrypt(nonce, dek, kek_id.encode())
        return nonce + ciphertext

    def unwrap_dek(self, wrapped_dek: bytes, kek_id: str) -> bytes:
        """Unwrap DEK using AES-256-GCM (KEK as key)."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if len(wrapped_dek) < 12 + 16:
            raise ValueError("Wrapped DEK too short")
        kek = self.get_kek(kek_id)
        aesgcm = AESGCM(kek)
        nonce = wrapped_dek[:12]
        ciphertext = wrapped_dek[12:]
        return aesgcm.decrypt(nonce, ciphertext, kek_id.encode())
