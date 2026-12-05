from __future__ import annotations

import base64

import fakeredis
from fastapi.testclient import TestClient

from app.api.auth import ApiKeyStore
from app.api.main import create_app
from app.api.rate_limit import RedisRateLimiter


def _setup_client(
    *,
    max_requests: int = 100,
    max_body_bytes: int = 1_048_576,
) -> TestClient:
    hmac_key = b"t10-security-hmac-key-32-bytes!!"
    key_store = ApiKeyStore(hmac_key)
    key_store.register_key(
        "alpha-key",
        tenant_id="tenant_alpha",
        permissions=frozenset({"sanitize", "detokenize", "documents", "query"}),
    )
    key_store.register_key(
        "beta-key",
        tenant_id="tenant_beta",
        permissions=frozenset({"sanitize", "detokenize", "documents", "query"}),
    )
    key_store.register_key(
        "admin-key",
        tenant_id="tenant_admin",
        permissions=frozenset({"audit:verify"}),
        role="admin",
    )
    redis_client = fakeredis.FakeRedis(decode_responses=True)
    limiter = RedisRateLimiter(redis_client, max_requests=max_requests, window_seconds=60)
    app = create_app(
        audit_hmac_key=hmac_key,
        api_key_store=key_store,
        rate_limiter=limiter,
        max_body_bytes=max_body_bytes,
    )
    return TestClient(app)


def test_api_key_store_hashes_keys_and_never_stores_plaintext() -> None:
    store = ApiKeyStore(b"pepper-secret")
    raw = "super-secret-api-key-123"
    rec = store.register_key(raw, tenant_id="t1", permissions=frozenset({"sanitize"}))
    assert rec.key_hash != raw
    assert raw not in repr(rec)
    assert store.authenticate(raw) is not None
    assert store.authenticate("wrong-key") is None


def test_401_without_key_or_invalid_key() -> None:
    client = _setup_client()
    for method, path, body in (
        ("POST", "/v1/sanitize", {"text": "hello"}),
        ("POST", "/v1/documents", {"idempotency_key": "k", "filename": "a.txt", "content_b64": ""}),
        ("POST", "/v1/query", {"query": "hello"}),
        ("GET", "/v1/audit/verify", None),
    ):
        resp = client.request(method, path, json=body)
        assert resp.status_code == 401
        bad_resp = client.request(method, path, json=body, headers={"X-API-Key": "bad-key-xyz"})
        assert bad_resp.status_code == 401
        assert "bad-key-xyz" not in bad_resp.text


def test_cross_tenant_access_fails_for_documents_and_query() -> None:
    client = _setup_client()
    secret_pan = "ABCPK0000F"
    upload = client.post(
        "/v1/documents",
        json={
            "idempotency_key": "doc-alpha-1",
            "filename": "alpha.txt",
            "content_b64": base64.b64encode(f"Alpha secret PAN {secret_pan}".encode()).decode(),
        },
        headers={"X-API-Key": "alpha-key"},
    )
    assert upload.status_code == 200
    doc_id = upload.json()["doc_id"]

    # Beta cannot read Alpha's document status
    cross_get = client.get(f"/v1/documents/{doc_id}", headers={"X-API-Key": "beta-key"})
    assert cross_get.status_code == 404

    # Beta's query cannot see Alpha's chunks
    cross_query = client.post(
        "/v1/query",
        json={"query": "Alpha secret"},
        headers={"X-API-Key": "beta-key"},
    )
    assert cross_query.status_code == 200
    assert cross_query.json()["hits"] == []


def test_rate_limit_429_with_retry_after_under_load() -> None:
    client = _setup_client(max_requests=3)
    headers = {"X-API-Key": "alpha-key"}
    for _ in range(3):
        r = client.post("/v1/sanitize", json={"text": "hello"}, headers=headers)
        assert r.status_code == 200

    limited = client.post("/v1/sanitize", json={"text": "hello"}, headers=headers)
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers
    assert int(limited.headers["Retry-After"]) >= 1

    # Beta has its own independent tenant quota
    beta_ok = client.post(
        "/v1/sanitize",
        json={"text": "hello"},
        headers={"X-API-Key": "beta-key"},
    )
    assert beta_ok.status_code == 200


def test_audit_verify_forbidden_without_permission() -> None:
    client = _setup_client()
    forbidden = client.get("/v1/audit/verify", headers={"X-API-Key": "alpha-key"})
    assert forbidden.status_code == 403

    allowed = client.get("/v1/audit/verify", headers={"Authorization": "Bearer admin-key"})
    assert allowed.status_code == 200
    assert allowed.json()["valid"] is True


def test_payload_size_limit_returns_413_and_errors_never_echo_input() -> None:
    client = _setup_client(max_body_bytes=64)
    secret_payload = "Aadhaar 200000000009 " + ("X" * 120)
    resp = client.post(
        "/v1/sanitize",
        json={"text": secret_payload},
        headers={"X-API-Key": "alpha-key"},
    )
    assert resp.status_code == 413
    assert "200000000009" not in resp.text
    assert "XXXX" not in resp.text


def test_sanitize_and_detokenize_derive_tenant_from_key() -> None:
    client = _setup_client()
    raw_pan = "ABCPK0000F"
    san = client.post(
        "/v1/sanitize",
        json={"text": f"PAN {raw_pan}", "session_id": "s1"},
        headers={"X-API-Key": "alpha-key"},
    )
    assert san.status_code == 200
    san_text = san.json()["text"]
    assert raw_pan not in san_text
    token = san_text.split()[1]

    # Alpha can detokenize its own token; Beta cannot
    det_alpha = client.post(
        "/v1/detokenize",
        json={"session_id": "s1", "token": token},
        headers={"X-API-Key": "alpha-key"},
    )
    assert det_alpha.status_code == 200
    assert det_alpha.json()["value"] == raw_pan

    det_beta = client.post(
        "/v1/detokenize",
        json={"session_id": "s1", "token": token},
        headers={"X-API-Key": "beta-key"},
    )
    assert det_beta.status_code == 200
    assert det_beta.json()["value"] is None
