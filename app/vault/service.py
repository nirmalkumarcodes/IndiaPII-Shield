from __future__ import annotations

from typing import Protocol

from app.policy.engine import make_hmac_token
from app.vault.base import Vault


class AuditSink(Protocol):
    """Audit sink hook for logging vault operations."""

    def log(self, event: str, session_id: str, token: str, role: str, success: bool) -> None:
        """Log a vault operation."""
        ...


class NoOpAuditSink:
    """No-op audit sink for environments without audit logging."""

    def log(self, event: str, session_id: str, token: str, role: str, success: bool) -> None:
        pass


ALLOWED_ROLES = frozenset({"pii-processor", "admin", "tokenize-service"})


class VaultService:
    """High-level vault service with role-based access control and audit hooks."""

    def __init__(
        self,
        vault: Vault,
        session_secret: bytes,
        allowed_roles: frozenset[str] = ALLOWED_ROLES,
        audit_sink: AuditSink | None = None,
    ) -> None:
        self._vault = vault
        self._session_secret = session_secret
        self._allowed_roles = allowed_roles
        self._audit_sink = audit_sink or NoOpAuditSink()

    def _check_role(self, role: str, action: str) -> bool:
        if role not in self._allowed_roles:
            self._audit_sink.log(action, "", "", role, False)
            return False
        return True

    def tokenize(
        self,
        session_id: str,
        value: str,
        role: str,
        *,
        entity_type: str = "PII",
    ) -> str:
        """Tokenize a value, storing it in the vault and returning the token."""
        if not self._check_role(role, "tokenize"):
            raise PermissionError(f"Role '{role}' not authorized for tokenize")

        token = make_hmac_token(entity_type, value, self._session_secret)
        try:
            self._vault.store(session_id, token, value)
            self._audit_sink.log("tokenize", session_id, token, role, True)
            return token
        except Exception:
            self._audit_sink.log("tokenize", session_id, token, role, False)
            raise

    def detokenize(
        self,
        session_id: str,
        token: str,
        role: str,
    ) -> str | None:
        """Resolve a token to its original value."""
        if not self._check_role(role, "detokenize"):
            raise PermissionError(f"Role '{role}' not authorized for detokenize")

        try:
            value = self._vault.resolve(session_id, token)
            self._audit_sink.log("detokenize", session_id, token, role, value is not None)
            return value
        except Exception:
            self._audit_sink.log("detokenize", session_id, token, role, False)
            raise

    def delete_session(self, session_id: str, role: str) -> None:
        """Delete all data for a session."""
        if not self._check_role(role, "delete_session"):
            raise PermissionError(f"Role '{role}' not authorized for delete_session")

        try:
            self._vault.delete_session(session_id)
            self._audit_sink.log("delete_session", session_id, "", role, True)
        except Exception:
            self._audit_sink.log("delete_session", session_id, "", role, False)
            raise

    def rotate_kek(self, new_kek_id: str, role: str) -> int:
        """Rotate the KEK used for envelope encryption."""
        if not self._check_role(role, "rotate_kek"):
            raise PermissionError(f"Role '{role}' not authorized for rotate_kek")

        if not hasattr(self._vault, "rotate_kek"):
            raise NotImplementedError("Underlying vault does not support KEK rotation")

        try:
            count = self._vault.rotate_kek(new_kek_id)
            self._audit_sink.log("rotate_kek", "", "", role, True)
            return count
        except Exception:
            self._audit_sink.log("rotate_kek", "", "", role, False)
            raise