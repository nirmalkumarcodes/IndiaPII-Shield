from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.api.audit import router as audit_router
from app.api.auth import ApiKeyStore
from app.api.documents import router as documents_router
from app.api.proxy import router as proxy_router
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
from app.proxy.providers import MockProvider, OpenAICompatibleProvider, Provider
from app.proxy.resilience import CircuitBreaker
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
    llm_provider: Provider | None = None,
    max_body_bytes: int = 1_048_576,
    max_proxy_concurrency: int = 32,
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

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app: FastAPI):  # type: ignore[no-untyped-def]
        try:
            from starlette.concurrency import run_in_threadpool
            from app.detection.pipeline import detect

            await run_in_threadpool(detect, "warmup", use_ner=True)
        except Exception:
            pass
        yield

    app = FastAPI(title="IndiaPII Shield", version="1.1.0", lifespan=lifespan)
    app.state.audit_store = store
    app.state.audit_hmac_key = hmac_key
    app.state.vault = vault_backend
    app.state.vault_service = vault_service
    app.state.job_store = job_store or JobStore()
    app.state.vector_store = vector_store or InMemoryVectorStore()
    app.state.embedder = embedder or HashEmbedder()
    app.state.policy = policy or load_default_policy()
    if api_key_store is not None:
        key_store = api_key_store
    else:
        key_store = ApiKeyStore(hmac_key)
        raw_keys_json = os.environ.get("API_KEYS_JSON", "").strip()
        if raw_keys_json:
            entries = json.loads(raw_keys_json)
            if not isinstance(entries, list):
                raise RuntimeError("API_KEYS_JSON must be a JSON list")
            for entry in entries:
                key_store.register_key(
                    str(entry["key"]),
                    tenant_id=str(entry["tenant_id"]),
                    permissions=frozenset(str(p) for p in entry["permissions"]),
                    role=str(entry.get("role", "pii-processor")),
                )

    app.state.api_key_store = key_store
    app.state.rate_limiter = rate_limiter
    if llm_provider is not None:
        app.state.llm_provider = llm_provider
    elif os.environ.get("LLM_PROVIDER", "mock").lower() == "mock":
        app.state.llm_provider = MockProvider()
    else:
        app.state.llm_provider = OpenAICompatibleProvider(
            base_url=os.environ.get("LLM_PROVIDER_BASE_URL", "https://api.openai.com"),
            api_key=os.environ.get("LLM_PROVIDER_API_KEY", ""),
        )
    app.state.proxy_circuit_breaker = CircuitBreaker()
    app.state.proxy_semaphore = asyncio.Semaphore(max_proxy_concurrency)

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
    app.include_router(proxy_router)
    app.include_router(query_router)
    app.include_router(sanitize_router)
    return app
