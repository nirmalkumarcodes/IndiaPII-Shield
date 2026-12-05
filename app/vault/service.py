from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from app.policy.engine import make_hmac_token
from app.vault.base import RotatableVault, Vault

TOKEN_HEX_CHARS = 10


class AuditSink(Protocol):
    """Audit sink hook for logging vault operations (never receives tokens or PII)."""

    def log(self, event: str, session_id: str, role: str, success: bool) -> None:
        """Log a vault operation."""
        ...


class NoOpAuditSink:
    """No-op audit sink for environments without audit logging."""

    def log(self, event: str, session_id: str, role: str, success: bool) -> None:
        pass


ALLOWED_ROLES = frozenset({"pii-processor", "admin", "tokenize-service"})

DEFAULT_ACTION_ROLES: dict[str, frozenset[str]] = {
    "tokenize": frozenset({"pii-processor", "admin", "tokenize-service"}),
    "detokenize": frozenset({"pii-processor", "admin"}),
    "delete_session": frozenset({"admin"}),
    "rotate_kek": frozenset({"admin"}),
}


class VaultService:
    """High-level vault service with per-action RBAC, collision handling, and fail-closed audit."""

    def __init__(
        self,
        vault: Vault,
        action_roles: Mapping[str, frozenset[str]] = DEFAULT_ACTION_ROLES,
        audit_sink: AuditSink | None = None,
    ) -> None:
        self._vault = vault
        self._action_roles = action_roles
        self._audit_sink = audit_sink or NoOpAuditSink()

    def _check_role(self, role: str, action: str, session_id: str = "") -> None:
        allowed = self._action_roles.get(action, frozenset())
        if role not in allowed:
            self._audit_sink.log(action, session_id, role, False)
            raise PermissionError(f"Role '{role}' not authorized for {action}")

    def tokenize(
        self,
        session_id: str,
        value: str,
        role: str,
        *,
        entity_type: str = "PII",
    ) -> str:
        """Tokenize a value using a per-session DEK-derived HMAC key and store it."""
        self._check_role(role, "tokenize", session_id)

        hmac_key = self._vault.get_token_hmac_key(session_id)
        base_token = make_hmac_token(
            entity_type,
            value,
            hmac_key,
            hex_chars=TOKEN_HEX_CHARS,
        )
        token = base_token
        suffix = 0
        while True:
            existing = self._vault.resolve(session_id, token)
            if existing is None or existing == value:
                break
            suffix += 1
            token = f"{base_token[:-1]}_{suffix}>"

        self._vault.store(session_id, token, value)
        self._audit_sink.log("tokenize", session_id, role, True)
        return token

    def detokenize(
        self,
        session_id: str,
        token: str,
        role: str,
    ) -> str | None:
        """Resolve a token, auditing before releasing the plaintext (fail closed)."""
        self._check_role(role, "detokenize", session_id)
        value = self._vault.resolve(session_id, token)
        # Audit must succeed before releasing the detokenized value.
        self._audit_sink.log("detokenize", session_id, role, value is not None)
        return value

    def delete_session(self, session_id: str, role: str) -> None:
        """Delete all data for a session (admin-only)."""
        self._check_role(role, "delete_session", session_id)
        self._vault.delete_session(session_id)
        self._audit_sink.log("delete_session", session_id, role, True)

    def rotate_kek(self, new_kek_id: str, role: str) -> int:
        """Rotate the KEK used for envelope encryption (admin-only)."""
        self._check_role(role, "rotate_kek")
        if not isinstance(self._vault, RotatableVault):
            raise NotImplementedError("Underlying vault does not support KEK rotation")

        count = self._vault.rotate_kek(new_kek_id)
        self._audit_sink.log("rotate_kek", "", role, True)
        return count
