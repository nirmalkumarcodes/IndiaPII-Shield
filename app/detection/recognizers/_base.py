from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from app.detection.config import RecognizerRuleConfig
from app.detection.models import Candidate, SourceType
from app.detection.normalize import NormalizedText


def has_context_keyword(
    normalized_text: str,
    start: int,
    end: int,
    keywords: Iterable[str],
    *,
    window: int,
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
    rule: RecognizerRuleConfig,
    window: int,
    max_confidence: float,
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
        has_context = has_context_keyword(
            norm.text,
            start,
            end,
            rule.context_keywords,
            window=window,
        )
        if rule.require_context and not has_context:
            continue

        confidence = rule.base_confidence
        source: SourceType = rule.base_source
        if has_context:
            confidence = min(max_confidence, round(rule.base_confidence + rule.context_boost, 4))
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
