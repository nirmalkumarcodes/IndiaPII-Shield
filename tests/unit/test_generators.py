import json
import random
from pathlib import Path

import pytest
from faker import Faker

from app.detection.normalize import normalize
from app.detection.validators import (
    is_valid_aadhaar,
    is_valid_card_number,
    is_valid_gstin,
    is_valid_ifsc,
    is_valid_indian_mobile,
    is_valid_pan,
    is_valid_verhoeff,
)
from data.generators.entities import (
    generate_entity,
    generate_hard_negative,
    generate_non_aadhaar_12digit,
)
from data.generators.generate import (
    SPLIT_SEEDS,
    generate_all_splits,
    generate_split,
    main,
)


def _assert_valid_entity(entity_type: str, value: str) -> None:
    if entity_type == "AADHAAR":
        assert is_valid_aadhaar(value) is True
    elif entity_type == "PAN":
        assert is_valid_pan(value) is True
    elif entity_type == "GSTIN":
        assert is_valid_gstin(value) is True
    elif entity_type == "IFSC":
        assert is_valid_ifsc(value) is True
    elif entity_type == "PHONE":
        assert is_valid_indian_mobile(value) is True
    elif entity_type == "UPI_ID":
        local, sep, domain = value.partition("@")
        assert sep == "@"
        assert len(local) >= 2
        assert len(domain) >= 3
    elif entity_type == "CARD_NUMBER":
        assert is_valid_card_number(value) is True
    elif entity_type == "AADHAAR_VID":
        digits = value.replace(" ", "").replace("-", "")
        assert len(digits) == 16 and is_valid_verhoeff(digits) is True
    elif entity_type in {"BANK_ACCOUNT", "PIN_CODE", "DOB", "VOTER_ID", "PASSPORT", "VEHICLE_REG"}:
        assert len(value) >= 6
    else:
        raise AssertionError(f"Unexpected entity type: {entity_type}")


def test_generated_canonical_entities_pass_validators() -> None:
    rng = random.Random(42)
    faker = Faker("en_IN")
    faker.seed_instance(42)

    for entity_type in ("AADHAAR", "PAN", "GSTIN", "IFSC", "UPI_ID", "PHONE"):
        for _ in range(25):
            value = generate_entity(entity_type, rng, faker)
            _assert_valid_entity(entity_type, value)


def test_hard_negatives_fail_strict_validators() -> None:
    rng = random.Random(99)
    for _ in range(50):
        non_aadhaar = generate_non_aadhaar_12digit(rng)
        assert len(non_aadhaar) == 12
        assert non_aadhaar.isdigit()
        assert is_valid_aadhaar(non_aadhaar) is False

    for kind in ("order_id", "tracking_number", "date", "utr_ref", "pin_code"):
        got_kind, value = generate_hard_negative(rng, kind=kind)
        assert got_kind == kind
        assert is_valid_aadhaar(value) is False
        assert is_valid_pan(value) is False
        assert is_valid_gstin(value) is False
        assert is_valid_ifsc(value) is False


def test_generate_split_span_alignment_coverage_and_normalization() -> None:
    docs = generate_split("dev", count=42, seed=SPLIT_SEEDS["dev"])
    assert len(docs) == 42

    domains = {doc.domain for doc in docs}
    languages = {doc.language for doc in docs}
    assert domains == {"bank_statement", "kyc_form", "support_chat"}
    assert languages == {"en", "hi", "hinglish"}

    seen_entity_types: set[str] = set()
    has_empty_pii_doc = False

    for doc in docs:
        if not doc.entities:
            has_empty_pii_doc = True

        occupied: list[tuple[int, int]] = []
        for span in doc.entities:
            seen_entity_types.add(span.entity_type)
            assert 0 <= span.start < span.end <= len(doc.text)
            assert doc.text[span.start : span.end] == span.text
            _assert_valid_entity(span.entity_type, span.canonical)

            # Surface variations must remain valid after text normalization
            norm_surface = normalize(span.text).text
            _assert_valid_entity(span.entity_type, norm_surface)
            occupied.append((span.start, span.end))

        for hn in doc.hard_negatives:
            assert 0 <= hn.start < hn.end <= len(doc.text)
            assert doc.text[hn.start : hn.end] == hn.text
            occupied.append((hn.start, hn.end))

        occupied.sort()
        for prev, curr in zip(occupied, occupied[1:], strict=False):
            assert prev[1] <= curr[0]

    assert {
        "AADHAAR",
        "PAN",
        "GSTIN",
        "IFSC",
        "UPI_ID",
        "PHONE",
        "CARD_NUMBER",
        "AADHAAR_VID",
        "BANK_ACCOUNT",
        "PIN_CODE",
        "DOB",
        "VOTER_ID",
        "PASSPORT",
        "VEHICLE_REG",
    }.issubset(seen_entity_types)
    assert has_empty_pii_doc is True


def test_fixed_seed_reproducibility_and_split_isolation() -> None:
    first = generate_split("train", count=20, seed=SPLIT_SEEDS["train"])
    second = generate_split("train", count=20, seed=SPLIT_SEEDS["train"])
    assert first == second

    held_out = generate_split("test", count=20, seed=SPLIT_SEEDS["test"])
    assert [doc.text for doc in first] != [doc.text for doc in held_out]


def test_generate_all_splits_writes_valid_jsonl_and_quiet_cli(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    written = generate_all_splits(
        tmp_path,
        counts={"train": 14, "dev": 14, "test": 14},
    )
    assert set(written) == {"train", "dev", "test"}

    for split_name, path in written.items():
        lines = path.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 14
        for line in lines:
            record = json.loads(line)
            assert record["split"] == split_name
            text = record["text"]
            for ent in record["entities"]:
                assert text[ent["start"] : ent["end"]] == ent["text"]
            for hn in record["hard_negatives"]:
                assert text[hn["start"] : hn["end"]] == hn["text"]

    exit_code = main(
        [
            "--output-dir",
            str(tmp_path),
            "--train-count",
            "5",
            "--dev-count",
            "5",
            "--test-count",
            "5",
        ]
    )
    assert exit_code == 0
    captured = capsys.readouterr().out
    assert "Generated train: 5 synthetic docs" in captured
    assert "@" not in captured
