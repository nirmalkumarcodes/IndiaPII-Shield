import pytest

from app.detection.ner import NerRecognizer, RawNerSpan
from app.detection.pipeline import detect


def test_ner_recognizer_maps_labels_and_sets_source_ner() -> None:
    def fake_predictor(_text: str) -> list[RawNerSpan]:
        return [
            RawNerSpan(label="PER", start=0, end=5, score=0.91),
            RawNerSpan(label="GPE", start=9, end=15, score=0.87),
            RawNerSpan(label="ORG", start=19, end=27, score=0.92),
            RawNerSpan(label="DATE", start=28, end=32, score=0.99),
        ]

    recognizer = NerRecognizer(predictor=fake_predictor)
    hits = recognizer.find("Aarav in Mumbai at AcmeCorp 2026")

    assert [(h.entity_type, h.start, h.end, h.source) for h in hits] == [
        ("PERSON", 0, 5, "ner"),
        ("LOCATION", 9, 15, "ner"),
        ("ORG", 19, 27, "ner"),
    ]
    # ORG is capped at low-priority confidence (0.55)
    assert hits[2].confidence == 0.55


def test_ner_recognizer_can_exclude_org() -> None:
    def fake_predictor(_text: str) -> list[RawNerSpan]:
        return [
            RawNerSpan(label="PERSON", start=0, end=5, score=0.90),
            RawNerSpan(label="ORG", start=9, end=17, score=0.90),
        ]

    recognizer = NerRecognizer(include_org=False, predictor=fake_predictor)
    hits = recognizer.find("Aarav at AcmeCorp")
    assert [h.entity_type for h in hits] == ["PERSON"]


def test_ner_recognizer_handles_empty_text() -> None:
    recognizer = NerRecognizer(predictor=lambda _t: [])
    assert recognizer.find("") == []


@pytest.mark.ner
def test_ner_recognizer_live_spacy_model() -> None:
    recognizer = NerRecognizer(backend="spacy", model_name="en_core_web_sm")
    hits = recognizer.find("Rohan Sharma lives in Bengaluru.")
    assert all(h.source == "ner" for h in hits)


@pytest.mark.parametrize("cue", ["Name:", "Mr.", "Smt.", "S/o"])
def test_person_context_cues_boost_confidence(cue: str) -> None:
    text = f"{cue} Aarav lives in Pune"
    name_start = text.index("Aarav")
    ner = NerRecognizer(
        predictor=lambda _t: [
            RawNerSpan(label="PER", start=name_start, end=name_start + 5, score=0.78)
        ]
    )
    hits = ner.find(text)
    assert len(hits) == 1
    assert hits[0].entity_type == "PERSON"
    assert hits[0].confidence == 0.90


def test_detect_pipeline_combines_structured_ids_and_ner_with_overlap_rules() -> None:
    text = "Name: Aarav, PAN: ABCPK0000F, City: Mumbai"
    aarav_start = text.index("Aarav")
    pan_start = text.index("ABCPK0000F")
    mumbai_start = text.index("Mumbai")

    ner = NerRecognizer(
        predictor=lambda _t: [
            RawNerSpan(label="PER", start=aarav_start, end=aarav_start + 5, score=0.80),
            # Overlapping false-positive NER span on PAN must lose to structured PAN
            RawNerSpan(label="ORG", start=pan_start, end=pan_start + 10, score=0.99),
            RawNerSpan(label="LOC", start=mumbai_start, end=mumbai_start + 6, score=0.85),
        ]
    )
    hits = detect(text, ner_recognizer=ner)
    assert [(h.entity_type, text[h.start : h.end]) for h in hits] == [
        ("PERSON", "Aarav"),
        ("PAN", "ABCPK0000F"),
        ("LOCATION", "Mumbai"),
    ]


@pytest.mark.parametrize("cue", ["Name:", "Mr.", "Smt.", "S/o"])
def test_person_context_cues_boost_confidence(cue: str) -> None:
    text = f"{cue} Aarav lives in Pune"
    name_start = text.index("Aarav")
    ner = NerRecognizer(
        predictor=lambda _t: [RawNerSpan(label="PER", start=name_start, end=name_start + 5, score=0.78)]
    )
    hits = ner.find(text)
    assert len(hits) == 1
    assert hits[0].entity_type == "PERSON"
    assert hits[0].confidence == 0.90


def test_detect_pipeline_combines_structured_ids_and_ner_with_overlap_rules() -> None:
    text = "Name: Aarav, PAN: ABCPK0000F, City: Mumbai"
    aarav_start = text.index("Aarav")
    pan_start = text.index("ABCPK0000F")
    mumbai_start = text.index("Mumbai")

    ner = NerRecognizer(
        predictor=lambda _t: [
            RawNerSpan(label="PER", start=aarav_start, end=aarav_start + 5, score=0.80),
            # Overlapping false-positive NER span on PAN must lose to structured PAN
            RawNerSpan(label="ORG", start=pan_start, end=pan_start + 10, score=0.99),
            RawNerSpan(label="LOC", start=mumbai_start, end=mumbai_start + 6, score=0.85),
        ]
    )
    hits = detect(text, ner_recognizer=ner)
    assert [(h.entity_type, text[h.start : h.end]) for h in hits] == [
        ("PERSON", "Aarav"),
        ("PAN", "ABCPK0000F"),
        ("LOCATION", "Mumbai"),
    ]
