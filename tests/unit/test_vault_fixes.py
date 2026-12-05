from __future__ import annotations

import base64
import os
from unittest.mock import patch

import fakeredis
import pytest

from app.vault.crypto import VaultIntegrityError
from app.vault.keys import LocalKeyProvider
from app.vault.redis_vault import RedisVault


def _make_vault(
    monkeypatch: pytest.MonkeyPatch, ttl: int = 300
) -> tuple[fakeredis.FakeRedis, RedisVault]:
    monkeypatch.setenv("VAULT_MASTER_KEY", base64.b64encode(os.urandom(32)).decode())
    client = fakeredis.FakeRedis(decode_responses=True)
    return client, RedisVault(client, LocalKeyProvider(), default_ttl_seconds=ttl)


def test_dek_in_session_hash_single_ttl_and_keepttl_on_rewrite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, vault = _make_vault(monkeypatch, ttl=300)
    vault.store("sess-1", "<PAN_0123456789>", "ABCPK0000F", tenant_id="tenant-a")

    expected_key = "vault:tenant:tenant-a:session:sess-1"
    assert client.keys("*") == [expected_key]
    assert client.hexists(expected_key, "__dek__")
    ttl_val = client.ttl(expected_key)
    assert isinstance(ttl_val, int) and 0 < ttl_val <= 300

    # Simulate TTL ticking down, then rewrite a token; TTL must not be reset
    client.expire(expected_key, 120)
    vault.store("sess-1", "<PAN_0123456789>", "ABCPK9999Z", tenant_id="tenant-a")
    ttl_after = client.ttl(expected_key)
    assert isinstance(ttl_after, int) and 0 < ttl_after <= 120


def test_hsetnx_rereads_winning_dek_on_race(monkeypatch: pytest.MonkeyPatch) -> None:
    client, vault1 = _make_vault(monkeypatch)
    vault2 = RedisVault(client, vault1._key_provider)

    # Pre-seed DEK via vault1, then simulate hsetnx returning 0 on vault2
    vault1.store("sess-race", "<PAN_1111111111>", "VAL1", tenant_id="t1")
    with patch.object(client, "hsetnx", return_value=0):
        dek, kek_id = vault2._get_or_create_dek("sess-race", "t1")
    assert kek_id == "default"
    assert vault2.resolve("sess-race", "<PAN_1111111111>", tenant_id="t1") == "VAL1"
    assert len(dek) == 32


def test_rotate_kek_only_rewraps_dek_atomically_and_preserves_entries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, vault = _make_vault(monkeypatch, ttl=300)
    vault.store("sess-rot", "<PAN_0123456789>", "ABCPK0000F", tenant_id="t-rot")
    session_key = "vault:tenant:t-rot:session:sess-rot"
    entry_before = client.hget(session_key, "<PAN_0123456789>")
    client.expire(session_key, 90)

    rotated = vault.rotate_kek("kek-v2")
    assert rotated == 1
    # Entry ciphertext/nonce was NOT touched; only __dek__ was re-wrapped
    assert client.hget(session_key, "<PAN_0123456789>") == entry_before
    ttl_rot = client.ttl(session_key)
    assert isinstance(ttl_rot, int) and 0 < ttl_rot <= 90
    assert vault.resolve("sess-rot", "<PAN_0123456789>", tenant_id="t-rot") == "ABCPK0000F"


def test_resolve_raises_vault_integrity_error_on_tampered_ciphertext(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, vault = _make_vault(monkeypatch)
    vault.store("sess-tamper", "<PAN_0123456789>", "ABCPK0000F", tenant_id="t-1")
    session_key = "vault:tenant:t-1:session:sess-tamper"

    import json

    raw_entry = client.hget(session_key, "<PAN_0123456789>")
    assert isinstance(raw_entry, str)
    obj = json.loads(raw_entry)
    # Tamper with ciphertext
    obj["ciphertext"] = base64.b64encode(b"tampered-bytes-invalid-tag").decode()
    client.hset(session_key, "<PAN_0123456789>", json.dumps(obj))

    with pytest.raises(VaultIntegrityError):
        vault.resolve("sess-tamper", "<PAN_0123456789>", tenant_id="t-1")
