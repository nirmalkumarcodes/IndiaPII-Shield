from __future__ import annotations

import base64
import os

import pytest
from cryptography.exceptions import InvalidTag

from app.vault.keys import KeyProvider, LocalKeyProvider


def test_local_key_provider_derives_different_keks() -> None:
    master = base64.b64encode(os.urandom(32)).decode()
    os.environ["VAULT_MASTER_KEY"] = master

    provider = LocalKeyProvider()
    kek1 = provider.get_kek("kek-1")
    kek2 = provider.get_kek("kek-2")

    assert len(kek1) == 32
    assert len(kek2) == 32
    assert kek1 != kek2


def test_local_key_provider_wrap_unwrap_roundtrip() -> None:
    master = base64.b64encode(os.urandom(32)).decode()
    os.environ["VAULT_MASTER_KEY"] = master

    provider = LocalKeyProvider()
    dek = os.urandom(32)

    wrapped = provider.wrap_dek(dek, "test-kek")
    unwrapped = provider.unwrap_dek(wrapped, "test-kek")

    assert unwrapped == dek


def test_local_key_provider_wrong_kek_id_fails() -> None:
    master = base64.b64encode(os.urandom(32)).decode()
    os.environ["VAULT_MASTER_KEY"] = master

    provider = LocalKeyProvider()
    dek = os.urandom(32)

    wrapped = provider.wrap_dek(dek, "kek-a")
    with pytest.raises(InvalidTag):
        provider.unwrap_dek(wrapped, "kek-b")


def test_local_key_provider_missing_env_fails() -> None:
    os.environ.pop("VAULT_MASTER_KEY", None)
    with pytest.raises(RuntimeError, match="VAULT_MASTER_KEY environment variable not set"):
        LocalKeyProvider()


def test_local_key_provider_invalid_base64_fails() -> None:
    os.environ["VAULT_MASTER_KEY"] = "not-valid-base64!!!"
    with pytest.raises(RuntimeError, match="not valid base64"):
        LocalKeyProvider()


def test_local_key_provider_wrong_length_fails() -> None:
    os.environ["VAULT_MASTER_KEY"] = base64.b64encode(os.urandom(16)).decode()
    with pytest.raises(RuntimeError, match="must decode to exactly 32 bytes"):
        LocalKeyProvider()


def test_key_provider_protocol() -> None:
    """Verify LocalKeyProvider implements KeyProvider protocol."""
    master = base64.b64encode(os.urandom(32)).decode()
    os.environ["VAULT_MASTER_KEY"] = master

    provider: KeyProvider = LocalKeyProvider()
    assert hasattr(provider, "get_kek")
    assert hasattr(provider, "wrap_dek")
    assert hasattr(provider, "unwrap_dek")
