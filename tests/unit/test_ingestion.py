from __future__ import annotations

import base64
import io
from unittest.mock import patch

import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from PIL import Image

from app.api.auth import ApiKeyStore
from app.api.main import create_app
from app.ingestion.chunker import sanitize_and_chunk
from app.ingestion.embeddings import HashEmbedder
from app.ingestion.jobs import JobStore
from app.ingestion.ocr import DEFAULT_OCR_LANGS, ocr_image_bytes
from app.ingestion.parsers import parse_document
from app.ingestion.vector_store import InMemoryVectorStore
from app.policy.loader import load_default_policy
from app.vault.base import InMemoryVault
from workers.ingest_worker import ingest_document_sync


def test_parsers_txt_csv_docx() -> None:
    assert parse_document("notes.txt", b"Hello IndiaPII") == "Hello IndiaPII"
    assert parse_document("data.csv", b"col1,col2\nval1,val2\n") == "col1 | col2\nval1 | val2"

    buf = io.BytesIO()
    doc = DocxDocument()
    doc.add_paragraph("Paragraph one")
    doc.add_paragraph("Paragraph two")
    doc.save(buf)
    assert parse_document("sample.docx", buf.getvalue()) == "Paragraph one\nParagraph two"


def test_ocr_image_bytes_passes_eng_hin_tam() -> None:
    img = Image.new("RGB", (32, 32), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    with patch("app.ingestion.ocr.pytesseract.image_to_string", return_value="OCR OK") as mock_ocr:
        text = ocr_image_bytes(buf.getvalue())
    assert text == "OCR OK"
    assert mock_ocr.call_args.kwargs["lang"] == DEFAULT_OCR_LANGS
    assert DEFAULT_OCR_LANGS == "eng+hin+tam"


def test_sanitize_before_chunk_catches_entity_across_chunk_boundary() -> None:
    raw_pii = "ABCPK0000F"
    # Place PAN right across chunk_size=20 boundary (indices 15..25)
    raw_text = ("X" * 14) + " " + raw_pii + " " + ("Y" * 20)
    policy = load_default_policy()
    res = sanitize_and_chunk(
        raw_text,
        policy,
        session_id="tenant-a:doc-1",
        session_secret=b"test-secret-32-bytes-long-enough",
        vault=InMemoryVault(),
        chunk_size=20,
        overlap=5,
    )
    assert res.entity_counts.get("PAN") == 1
    assert all(raw_pii not in chunk for chunk in res.chunks)


def test_idempotent_job_store_retries_and_dlq() -> None:
    jobs = JobStore(max_retries=2)
    j1, created1 = jobs.submit(tenant_id="t1", idempotency_key="k1", filename="a.txt")
    j2, created2 = jobs.submit(tenant_id="t1", idempotency_key="k1", filename="a.txt")
    assert created1 is True
    assert created2 is False
    assert j1.doc_id == j2.doc_id

    jobs.mark_processing(j1.doc_id)
    assert jobs.mark_failed(j1.doc_id, "TransientError") is False
    assert j1.status == "queued"

    jobs.mark_processing(j1.doc_id)
    assert jobs.mark_failed(j1.doc_id, "PermanentError") is True
    updated = jobs.get(j1.doc_id)
    assert updated is not None
    assert updated.status == "dead_letter"
    assert jobs.dlq_ids() == [j1.doc_id]


def test_per_tenant_vector_isolation_and_zero_pii_metadata() -> None:
    store = InMemoryVectorStore()
    jobs = JobStore()
    embedder = HashEmbedder()
    raw_aadhaar = "200000000009"
    job, _ = jobs.submit(tenant_id="tenant-alpha", idempotency_key="k1", filename="kyc.txt")

    ingest_document_sync(
        doc_id=job.doc_id,
        tenant_id="tenant-alpha",
        filename="kyc.txt",
        raw_bytes=f"Aadhaar: {raw_aadhaar}".encode(),
        job_store=jobs,
        vector_store=store,
        embedder=embedder,
        vault=InMemoryVault(),
    )

    assert store.collection_names() == ["tenant_tenant-alpha_docs"]
    payloads = store.get_collection_payloads("tenant-alpha")
    assert len(payloads) == 1
    assert raw_aadhaar not in str(payloads[0])
    assert payloads[0]["entity_counts"] == {"AADHAAR": 1}
    assert store.search("tenant-beta", embedder.embed(["Aadhaar"])[0]) == []


def test_documents_and_query_api_endpoints() -> None:
    hmac_key = b"test-audit-key-32-bytes-long-ok!"
    key_store = ApiKeyStore(hmac_key)
    key_store.register_key(
        "tenant-api-key",
        tenant_id="t-api",
        permissions=frozenset({"documents", "query"}),
    )
    app = create_app(audit_hmac_key=hmac_key, api_key_store=key_store)
    client = TestClient(app)
    headers = {"X-API-Key": "tenant-api-key"}

    raw_pan = "ABCPK0000F"
    payload = {
        "idempotency_key": "req-1",
        "filename": "kyc.txt",
        "content_b64": base64.b64encode(f"Customer PAN {raw_pan}".encode()).decode(),
    }
    resp1 = client.post("/v1/documents", json=payload, headers=headers)
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["created"] is True
    assert body1["status"] == "completed"
    assert body1["entity_counts"].get("PAN") == 1

    # Idempotent replay returns same doc_id without re-creating
    resp2 = client.post("/v1/documents", json=payload, headers=headers)
    assert resp2.status_code == 200
    assert resp2.json()["created"] is False
    assert resp2.json()["doc_id"] == body1["doc_id"]

    status_resp = client.get(f"/v1/documents/{body1['doc_id']}", headers=headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["chunk_count"] >= 1

    query_resp = client.post(
        "/v1/query",
        json={"query": f"Find PAN {raw_pan}", "limit": 3},
        headers=headers,
    )
    assert query_resp.status_code == 200
    qbody = query_resp.json()
    assert raw_pan not in qbody["sanitized_query"]
    assert qbody["query_entity_counts"].get("PAN") == 1
    assert len(qbody["hits"]) == 1
    assert raw_pan not in qbody["hits"][0]["text"]

    with pytest.raises(ValueError):
        parse_document("bad.exe", b"123")
