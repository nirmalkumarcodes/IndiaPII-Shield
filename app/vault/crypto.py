from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass, field

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_KEY_LENGTH = 32
_NONCE_LENGTH = 12


class VaultIntegrityError(Exception):
    """Raised when AES-GCM authentication fails (tampering, wrong AAD, or wrong key)."""


@dataclass(frozen=True)
class DerivedKeys:
    """Encryption and token-HMAC keys derived from a DEK."""

    enc_key: bytes = field(repr=False)
    token_hmac_key: bytes = field(repr=False)


def generate_dek() -> bytes:
    """Generate a random 32-byte data encryption key."""
    return os.urandom(_KEY_LENGTH)


def derive_keys(dek: bytes) -> DerivedKeys:
    """Derive separate encryption and token-HMAC keys from a DEK via HKDF."""
    if len(dek) != _KEY_LENGTH:
        raise ValueError(f"DEK must be {_KEY_LENGTH} bytes")
    hkdf_enc = HKDF(
        algorithm=hashes.SHA256(),
        length=_KEY_LENGTH,
        salt=None,
        info=b"vault-enc",
    )
    hkdf_hmac = HKDF(
        algorithm=hashes.SHA256(),
        length=_KEY_LENGTH,
        salt=None,
        info=b"vault-token-hmac",
    )
    return DerivedKeys(
        enc_key=hkdf_enc.derive(dek),
        token_hmac_key=hkdf_hmac.derive(dek),
    )


def build_aad(tenant_id: str, session_id: str, token: str) -> bytes:
    """Build canonical v1 AAD from tenant_id, session_id, and token (never stored)."""
    return f"v1|{tenant_id}|{session_id}|{token}".encode()


def encrypt(enc_key: bytes, plaintext: bytes, aad: bytes) -> tuple[bytes, bytes]:
    """Encrypt plaintext with AES-256-GCM using a fresh random 12-byte nonce."""
    if len(enc_key) != _KEY_LENGTH:
        raise ValueError(f"enc_key must be {_KEY_LENGTH} bytes")
    nonce = os.urandom(_NONCE_LENGTH)
    ciphertext = AESGCM(enc_key).encrypt(nonce, plaintext, aad)
    return nonce, ciphertext


def decrypt(enc_key: bytes, ciphertext: bytes, nonce: bytes, aad: bytes) -> bytes:
    """Decrypt ciphertext with AES-256-GCM after validating key and nonce lengths."""
    if len(enc_key) != _KEY_LENGTH:
        raise ValueError(f"enc_key must be {_KEY_LENGTH} bytes")
    if len(nonce) != _NONCE_LENGTH:
        raise ValueError(f"nonce must be {_NONCE_LENGTH} bytes")
    return AESGCM(enc_key).decrypt(nonce, ciphertext, aad)


def hmac_token(token_hmac_key: bytes, token: str) -> str:
    """Compute HMAC-SHA256 of a token for verification."""
    return hmac.new(token_hmac_key, token.encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class VaultEntry:
    """Encrypted vault entry stored in Redis (AAD is never stored)."""

    token: str
    nonce: str
    ciphertext: str
    created_at: float
    ttl_seconds: int | None
    wrapped_dek_ref: str = ""

    def to_json(self) -> str:
        return json.dumps(
            {
                "token": self.token,
                "nonce": self.nonce,
                "ciphertext": self.ciphertext,
                "created_at": self.created_at,
                "ttl_seconds": self.ttl_seconds,
            }
        )

    @classmethod
    def from_json(cls, data: str) -> VaultEntry:
        obj = json.loads(data)
        return cls(
            token=obj["token"],
            nonce=obj["nonce"],
            ciphertext=obj["ciphertext"],
            created_at=obj["created_at"],
            ttl_seconds=obj.get("ttl_seconds"),
            wrapped_dek_ref=obj.get("wrapped_dek_ref", ""),
        )
