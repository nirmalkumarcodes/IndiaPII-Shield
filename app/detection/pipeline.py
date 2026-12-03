from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers import (
    AadhaarRecognizer,
    GstinRecognizer,
    IfscRecognizer,
    PanRecognizer,
    PhoneRecognizer,
    UpiRecognizer,
)


class _NormalizedRecognizer(Protocol):
    entity_type: str

    def find_normalized(self, norm: NormalizedText) -> list[Candidate]: ...


DEFAULT_RECOGNIZERS: tuple[_NormalizedRecognizer, ...] = (
    AadhaarRecognizer(),
    GstinRecognizer(),
    PanRecognizer(),
    IfscRecognizer(),
    UpiRecognizer(),
    PhoneRecognizer(),
)


def _overlaps(a: Candidate, b: Candidate) -> bool:
    return min(a.end, b.end) > max(a.start, b.start)


def resolve_overlaps(candidates: Sequence[Candidate]) -> list[Candidate]:
    """Keep non-overlapping spans, preferring higher confidence then longer span."""
    ranked = sorted(
        candidates,
        key=lambda c: (-c.confidence, -(c.end - c.start), c.start, c.entity_type),
    )
    selected: list[Candidate] = []
    for candidate in ranked:
        if any(_overlaps(candidate, kept) for kept in selected):
            continue
        selected.append(candidate)

    selected.sort(key=lambda c: (c.start, c.end, c.entity_type))
    return selected


def detect(
    text: str,
    recognizers: Sequence[_NormalizedRecognizer] = DEFAULT_RECOGNIZERS,
) -> list[Candidate]:
    """Normalize text once, run all recognizers, and resolve overlapping spans."""
    norm = normalize(text)
    raw_candidates: list[Candidate] = []
    for recognizer in recognizers:
        raw_candidates.extend(recognizer.find_normalized(norm))
    return resolve_overlaps(raw_candidates)
