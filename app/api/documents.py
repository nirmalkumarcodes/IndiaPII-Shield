from __future__ import annotations

import base64

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.api.auth import require_permission
from app.ingestion.embeddings import EmbeddingModel
from app.ingestion.jobs import JobStore
from app.ingestion.vector_store import VectorStore
from app.policy.models import PolicyConfig
from app.vault.base import Vault
from workers.ingest_worker import ingest_document_sync

router = APIRouter(prefix="/v1/documents", tags=["documents"])


class DocumentUploadRequest(BaseModel):
    """Idempotent document ingestion request (tenant_id derived from API key)."""

    idempotency_key: str
    filename: str
    content_b64: str


class DocumentStatusResponse(BaseModel):
    """Zero-PII document ingestion status."""

    doc_id: str
    tenant_id: str
    status: str
    attempts: int
    chunk_count: int
    entity_counts: dict[str, int]
    created: bool = False


@router.post("", response_model=DocumentStatusResponse)
def upload_document(
    payload: DocumentUploadRequest,
    request: Request,
) -> DocumentStatusResponse:
    """Enqueue and process an idempotent document ingestion job."""
    auth = require_permission("documents")(request)
    job_store: JobStore = request.app.state.job_store
    vector_store: VectorStore = request.app.state.vector_store
    embedder: EmbeddingModel = request.app.state.embedder
    policy: PolicyConfig = request.app.state.policy
    vault: Vault = request.app.state.vault

    job, created = job_store.submit(
        tenant_id=auth.tenant_id,
        idempotency_key=payload.idempotency_key,
        filename=payload.filename,
    )
    if created:
        raw_bytes = base64.b64decode(payload.content_b64)
        ingest_document_sync(
            doc_id=job.doc_id,
            tenant_id=auth.tenant_id,
            filename=payload.filename,
            raw_bytes=raw_bytes,
            job_store=job_store,
            vector_store=vector_store,
            embedder=embedder,
            policy=policy,
            vault=vault,
        )

    return DocumentStatusResponse(
        doc_id=job.doc_id,
        tenant_id=job.tenant_id,
        status=job.status,
        attempts=job.attempts,
        chunk_count=job.chunk_count,
        entity_counts=job.entity_counts,
        created=created,
    )


@router.get("/{doc_id}", response_model=DocumentStatusResponse)
def get_document_status(
    doc_id: str,
    request: Request,
) -> DocumentStatusResponse:
    """Return ingestion status and entity counts for a document (zero PII)."""
    auth = require_permission("documents")(request)
    job_store: JobStore = request.app.state.job_store
    job = job_store.get(doc_id)
    if job is None or job.tenant_id != auth.tenant_id:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentStatusResponse(
        doc_id=job.doc_id,
        tenant_id=job.tenant_id,
        status=job.status,
        attempts=job.attempts,
        chunk_count=job.chunk_count,
        entity_counts=job.entity_counts,
    )
