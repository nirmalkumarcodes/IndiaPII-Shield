from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig, RecognizerRuleConfig
from app.detection.pipeline import detect
from app.detection.recognizers import (
    AadhaarRecognizer,
    EmailRecognizer,
    GstinRecognizer,
    IfscRecognizer,
    PanRecognizer,
    PhoneRecognizer,
    UpiRecognizer,
)
from app.detection.validators import gstin_check_char, verhoeff_check_digit


def test_aadhaar_recognizer_handles_obfuscation_and_devanagari() -> None:
    aadhaar = "20000000000" + verhoeff_check_digit("20000000000")
    raw = f"मेरा आधार २०००\u200b-{aadhaar[4:8]}-{aadhaar[8:]} है"
    hits = AadhaarRecognizer().find(raw)
    assert len(hits) == 1
    hit = hits[0]
    assert hit.entity_type == "AADHAAR"
    assert hit.source == "context"
    assert hit.confidence > 0.90
    assert raw[hit.start : hit.end] == f"२०००\u200b-{aadhaar[4:8]}-{aadhaar[8:]}"


def test_pan_recognizer_and_context_boost() -> None:
    plain = "Code abcpk0000f submitted"
    plain_hits = PanRecognizer().find(plain)
    assert len(plain_hits) == 1
    assert plain_hits[0].source == "regex"
    assert plain[plain_hits[0].start : plain_hits[0].end] == "abcpk0000f"

    with_ctx = "PAN: ABCPK0000F verified"
    ctx_hits = PanRecognizer().find(with_ctx)
    assert len(ctx_hits) == 1
    assert ctx_hits[0].source == "context"
    assert ctx_hits[0].confidence > plain_hits[0].confidence


def test_gstin_recognizer_does_not_leak_embedded_pan() -> None:
    stub = "27AAACP0000A1Z"
    gstin = stub + gstin_check_char(stub)
    raw = f"GSTIN {gstin} active"
    direct_hits = GstinRecognizer().find(raw)
    assert len(direct_hits) == 1
    assert direct_hits[0].entity_type == "GSTIN"
    hits = detect(raw)
    assert len(hits) == 1
    assert hits[0].entity_type == "GSTIN"
    assert hits[0].source == "context"
    assert raw[hits[0].start : hits[0].end] == gstin


def test_ifsc_recognizer() -> None:
    raw = "Bank IFSC: demo0test01"
    hits = IfscRecognizer().find(raw)
    assert len(hits) == 1
    assert hits[0].entity_type == "IFSC"
    assert hits[0].source == "context"
    assert raw[hits[0].start : hits[0].end] == "demo0test01"


def test_upi_recognizer_excludes_emails_and_keeps_trailing_period_clean() -> None:
    raw = "Mail user@example.com or pay demo.123@okdemo."
    hits = UpiRecognizer().find(raw)
    assert len(hits) == 1
    assert hits[0].entity_type == "UPI_ID"
    assert raw[hits[0].start : hits[0].end] == "demo.123@okdemo"


def test_email_recognizer_and_pipeline_separation_from_upi() -> None:
    raw = "Email: demo.user+kyc@example.co.in. UPI: demo_10@okdemo."
    email_hits = EmailRecognizer().find(raw)
    assert len(email_hits) == 1
    assert email_hits[0].entity_type == "EMAIL"
    assert email_hits[0].source == "context"
    assert raw[email_hits[0].start : email_hits[0].end] == "demo.user+kyc@example.co.in"

    # Invalid emails should not match
    assert EmailRecognizer().find("bad@example..com or missing-tld@localhost") == []

    all_hits = detect(raw)
    assert [(h.entity_type, raw[h.start : h.end]) for h in all_hits] == [
        ("EMAIL", "demo.user+kyc@example.co.in"),
        ("UPI_ID", "demo_10@okdemo"),
    ]


def test_phone_recognizer_formats_and_non_collision_with_aadhaar() -> None:
    aadhaar = "60000000000" + verhoeff_check_digit("60000000000")
    raw = f"Aadhaar {aadhaar} | Callback +91 90000-00000"
    hits = detect(raw)
    assert [(h.entity_type, raw[h.start : h.end]) for h in hits] == [
        ("AADHAAR", aadhaar),
        ("PHONE", "+91 90000-00000"),
    ]
    assert PhoneRecognizer().find("Ref AWB9000000000 and 5000000000") == []


def test_custom_config_overrides_confidence_and_keywords() -> None:
    custom_rules = dict(DEFAULT_DETECTION_CONFIG.rules)
    custom_rules["PAN"] = RecognizerRuleConfig(
        base_confidence=0.60,
        context_boost=0.25,
        base_source="regex",
        context_keywords=("taxid",),
    )
    custom_cfg = DetectionConfig(
        context_window_chars=20,
        max_confidence=0.95,
        rules=custom_rules,
    )
    hits = detect("taxid ABCPK0000F", config=custom_cfg)
    assert len(hits) == 1
    assert hits[0].confidence == 0.85
    assert hits[0].source == "context"
