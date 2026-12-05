from __future__ import annotations

import os
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


@dataclass(frozen=True)
class DerivedKeys:
    """Encryption and token-HMAC keys derived from a DEK."""

    enc_key: bytes
    token_hmac_key: bytes


def generate_dek() -> bytes:
    """Generate a random 32-byte data encryption key."""
    return os.urandom(32)


def derive_keys(dek: bytes) -> DerivedKeys:
    """Derive separate encryption and token-HMAC keys from a DEK via HKDF."""
    hkdf_enc = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"vault-enc",
    )
    hkdf_hmac = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"vault-token-hmac",
    )
    return DerivedKeys(
        enc_key=hkdf_enc.derive(dek),
        token_hmac_key=hkdf_hmac.derive(dek),
    )


def encrypt(enc_key: bytes, plaintext: bytes, nonce: bytes, aad: bytes) -> bytes:
    """Encrypt plaintext with AES-256-GCM."""
    aesgcm = AESGCM(enc_key)
    return aesgcm.encrypt(nonce, plaintext, aad)


def decrypt(enc_key: bytes, ciphertext: bytes, nonce: bytes, aad: bytes) -> bytes:
    """Decrypt ciphertext with AES-256-GCM."""
    aesgcm = AESGCM(enc_key)
    return aesgcm.decrypt(nonce, ciphertext, aad)


def hmac_token(token_hmac_key: bytes, token: str) -> str:
    """Compute HMAC-SHA256 of a token for verification."""
    import hashlib
    import hmac

    return hmac.new(token_hmac_key, token.encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class VaultEntry:
    """Encrypted vault entry stored in Redis."""

    token: str
    nonce: str
    ciphertext: str
    aad: str
    wrapped_dek_ref: str
    created_at: float
    ttl_seconds: int | None

    def to_json(self) -> str:
        import json

        return json.dumps(
            {
                "token": self.token,
                "nonce": self.nonce,
                "ciphertext": self.ciphertext,
                "aad": self.aad,
                "wrapped_dek_ref": self.wrapped_dek_ref,
                "created_at": self.created_at,
                "ttl_seconds": self.ttl_seconds,
            }
        )

    @classmethod
    def from_json(cls, data: str) -> VaultEntry:
        import json

        obj = json.loads(data)
        return cls(
            token=obj["token"],
            nonce=obj["nonce"],
            ciphertext=obj["ciphertext"],
            aad=obj["aad"],
            wrapped_dek_ref=obj["wrapped_dek_ref"],
            created_at=obj["created_at"],
            ttl_seconds=obj.get("ttl_seconds"),
        )