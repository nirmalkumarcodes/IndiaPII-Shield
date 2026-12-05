from __future__ import annotations

from dataclasses import dataclass

from app.detection.pipeline import detect
from app.policy.engine import apply_policy
from app.policy.models import PolicyConfig
from app.vault.base import Vault


@dataclass(frozen=True)
class SanitizedChunks:
    """Sanitized chunks and aggregate entity counts (never stores raw PII)."""

    chunks: tuple[str, ...]
    entity_counts: dict[str, int]
    tokens_created: int


def chunk_text(text: str, *, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Split text into overlapping character chunks."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")
    if not text:
        return []

    chunks: list[str] = []
    step = chunk_size - overlap
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end])
        if end == len(text):
            break
        start += step
    return chunks


def sanitize_and_chunk(
    raw_text: str,
    policy: PolicyConfig,
    *,
    session_id: str,
    session_secret: bytes,
    vault: Vault | None = None,
    chunk_size: int = 500,
    overlap: int = 50,
    use_ner: bool = False,
) -> SanitizedChunks:
    """Sanitize full text *before* chunking so boundary-straddling PII is never missed."""
    candidates = detect(raw_text, use_ner=use_ner)
    result = apply_policy(
        raw_text,
        candidates,
        policy,
        session_id=session_id,
        session_secret=session_secret,
        vault=vault,
    )
    chunks = tuple(chunk_text(result.text, chunk_size=chunk_size, overlap=overlap))
    return SanitizedChunks(
        chunks=chunks,
        entity_counts=result.entity_counts,
        tokens_created=result.tokens_created,
    )
