from app.detection.models import Candidate
from app.detection.resolver import overlaps, resolve_overlaps


def test_overlaps_boundary_conditions() -> None:
    a = Candidate("PAN", start=0, end=10, confidence=0.85, source="regex")
    adjacent = Candidate("PHONE", start=10, end=20, confidence=0.80, source="regex")
    overlapping = Candidate("GSTIN", start=8, end=23, confidence=0.92, source="checksum")

    assert overlaps(a, adjacent) is False
    assert overlaps(a, overlapping) is True


def test_resolve_overlaps_prefers_higher_confidence_then_longer_span() -> None:
    candidates = [
        Candidate(entity_type="PHONE", start=5, end=15, confidence=0.80, source="regex"),
        Candidate(entity_type="AADHAAR", start=3, end=15, confidence=0.98, source="context"),
        Candidate(entity_type="IFSC", start=20, end=31, confidence=0.94, source="context"),
    ]
    resolved = resolve_overlaps(candidates)
    assert [c.entity_type for c in resolved] == ["AADHAAR", "IFSC"]


def test_resolve_overlaps_tie_breaks_by_longer_span() -> None:
    short = Candidate(entity_type="PAN", start=2, end=12, confidence=0.90, source="regex")
    long_span = Candidate(entity_type="GSTIN", start=0, end=15, confidence=0.90, source="checksum")
    resolved = resolve_overlaps([short, long_span])
    assert resolved == [long_span]


def test_resolve_overlaps_structured_id_beats_ner_even_at_lower_confidence() -> None:
    structured = Candidate(entity_type="PAN", start=5, end=15, confidence=0.70, source="regex")
    ner_hit = Candidate(entity_type="PERSON", start=3, end=16, confidence=0.96, source="ner")
    resolved = resolve_overlaps([ner_hit, structured])
    assert resolved == [structured]
