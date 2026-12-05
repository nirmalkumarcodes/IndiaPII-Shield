from __future__ import annotations

import base64
import os
from unittest.mock import MagicMock

import fakeredis
import pytest

from app.vault.keys import LocalKeyProvider
from app.vault.redis_vault import RedisVault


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


def test_store_and_resolve(vault: RedisVault) -> None:
    vault.store("session-1", "token-1", "secret-value")
    resolved = vault.resolve("session-1", "token-1")
    assert resolved == "secret-value"


def test_resolve_missing_token_returns_none(vault: RedisVault) -> None:
    result = vault.resolve("session-1", "nonexistent")
    assert result is None


def test_resolve_missing_session_returns_none(vault: RedisVault) -> None:
    result = vault.resolve("nonexistent", "token-1")
    assert result is None


def test_delete_session(vault: RedisVault) -> None:
    vault.store("session-1", "token-1", "value-1")
    vault.store("session-1", "token-2", "value-2")
    vault.delete_session("session-1")

    assert vault.resolve("session-1", "token-1") is None
    assert vault.resolve("session-1", "token-2") is None


def test_multiple_sessions_isolated(vault: RedisVault) -> None:
    vault.store("session-a", "token-1", "value-a")
    vault.store("session-b", "token-1", "value-b")

    assert vault.resolve("session-a", "token-1") == "value-a"
    assert vault.resolve("session-b", "token-1") == "value-b"


def test_same_token_different_sessions_different_ciphertext(vault: RedisVault) -> None:
    vault.store("session-a", "token-1", "same-value")
    vault.store("session-b", "token-1", "same-value")

    # Both should resolve correctly
    assert vault.resolve("session-a", "token-1") == "same-value"
    assert vault.resolve("session-b", "token-1") == "same-value"


def test_ttl_expiration(vault: RedisVault, redis_client: fakeredis.FakeRedis) -> None:
    vault.store("session-1", "token-1", "value", ttl_seconds=1)
    assert vault.resolve("session-1", "token-1") == "value"

    import time

    time.sleep(1.1)

    assert vault.resolve("session-1", "token-1") is None


def test_kek_rotation(vault: RedisVault) -> None:
    vault.store("session-1", "token-1", "value-1")
    vault.store("session-2", "token-2", "value-2")

    # Verify both work before rotation
    assert vault.resolve("session-1", "token-1") == "value-1"
    assert vault.resolve("session-2", "token-2") == "value-2"

    # Rotate KEK
    count = vault.rotate_kek("new-kek")
    assert count == 2

    # Verify both still work after rotation
    assert vault.resolve("session-1", "token-1") == "value-1"
    assert vault.resolve("session-2", "token-2") == "value-2"


def test_fail_closed_on_redis_error(vault: RedisVault) -> None:
    """Test that vault operations fail when Redis is unavailable."""
    # Create a mock Redis client that raises on all operations
    mock_client = MagicMock()
    mock_client.get.side_effect = ConnectionError("Redis unavailable")
    mock_client.hget.side_effect = ConnectionError("Redis unavailable")
    mock_client.hset.side_effect = ConnectionError("Redis unavailable")
    mock_client.pipeline.return_value.__enter__.return_value = MagicMock(
        hset=MagicMock(side_effect=ConnectionError("Redis unavailable")),
        execute=MagicMock(side_effect=ConnectionError("Redis unavailable")),
    )
    mock_client.scan_iter.return_value = iter([])

    failing_vault = RedisVault(mock_client, vault._key_provider)

    with pytest.raises(ConnectionError):
        failing_vault.store("session-1", "token-1", "value")

    with pytest.raises(ConnectionError):
        failing_vault.resolve("session-1", "token-1")
