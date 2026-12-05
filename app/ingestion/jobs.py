from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Literal

JobStatus = Literal["queued", "processing", "completed", "dead_letter"]


@dataclass
class IngestJob:
    """Idempotent ingestion job state (stores metadata/counts only, never raw PII)."""

    doc_id: str
    tenant_id: str
    idempotency_key: str
    filename: str
    status: JobStatus = "queued"
    attempts: int = 0
    max_retries: int = 3
    chunk_count: int = 0
    entity_counts: dict[str, int] = field(default_factory=dict)
    last_error: str | None = None


class JobStore:
    """In-memory idempotent job tracker with retry accounting and a dead-letter queue."""

    def __init__(self, *, max_retries: int = 3) -> None:
        self._max_retries = max_retries
        self._jobs: dict[str, IngestJob] = {}
        self._idempotency_index: dict[tuple[str, str], str] = {}
        self._dlq: list[str] = []

    def submit(
        self,
        *,
        tenant_id: str,
        idempotency_key: str,
        filename: str,
    ) -> tuple[IngestJob, bool]:
        """Create a job or return the existing job if ``(tenant_id, idempotency_key)`` exists."""
        key = (tenant_id, idempotency_key)
        existing_id = self._idempotency_index.get(key)
        if existing_id is not None:
            return self._jobs[existing_id], False

        doc_id = f"doc_{uuid.uuid4().hex[:12]}"
        job = IngestJob(
            doc_id=doc_id,
            tenant_id=tenant_id,
            idempotency_key=idempotency_key,
            filename=filename,
            max_retries=self._max_retries,
        )
        self._jobs[doc_id] = job
        self._idempotency_index[key] = doc_id
        return job, True

    def get(self, doc_id: str) -> IngestJob | None:
        return self._jobs.get(doc_id)

    def mark_processing(self, doc_id: str) -> None:
        job = self._jobs[doc_id]
        job.status = "processing"
        job.attempts += 1

    def mark_completed(
        self,
        doc_id: str,
        *,
        chunk_count: int,
        entity_counts: dict[str, int],
    ) -> None:
        job = self._jobs[doc_id]
        job.status = "completed"
        job.chunk_count = chunk_count
        job.entity_counts = dict(entity_counts)
        job.last_error = None

    def mark_failed(self, doc_id: str, error_type: str) -> bool:
        """Record failure; move to DLQ if retries exhausted. Returns True if moved to DLQ."""
        job = self._jobs[doc_id]
        job.last_error = error_type
        if job.attempts >= job.max_retries:
            job.status = "dead_letter"
            if doc_id not in self._dlq:
                self._dlq.append(doc_id)
            return True
        job.status = "queued"
        return False

    def dlq_ids(self) -> list[str]:
        return list(self._dlq)
