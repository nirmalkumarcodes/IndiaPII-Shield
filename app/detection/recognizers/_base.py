from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from app.detection.models import Candidate, SourceType
from app.detection.normalize import NormalizedText

_CONTEXT_WINDOW_CHARS = 50


def has_context_keyword(
    normalized_text: str,
    start: int,
    end: int,
    keywords: Iterable[str],
    *,
    window: int = _CONTEXT_WINDOW_CHARS,
) -> bool:
    """Check whether any domain keyword appears near a candidate span."""
    left = max(0, start - window)
    right = min(len(normalized_text), end + window)
    snippet = normalized_text[left:right].lower()
    return any(keyword in snippet for keyword in keywords)


def find_regex_candidates(
    norm: NormalizedText,
    *,
    entity_type: str,
    pattern: re.Pattern[str],
    base_confidence: float,
    base_source: SourceType,
    context_keywords: Iterable[str],
    context_boost: float,
    validator: Callable[[str], bool] | None = None,
) -> list[Candidate]:
    """Run a compiled pattern + optional validator + context boost over normalized text.

    Centralizing this flow keeps every recognizer consistent and ensures all
    returned spans are mapped back to original-text indices via ``norm``.
    """
    candidates: list[Candidate] = []
    for match in pattern.finditer(norm.text):
        matched = match.group(0)
        if validator is not None and not validator(matched):
            continue

        start, end = match.span()
        confidence = base_confidence
        source: SourceType = base_source
        if has_context_keyword(norm.text, start, end, context_keywords):
            confidence = min(0.99, round(base_confidence + context_boost, 4))
            source = "context"

        orig_start, orig_end = norm.to_original_span(start, end)
        candidates.append(
            Candidate(
                entity_type=entity_type,
                start=orig_start,
                end=orig_end,
                confidence=confidence,
                source=source,
            )
        )
    return candidates
