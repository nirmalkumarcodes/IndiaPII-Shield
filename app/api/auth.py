from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import HTTPException, Request


def hash_api_key(raw_key: str, pepper: bytes) -> str:
    """Hash an API key with keyed HMAC-SHA256 (never store plaintext keys)."""
    if not pepper:
        raise ValueError("API key pepper must be non-empty")
    return hmac.new(pepper, raw_key.encode("utf-8"), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class ApiKeyRecord:
    """Stored API key metadata (holds only the HMAC hash, never the raw key)."""

    key_hash: str
    tenant_id: str
    permissions: frozenset[str]
    role: str = "pii-processor"


@dataclass(frozen=True)
class AuthContext:
    """Authenticated caller context derived from the API key."""

    tenant_id: str
    permissions: frozenset[str]
    role: str


class ApiKeyStore:
    """In-memory store of hashed API keys mapped to tenants and permissions."""

    def __init__(self, pepper: bytes) -> None:
        if not pepper:
            raise ValueError("API key pepper must be non-empty")
        self._pepper = pepper
        self._records: dict[str, ApiKeyRecord] = {}

    def register_key(
        self,
        raw_key: str,
        *,
        tenant_id: str,
        permissions: frozenset[str],
        role: str = "pii-processor",
    ) -> ApiKeyRecord:
        key_hash = hash_api_key(raw_key, self._pepper)
        record = ApiKeyRecord(
            key_hash=key_hash,
            tenant_id=tenant_id,
            permissions=permissions,
            role=role,
        )
        self._records[key_hash] = record
        return record

    def authenticate(self, raw_key: str) -> AuthContext | None:
        if not raw_key:
            return None
        candidate_hash = hash_api_key(raw_key, self._pepper)
        for stored_hash, record in self._records.items():
            if hmac.compare_digest(candidate_hash, stored_hash):
                return AuthContext(
                    tenant_id=record.tenant_id,
                    permissions=record.permissions,
                    role=record.role,
                )
        return None


def _extract_raw_key(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return request.headers.get("X-API-Key", "").strip()


def require_permission(action: str) -> Callable[[Request], AuthContext]:
    """FastAPI dependency enforcing API-key authentication, rate limit, and permission."""

    def dependency(request: Request) -> AuthContext:
        key_store: ApiKeyStore = request.app.state.api_key_store
        raw_key = _extract_raw_key(request)
        ctx = key_store.authenticate(raw_key)
        if ctx is None:
            raise HTTPException(status_code=401, detail="Invalid or missing API key")

        rate_limiter = getattr(request.app.state, "rate_limiter", None)
        if rate_limiter is not None:
            rate_limiter.check(ctx.tenant_id)

        if action not in ctx.permissions:
            raise HTTPException(status_code=403, detail=f"Permission '{action}' required")

        return ctx

    return dependency
