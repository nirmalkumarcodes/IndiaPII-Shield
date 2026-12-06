from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.ner import NerRecognizer
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers import (
    AadhaarRecognizer,
    AadhaarVidRecognizer,
    BankAccountRecognizer,
    CardRecognizer,
    DobRecognizer,
    EmailRecognizer,
    GstinRecognizer,
    IfscRecognizer,
    PanRecognizer,
    PassportRecognizer,
    PhoneRecognizer,
    PinCodeRecognizer,
    UpiRecognizer,
    VehicleRegRecognizer,
    VoterIdRecognizer,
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
        AadhaarVidRecognizer(config),
        GstinRecognizer(config),
        CardRecognizer(config),
        PanRecognizer(config),
        IfscRecognizer(config),
        EmailRecognizer(config),
        UpiRecognizer(config),
        PhoneRecognizer(config),
        BankAccountRecognizer(config),
        PinCodeRecognizer(config),
        DobRecognizer(config),
        VoterIdRecognizer(config),
        PassportRecognizer(config),
        VehicleRegRecognizer(config),
    )


DEFAULT_RECOGNIZERS: tuple[_NormalizedRecognizer, ...] = build_default_recognizers()


def detect(
    text: str,
    *,
    config: DetectionConfig = DEFAULT_DETECTION_CONFIG,
    recognizers: Sequence[_NormalizedRecognizer] | None = None,
    ner_recognizer: NerRecognizer | None = None,
    use_ner: bool = True,
) -> list[Candidate]:
    """Normalize text once, run all recognizers + optional NER, and resolve overlaps."""
    norm = normalize(text)
    active = recognizers if recognizers is not None else build_default_recognizers(config)
    raw_candidates: list[Candidate] = []
    for recognizer in active:
        raw_candidates.extend(recognizer.find_normalized(norm))

    if use_ner:
        ner = ner_recognizer if ner_recognizer is not None else NerRecognizer(config=config)
        try:
            raw_candidates.extend(ner.find(text))
        except ImportError:
            # Optional .[ner] dependencies not installed; keep structured detection running.
            if ner_recognizer is not None:
                raise

    return resolve_overlaps(raw_candidates)


def detect_batch(
    texts: Sequence[str],
    *,
    config: DetectionConfig = DEFAULT_DETECTION_CONFIG,
    recognizers: Sequence[_NormalizedRecognizer] | None = None,
    ner_recognizer: NerRecognizer | None = None,
    use_ner: bool = True,
) -> list[list[Candidate]]:
    """Run structured detection + batched NER across multiple texts."""
    if not texts:
        return []
    active = recognizers if recognizers is not None else build_default_recognizers(config)
    per_text_candidates: list[list[Candidate]] = []
    for text in texts:
        norm = normalize(text)
        cands: list[Candidate] = []
        for recognizer in active:
            cands.extend(recognizer.find_normalized(norm))
        per_text_candidates.append(cands)

    if use_ner:
        ner = ner_recognizer if ner_recognizer is not None else NerRecognizer(config=config)
        try:
            ner_batches = ner.find_batch(texts)
            for idx, ner_cands in enumerate(ner_batches):
                per_text_candidates[idx].extend(ner_cands)
        except ImportError:
            if ner_recognizer is not None:
                raise

    return [resolve_overlaps(cands) for cands in per_text_candidates]
