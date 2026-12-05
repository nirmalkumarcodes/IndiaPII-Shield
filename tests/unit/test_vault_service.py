from __future__ import annotations

import base64
import os
from unittest.mock import MagicMock

import fakeredis
import pytest

from app.vault.keys import LocalKeyProvider
from app.vault.redis_vault import RedisVault
from app.vault.service import ALLOWED_ROLES, NoOpAuditSink, VaultService


@pytest.fixture
def redis_client() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture
def key_provider() -> LocalKeyProvider:
    master = base64.b64encode(os.urandom(32)).decode()
    os.environ["VAULT_MASTER_KEY"] = master
    return LocalKeyProvider()


@pytest.fixture
def vault(redis_client: fakeredis.FakeRedis, key_provider: LocalKeyProvider) -> RedisVault:
    return RedisVault(redis_client, key_provider, default_ttl_seconds=60)


@pytest.fixture
def service(vault: RedisVault) -> VaultService:
    session_secret = os.urandom(32)
    return VaultService(vault, session_secret, audit_sink=NoOpAuditSink())


def test_tokenize_returns_token(service: VaultService) -> None:
    token = service.tokenize("session-1", "secret-value", "pii-processor")
    assert token.startswith("<")
    assert token.endswith(">")


def test_detokenize_returns_original_value(service: VaultService) -> None:
    token = service.tokenize("session-1", "secret-value", "pii-processor")
    value = service.detokenize("session-1", token, "pii-processor")
    assert value == "secret-value"


def test_detokenize_missing_token_returns_none(service: VaultService) -> None:
    value = service.detokenize("session-1", "<INVALID_token>", "pii-processor")
    assert value is None


def test_unauthorized_role_tokenize_raises(service: VaultService) -> None:
    with pytest.raises(PermissionError, match="not authorized for tokenize"):
        service.tokenize("session-1", "value", "unauthorized-role")


def test_unauthorized_role_detokenize_raises(service: VaultService) -> None:
    with pytest.raises(PermissionError, match="not authorized for detokenize"):
        service.detokenize("session-1", "token", "unauthorized-role")


def test_unauthorized_role_delete_session_raises(service: VaultService) -> None:
    with pytest.raises(PermissionError, match="not authorized for delete_session"):
        service.delete_session("session-1", "unauthorized-role")


def test_allowed_roles_can_tokenize(service: VaultService) -> None:
    for role in ALLOWED_ROLES:
        token = service.tokenize(f"session-{role}", "value", role)
        assert token.startswith("<")


def test_allowed_roles_can_detokenize(service: VaultService) -> None:
    for role in ALLOWED_ROLES:
        token = service.tokenize(f"session-{role}-2", "value", role)
        value = service.detokenize(f"session-{role}-2", token, role)
        assert value == "value"


def test_delete_session_removes_all_tokens(service: VaultService) -> None:
    token1 = service.tokenize("session-1", "value-1", "pii-processor")
    token2 = service.tokenize("session-1", "value-2", "pii-processor")

    service.delete_session("session-1", "pii-processor")

    assert service.detokenize("session-1", token1, "pii-processor") is None
    assert service.detokenize("session-1", token2, "pii-processor") is None


def test_audit_sink_called_on_success(service: VaultService) -> None:
    calls: list[tuple[str, str, str, str, bool]] = []

    class TrackingAuditSink:
        def log(self, event: str, session_id: str, token: str, role: str, success: bool) -> None:
            calls.append((event, session_id, token, role, success))

    sink = TrackingAuditSink()
    session_secret = os.urandom(32)
    vault = service._vault
    tracked_service = VaultService(vault, session_secret, audit_sink=sink)

    token = tracked_service.tokenize("session-1", "value", "pii-processor")
    tracked_service.detokenize("session-1", token, "pii-processor")
    tracked_service.delete_session("session-1", "pii-processor")

    assert len(calls) == 3
    assert calls[0] == ("tokenize", "session-1", token, "pii-processor", True)
    assert calls[1][0] == "detokenize"
    assert calls[1][4] is True
    assert calls[2] == ("delete_session", "session-1", "", "pii-processor", True)


def test_audit_sink_called_on_failure(service: VaultService) -> None:
    calls: list[tuple[str, str, str, str, bool]] = []

    class TrackingAuditSink:
        def log(self, event: str, session_id: str, token: str, role: str, success: bool) -> None:
            calls.append((event, session_id, token, role, success))

    # Create a mock vault that raises on store
    mock_vault = MagicMock()
    mock_vault.store.side_effect = ConnectionError("Redis unavailable")

    sink = TrackingAuditSink()
    session_secret = os.urandom(32)
    tracked_service = VaultService(mock_vault, session_secret, audit_sink=sink)

    with pytest.raises(ConnectionError):
        tracked_service.tokenize("session-1", "value", "pii-processor")

    assert len(calls) == 1
    assert calls[0][0] == "tokenize"
    assert calls[0][4] is False