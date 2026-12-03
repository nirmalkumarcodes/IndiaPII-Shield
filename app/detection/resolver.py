from __future__ import annotations

from collections.abc import Sequence

from app.detection.models import Candidate


def overlaps(a: Candidate, b: Candidate) -> bool:
    """Return True when two half-open spans share at least one character."""
    return min(a.end, b.end) > max(a.start, b.start)


def resolve_overlaps(candidates: Sequence[Candidate]) -> list[Candidate]:
    """Select non-overlapping spans, preferring higher confidence then longer span."""
    ranked = sorted(
        candidates,
        key=lambda c: (-c.confidence, -(c.end - c.start), c.start, c.entity_type),
    )
    selected: list[Candidate] = []
    for candidate in ranked:
        if any(overlaps(candidate, kept) for kept in selected):
            continue
        selected.append(candidate)

    selected.sort(key=lambda c: (c.start, c.end, c.entity_type))
    return selected
