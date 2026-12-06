from __future__ import annotations

import os
from typing import Any

from arq.connections import RedisSettings

from app.ingestion.chunker import sanitize_and_chunk
from app.ingestion.embeddings import EmbeddingModel, HashEmbedder
from app.ingestion.jobs import JobStore
from app.ingestion.parsers import parse_document
from app.ingestion.vector_store import VectorChunk, VectorStore
from app.policy.loader import load_default_policy
from app.policy.models import PolicyConfig
from app.vault.base import Vault


def ingest_document_sync(
    *,
    doc_id: str,
    tenant_id: str,
    filename: str,
    raw_bytes: bytes,
    job_store: JobStore,
    vector_store: VectorStore,
    embedder: EmbeddingModel,
    policy: PolicyConfig | None = None,
    vault: Vault | None = None,
    session_secret: bytes = b"ingest-session-secret",
) -> None:
    """Parse, sanitize-before-chunk, embed, and upsert into per-tenant vector store."""
    resolved_policy = policy or load_default_policy()
    job_store.mark_processing(doc_id)
    try:
        raw_text = parse_document(filename, raw_bytes)
        sanitized = sanitize_and_chunk(
            raw_text,
            resolved_policy,
            session_id=f"{tenant_id}:{doc_id}",
            session_secret=session_secret,
            vault=vault,
            use_ner=True,
        )
        vectors = embedder.embed(sanitized.chunks) if sanitized.chunks else []
        v_chunks = [
            VectorChunk(
                doc_id=doc_id,
                chunk_index=idx,
                text=chunk_text,
                vector=vec,
                policy_version=resolved_policy.version,
                entity_counts=sanitized.entity_counts,
            )
            for idx, (chunk_text, vec) in enumerate(zip(sanitized.chunks, vectors, strict=True))
        ]
        vector_store.upsert_chunks(tenant_id, v_chunks)
        job_store.mark_completed(
            doc_id,
            chunk_count=len(v_chunks),
            entity_counts=sanitized.entity_counts,
        )
    except Exception as exc:
        job_store.mark_failed(doc_id, type(exc).__name__)
        raise


async def process_document_job(
    ctx: dict[str, Any],
    *,
    doc_id: str,
    tenant_id: str,
    filename: str,
    raw_bytes: bytes,
) -> dict[str, object]:
    """ARQ worker entrypoint for asynchronous document ingestion."""
    job_store: JobStore = ctx["job_store"]
    vector_store: VectorStore = ctx["vector_store"]
    embedder: EmbeddingModel = ctx.get("embedder") or HashEmbedder()
    vault: Vault | None = ctx.get("vault")
    ingest_document_sync(
        doc_id=doc_id,
        tenant_id=tenant_id,
        filename=filename,
        raw_bytes=raw_bytes,
        job_store=job_store,
        vector_store=vector_store,
        embedder=embedder,
        vault=vault,
    )
    job = job_store.get(doc_id)
    return {
        "doc_id": doc_id,
        "status": job.status if job else "unknown",
        "chunk_count": job.chunk_count if job else 0,
    }


class WorkerSettings:
    """ARQ worker configuration."""

    functions = [process_document_job]
    redis_settings = RedisSettings.from_dsn(os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    max_tries = 3
