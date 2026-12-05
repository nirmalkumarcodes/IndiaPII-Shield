from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.audit import (
    AuditEvent,
    HashChainedAuditSink,
    InMemoryAuditStore,
    canonical_payload,
    verify_chain,
)
from app.audit.verify import main as verify_cli_main
from app.audit.verify import verify_store
from app.vault.base import InMemoryVault
from app.vault.service import VaultService


def test_canonical_payload_is_deterministic_regardless_of_dict_order() -> None:
    p1 = canonical_payload(
        seq=1,
        created_at="2026-12-05T00:00:00+00:00",
        event="tokenize",
        session_id="s1",
        role="pii-processor",
        success=True,
        entity_counts={"PAN": 1, "AADHAAR": 2},
    )
    p2 = canonical_payload(
        seq=1,
        created_at="2026-12-05T00:00:00+00:00",
        event="tokenize",
        session_id="s1",
        role="pii-processor",
        success=True,
        entity_counts={"AADHAAR": 2, "PAN": 1},
    )
    assert p1 == p2


def test_hash_chain_detects_tampering_deletion_reorder_and_wrong_key() -> None:
    key = b"audit-hmac-secret-32-bytes-long!"
    store = InMemoryAuditStore(key)
    store.append(event="tokenize", session_id="s1", role="pii-processor", success=True)
    store.append(event="detokenize", session_id="s1", role="admin", success=True)
    store.append(event="delete_session", session_id="s1", role="admin", success=True)

    events = store.fetch_all()
    assert verify_chain(events, key).valid is True

    # Wrong key
    assert verify_chain(events, b"wrong-key").valid is False

    # Tampered payload
    tampered = list(events)
    tampered[1] = replace(tampered[1], role="hacker")
    res_tamper = verify_chain(tampered, key)
    assert res_tamper.valid is False
    assert res_tamper.first_invalid_seq == 2

    # Deleted middle row (sequence gap)
    deleted = [events[0], events[2]]
    res_del = verify_chain(deleted, key)
    assert res_del.valid is False
    assert res_del.first_invalid_seq == 2

    # Reordered rows
    reordered = [events[1], events[0], events[2]]
    assert verify_chain(reordered, key).valid is False


def test_vault_service_with_hash_chained_audit_sink_and_fail_closed() -> None:
    key = b"audit-hmac-secret-32-bytes-long!"
    store = InMemoryAuditStore(key)
    sink = HashChainedAuditSink(store)
    service = VaultService(InMemoryVault(), audit_sink=sink)

    raw_pii = "ABCPK0000F"
    token = service.tokenize("sess-1", raw_pii, "pii-processor", entity_type="PAN")
    assert service.detokenize("sess-1", token, "admin") == raw_pii

    events = store.fetch_all()
    assert len(events) == 2
    assert verify_chain(events, key).valid is True

    # Neither raw PII nor token may appear anywhere in audit events
    for ev in events:
        serialized = repr(ev)
        assert raw_pii not in serialized
        assert token not in serialized

    # Fail closed if audit store fails on detokenize
    class BrokenStore(InMemoryAuditStore):
        def append(
            self,
            *,
            event: str,
            session_id: str,
            role: str,
            success: bool,
            entity_counts: Mapping[str, int] | None = None,
        ) -> AuditEvent:
            raise RuntimeError("Audit DB unreachable")

    broken_service = VaultService(service._vault, audit_sink=HashChainedAuditSink(BrokenStore(key)))
    with pytest.raises(RuntimeError, match="Audit DB unreachable"):
        broken_service.detokenize("sess-1", token, "admin")


def test_verifier_cli_and_fastapi_endpoint(capsys: pytest.CaptureFixture[str]) -> None:
    key = b"audit-hmac-secret-32-bytes-long!"
    store = InMemoryAuditStore(key)
    app = create_app(audit_store=store, audit_hmac_key=key)
    vault_service: VaultService = app.state.vault_service

    token = vault_service.tokenize(
        "sess-api", "200000000009", "pii-processor", entity_type="AADHAAR"
    )
    assert vault_service.detokenize("sess-api", token, "admin") == "200000000009"

    assert verify_store(store, key) == 0
    assert "AUDIT CHAIN OK: 2 events verified" in capsys.readouterr().out
    assert verify_store(store, b"bad-key") == 1
    assert "AUDIT CHAIN INVALID" in capsys.readouterr().out

    # Missing env vars -> exit 1
    assert verify_cli_main(["--database-url", "", "--hmac-key", ""]) == 1

    client = TestClient(app)
    resp = client.get("/v1/audit/verify")
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is True
    assert body["total_events"] == 2
    assert body["first_invalid_seq"] is None
