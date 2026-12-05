from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.api.auth import require_permission
from app.detection.pipeline import detect
from app.ingestion.embeddings import EmbeddingModel
from app.ingestion.vector_store import VectorStore
from app.policy.engine import apply_policy
from app.policy.models import PolicyConfig
from app.vault.base import Vault

router = APIRouter(prefix="/v1", tags=["query"])


class QueryRequest(BaseModel):
    """Sanitized RAG query request (tenant_id derived from API key)."""

    query: str
    limit: int = 5


class QueryHitResponse(BaseModel):
    """Sanitized retrieved chunk + metadata."""

    doc_id: str
    chunk_index: int
    text: str
    score: float
    policy_version: int
    entity_counts: dict[str, int]


class QueryResponse(BaseModel):
    """Sanitized query and matching tenant chunks."""

    sanitized_query: str
    query_entity_counts: dict[str, int]
    hits: list[QueryHitResponse]


@router.post("/query", response_model=QueryResponse)
def query_documents(
    payload: QueryRequest,
    request: Request,
) -> QueryResponse:
    """Sanitize the user query, embed it, and search the tenant's vector collection."""
    auth = require_permission("query")(request)
    vector_store: VectorStore = request.app.state.vector_store
    embedder: EmbeddingModel = request.app.state.embedder
    policy: PolicyConfig = request.app.state.policy
    vault: Vault = request.app.state.vault

    candidates = detect(payload.query, use_ner=False)
    session_id = f"{auth.tenant_id}:query"
    session_secret = vault.get_token_hmac_key(session_id, tenant_id=auth.tenant_id)
    policy_res = apply_policy(
        payload.query,
        candidates,
        policy,
        session_id=session_id,
        tenant_id=auth.tenant_id,
        session_secret=session_secret,
        vault=vault,
    )
    query_vec = embedder.embed([policy_res.text])[0]
    hits = vector_store.search(auth.tenant_id, query_vec, limit=payload.limit)

    return QueryResponse(
        sanitized_query=policy_res.text,
        query_entity_counts=policy_res.entity_counts,
        hits=[
            QueryHitResponse(
                doc_id=h.doc_id,
                chunk_index=h.chunk_index,
                text=h.text,
                score=h.score,
                policy_version=h.policy_version,
                entity_counts=h.entity_counts,
            )
            for h in hits
        ],
    )
