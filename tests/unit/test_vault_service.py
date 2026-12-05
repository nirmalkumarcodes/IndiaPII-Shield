import base64
import os
from unittest.mock import MagicMock

import fakeredis
import pytest

from app.vault.base import InMemoryVault, RotatableVault
from app.vault.keys import LocalKeyProvider
from app.vault.redis_vault import RedisVault
from app.vault.service import VaultService


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> VaultService:
    monkeypatch.setenv("VAULT_MASTER_KEY", base64.b64encode(os.urandom(32)).decode())
    client = fakeredis.FakeRedis(decode_responses=True)
    vault = RedisVault(client, LocalKeyProvider())
    return VaultService(vault)


def test_tokenize_and_detokenize_per_session_dek_hmac(service: VaultService) -> None:
    tok1 = service.tokenize("session-1", "secret-value", "pii-processor", entity_type="PAN")
    tok2 = service.tokenize("session-2", "secret-value", "pii-processor", entity_type="PAN")

    assert tok1.startswith("<PAN_") and tok1.endswith(">")
    # At least 10 hex chars inside <PAN_xxxxxxxxxx>
    hex_part = tok1[len("<PAN_") : -1]
    assert len(hex_part) >= 10
    # Different sessions derive different DEKs -> different HMAC keys -> different tokens
    assert tok1 != tok2

    assert service.detokenize("session-1", tok1, "pii-processor") == "secret-value"
    assert service.detokenize("session-1", "<PAN_0000000000>", "pii-processor") is None


def test_per_action_rbac_permissions(service: VaultService) -> None:
    token = service.tokenize("session-1", "val", "tokenize-service")
    # tokenize-service cannot detokenize, delete_session, or rotate_kek
    with pytest.raises(PermissionError):
        service.detokenize("session-1", token, "tokenize-service")
    with pytest.raises(PermissionError):
        service.delete_session("session-1", "tokenize-service")
    with pytest.raises(PermissionError):
        service.rotate_kek("kek-2", "tokenize-service")

    # pii-processor cannot delete_session or rotate_kek (admin-only)
    with pytest.raises(PermissionError):
        service.delete_session("session-1", "pii-processor")
    with pytest.raises(PermissionError):
        service.rotate_kek("kek-2", "pii-processor")

    # admin can do all operations
    assert isinstance(service._vault, RotatableVault)
    assert service.rotate_kek("kek-2", "admin") == 1
    assert service.detokenize("session-1", token, "admin") == "val"
    service.delete_session("session-1", "admin")
    assert service.detokenize("session-1", token, "admin") is None


def test_non_rotatable_vault_raises_not_implemented() -> None:
    mem_service = VaultService(InMemoryVault())
    with pytest.raises(NotImplementedError):
        mem_service.rotate_kek("kek-2", "admin")


def test_audit_sink_receives_no_token_and_fails_closed_on_detokenize() -> None:
    calls: list[tuple[str, str, str, bool]] = []

    class TrackingAuditSink:
        def log(self, event: str, session_id: str, role: str, success: bool) -> None:
            calls.append((event, session_id, role, success))

    vault = InMemoryVault()
    tracked = VaultService(vault, audit_sink=TrackingAuditSink())
    token = tracked.tokenize("session-1", "sensitive-val", "pii-processor")
    assert tracked.detokenize("session-1", token, "pii-processor") == "sensitive-val"
    assert calls == [
        ("tokenize", "session-1", "pii-processor", True),
        ("detokenize", "session-1", "pii-processor", True),
    ]

    # If audit sink fails during detokenize, fail closed (do not release value)
    failing_sink = MagicMock()
    failing_sink.log.side_effect = RuntimeError("Audit DB down")
    failing_service = VaultService(vault, audit_sink=failing_sink)
    with pytest.raises(RuntimeError, match="Audit DB down"):
        failing_service.detokenize("session-1", token, "pii-processor")


def test_token_collision_handling_and_5000_value_uniqueness() -> None:
    vault = InMemoryVault()
    service = VaultService(vault)

    # Simulate a hash collision by pre-populating the exact base token with a different value
    from app.policy.engine import make_hmac_token

    hmac_key = vault.get_token_hmac_key("sess-col")
    base = make_hmac_token("PAN", "NEW_VALUE", hmac_key, hex_chars=10)
    vault.store("sess-col", base, "OTHER_VALUE")

    disambiguated = service.tokenize("sess-col", "NEW_VALUE", "pii-processor", entity_type="PAN")
    assert disambiguated != base
    assert disambiguated.startswith(base[:-1] + "_")
    assert service.detokenize("sess-col", disambiguated, "pii-processor") == "NEW_VALUE"
    assert service.detokenize("sess-col", base, "pii-processor") == "OTHER_VALUE"

    # 5,000-value uniqueness test
    tokens: set[str] = set()
    for idx in range(5000):
        tok = service.tokenize("sess-5k", f"synthetic-val-{idx}", "pii-processor", entity_type="ID")
        assert tok not in tokens
        tokens.add(tok)
    assert len(tokens) == 5000
