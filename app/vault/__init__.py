from __future__ import annotations

from app.vault.base import InMemoryVault, Vault
from app.vault.crypto import (
    DerivedKeys,
    VaultEntry,
    decrypt,
    derive_keys,
    encrypt,
    generate_dek,
    hmac_token,
)
from app.vault.keys import KeyProvider, LocalKeyProvider
from app.vault.redis_vault import RedisVault
from app.vault.service import ALLOWED_ROLES, AuditSink, NoOpAuditSink, VaultService

__all__ = [
    "Vault",
    "InMemoryVault",
    "KeyProvider",
    "LocalKeyProvider",
    "RedisVault",
    "VaultService",
    "AuditSink",
    "NoOpAuditSink",
    "ALLOWED_ROLES",
    "generate_dek",
    "derive_keys",
    "DerivedKeys",
    "encrypt",
    "decrypt",
    "hmac_token",
    "VaultEntry",
]
