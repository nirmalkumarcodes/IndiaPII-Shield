from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers import (
    AadhaarRecognizer,
    EmailRecognizer,
    GstinRecognizer,
    IfscRecognizer,
    PanRecognizer,
    PhoneRecognizer,
    UpiRecognizer,
)
from app.detection.resolver import resolve_overlaps


class _NormalizedRecognizer(Protocol):
    entity_type: str

    def find_normalized(self, norm: NormalizedText) -> list[Candidate]: ...


def build_default_recognizers(
    config: DetectionConfig = DEFAULT_DETECTION_CONFIG,
) -> tuple[_NormalizedRecognizer, ...]:
    """Build the default ordered recognizer tuple from config."""
    return (
        AadhaarRecognizer(config),
        GstinRecognizer(config),
        PanRecognizer(config),
        IfscRecognizer(config),
        EmailRecognizer(config),
        UpiRecognizer(config),
        PhoneRecognizer(config),
    )


DEFAULT_RECOGNIZERS: tuple[_NormalizedRecognizer, ...] = build_default_recognizers()


def detect(
    text: str,
    *,
    config: DetectionConfig = DEFAULT_DETECTION_CONFIG,
    recognizers: Sequence[_NormalizedRecognizer] | None = None,
) -> list[Candidate]:
    """Normalize text once, run all recognizers, and resolve overlapping spans."""
    norm = normalize(text)
    active = recognizers if recognizers is not None else build_default_recognizers(config)
    raw_candidates: list[Candidate] = []
    for recognizer in active:
        raw_candidates.extend(recognizer.find_normalized(norm))
    return resolve_overlaps(raw_candidates)
