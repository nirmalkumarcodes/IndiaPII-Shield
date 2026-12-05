from __future__ import annotations

import os
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.api.audit import router as audit_router
from app.api.auth import ApiKeyStore
from app.api.documents import router as documents_router
from app.api.query import router as query_router
from app.api.rate_limit import RedisRateLimiter
from app.api.sanitize import router as sanitize_router
from app.audit.sink import HashChainedAuditSink
from app.audit.store import AuditStore, InMemoryAuditStore
from app.ingestion.embeddings import EmbeddingModel, HashEmbedder
from app.ingestion.jobs import JobStore
from app.ingestion.vector_store import InMemoryVectorStore, VectorStore
from app.policy.loader import load_default_policy
from app.policy.models import PolicyConfig
from app.vault.base import InMemoryVault, Vault
from app.vault.service import VaultService


def create_app(
    *,
    audit_store: AuditStore | None = None,
    audit_hmac_key: bytes | None = None,
    vault: Vault | None = None,
    job_store: JobStore | None = None,
    vector_store: VectorStore | None = None,
    embedder: EmbeddingModel | None = None,
    policy: PolicyConfig | None = None,
    api_key_store: ApiKeyStore | None = None,
    rate_limiter: RedisRateLimiter | None = None,
    max_body_bytes: int = 1_048_576,
) -> FastAPI:
    """Create the FastAPI application; refuses to start without AUDIT_HMAC_KEY."""
    if audit_hmac_key is not None:
        hmac_key = audit_hmac_key
    else:
        env_key = os.environ.get("AUDIT_HMAC_KEY", "")
        if not env_key:
            raise RuntimeError("AUDIT_HMAC_KEY environment variable must be set")
        hmac_key = env_key.encode("utf-8")

    store = audit_store or InMemoryAuditStore(hmac_key)
    sink = HashChainedAuditSink(store)
    vault_backend = vault or InMemoryVault()
    vault_service = VaultService(vault_backend, audit_sink=sink)

    app = FastAPI(title="IndiaPII Shield", version="0.1.0")
    app.state.audit_store = store
    app.state.audit_hmac_key = hmac_key
    app.state.vault = vault_backend
    app.state.vault_service = vault_service
    app.state.job_store = job_store or JobStore()
    app.state.vector_store = vector_store or InMemoryVectorStore()
    app.state.embedder = embedder or HashEmbedder()
    app.state.policy = policy or load_default_policy()
    app.state.api_key_store = api_key_store or ApiKeyStore(hmac_key)
    app.state.rate_limiter = rate_limiter

    @app.middleware("http")
    async def enforce_payload_limit(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        content_length = request.headers.get("content-length")
        if content_length is not None and int(content_length) > max_body_bytes:
            return JSONResponse(status_code=413, content={"detail": "Payload too large"})
        body = await request.body()
        if len(body) > max_body_bytes:
            return JSONResponse(status_code=413, content={"detail": "Payload too large"})
        return await call_next(request)

    app.include_router(audit_router)
    app.include_router(documents_router)
    app.include_router(query_router)
    app.include_router(sanitize_router)
    return app
