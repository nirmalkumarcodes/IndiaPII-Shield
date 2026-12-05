from __future__ import annotations

import math
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams


@dataclass(frozen=True)
class VectorChunk:
    """Sanitized chunk + metadata stored in a tenant's vector collection (no raw PII)."""

    doc_id: str
    chunk_index: int
    text: str
    vector: list[float]
    policy_version: int
    entity_counts: dict[str, int]


@dataclass(frozen=True)
class SearchHit:
    """Sanitized search result returned from a tenant collection."""

    doc_id: str
    chunk_index: int
    text: str
    score: float
    policy_version: int
    entity_counts: dict[str, int]


def tenant_collection_name(tenant_id: str) -> str:
    """Return isolated Qdrant collection name for a tenant."""
    safe = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in tenant_id)
    return f"tenant_{safe}_docs"


class VectorStore(Protocol):
    """Per-tenant vector store interface."""

    def upsert_chunks(self, tenant_id: str, chunks: Sequence[VectorChunk]) -> None: ...

    def search(
        self,
        tenant_id: str,
        query_vector: Sequence[float],
        *,
        limit: int = 5,
    ) -> list[SearchHit]: ...


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


class InMemoryVectorStore:
    """In-memory per-tenant vector store for unit tests."""

    def __init__(self) -> None:
        self._collections: dict[str, list[VectorChunk]] = {}

    def collection_names(self) -> list[str]:
        return sorted(self._collections)

    def get_collection_payloads(self, tenant_id: str) -> list[dict[str, object]]:
        col = tenant_collection_name(tenant_id)
        return [
            {
                "tenant_id": tenant_id,
                "doc_id": c.doc_id,
                "chunk_index": c.chunk_index,
                "text": c.text,
                "policy_version": c.policy_version,
                "entity_counts": dict(c.entity_counts),
            }
            for c in self._collections.get(col, [])
        ]

    def upsert_chunks(self, tenant_id: str, chunks: Sequence[VectorChunk]) -> None:
        col = tenant_collection_name(tenant_id)
        bucket = self._collections.setdefault(col, [])
        bucket.extend(chunks)

    def search(
        self,
        tenant_id: str,
        query_vector: Sequence[float],
        *,
        limit: int = 5,
    ) -> list[SearchHit]:
        col = tenant_collection_name(tenant_id)
        bucket = self._collections.get(col, [])
        scored = [
            SearchHit(
                doc_id=c.doc_id,
                chunk_index=c.chunk_index,
                text=c.text,
                score=_cosine_similarity(query_vector, c.vector),
                policy_version=c.policy_version,
                entity_counts=dict(c.entity_counts),
            )
            for c in bucket
        ]
        scored.sort(key=lambda h: -h.score)
        return scored[:limit]


class QdrantVectorStore:
    """Qdrant-backed per-tenant vector store storing sanitized chunks and metadata only."""

    def __init__(self, client: QdrantClient, vector_size: int) -> None:
        self._client = client
        self._vector_size = vector_size

    def _ensure_collection(self, collection_name: str) -> None:
        if not self._client.collection_exists(collection_name):
            self._client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=self._vector_size, distance=Distance.COSINE),
            )

    def upsert_chunks(self, tenant_id: str, chunks: Sequence[VectorChunk]) -> None:
        if not chunks:
            return
        col = tenant_collection_name(tenant_id)
        self._ensure_collection(col)
        points = [
            PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{tenant_id}:{c.doc_id}:{c.chunk_index}")),
                vector=c.vector,
                payload={
                    "tenant_id": tenant_id,
                    "doc_id": c.doc_id,
                    "chunk_index": c.chunk_index,
                    "text": c.text,
                    "policy_version": c.policy_version,
                    "entity_counts": dict(c.entity_counts),
                },
            )
            for c in chunks
        ]
        self._client.upsert(collection_name=col, points=points)

    def search(
        self,
        tenant_id: str,
        query_vector: Sequence[float],
        *,
        limit: int = 5,
    ) -> list[SearchHit]:
        col = tenant_collection_name(tenant_id)
        if not self._client.collection_exists(col):
            return []
        response = self._client.query_points(
            collection_name=col,
            query=list(query_vector),
            limit=limit,
        )
        hits: list[SearchHit] = []
        for pt in response.points:
            payload: Mapping[str, object] = pt.payload or {}
            raw_counts = payload.get("entity_counts", {})
            counts = (
                {str(k): int(v) for k, v in raw_counts.items()}
                if isinstance(raw_counts, Mapping)
                else {}
            )
            hits.append(
                SearchHit(
                    doc_id=str(payload.get("doc_id", "")),
                    chunk_index=int(str(payload.get("chunk_index", 0))),
                    text=str(payload.get("text", "")),
                    score=float(pt.score),
                    policy_version=int(str(payload.get("policy_version", 1))),
                    entity_counts=counts,
                )
            )
        return hits
