import json
from pathlib import Path

from data.eval.convert_inline import convert_file, main, parse_inline_line


def test_parse_inline_line_multiple_and_repeated_entities() -> None:
    line = "[Aarav](PERSON) met [Aarav](PERSON) in [Mumbai](LOCATION)."
    record = parse_inline_line(line, doc_id="hand_001", lang="en", doc_type="support_chat")

    assert record["id"] == "hand_001"
    assert record["lang"] == "en"
    assert record["doc_type"] == "support_chat"
    text = str(record["text"])
    assert text == "Aarav met Aarav in Mumbai."
    assert "[" not in text and "](" not in text and ")" not in text

    spans = record["spans"]
    assert isinstance(spans, list)
    assert len(spans) == 3
    expected = [("Aarav", "PERSON"), ("Aarav", "PERSON"), ("Mumbai", "LOCATION")]
    for span, (exp_text, exp_type) in zip(spans, expected, strict=True):
        assert text[span["start"] : span["end"]] == exp_text
        assert span["type"] == exp_type


def test_parse_inline_line_with_no_entities() -> None:
    line = "Order ORD-2026-000123 is delivered."
    record = parse_inline_line(line, doc_id="hand_002")
    assert record["text"] == line
    assert record["spans"] == []


def test_convert_file_and_cli_roundtrip(tmp_path: Path) -> None:
    src = tmp_path / "drafts.txt"
    out = tmp_path / "out.jsonl"
    src.write_text(
        "[Rohan](PERSON) lives in [Pune](LOCATION).\n\nNo PII on this line.\n",
        encoding="utf-8",
    )

    written = convert_file(src, out, lang="hinglish", doc_type="kyc_form")
    assert written == 2

    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["text"] == "Rohan lives in Pune."
    assert first["lang"] == "hinglish"
    assert first["doc_type"] == "kyc_form"
    assert first["text"][first["spans"][0]["start"] : first["spans"][0]["end"]] == "Rohan"
    assert first["text"][first["spans"][1]["start"] : first["spans"][1]["end"]] == "Pune"

    second = json.loads(lines[1])
    assert second["spans"] == []

    assert main(["--input", str(src), "--output", str(out)]) == 0
