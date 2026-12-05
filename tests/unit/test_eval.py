import json
from pathlib import Path

import pytest

from app.detection.models import Candidate
from eval.run_eval import (
    SpanRecord,
    evaluate_jsonl,
    evaluate_records,
    format_markdown_table,
    main,
    match_spans_partial,
    match_spans_strict,
)


def test_match_spans_strict_and_partial() -> None:
    gold = [SpanRecord("PAN", 10, 20), SpanRecord("PHONE", 30, 40)]
    pred = [SpanRecord("PAN", 10, 20), SpanRecord("PHONE", 27, 40)]

    assert match_spans_strict([pred[0]], [gold[0]]) == (1, 0, 0)
    assert match_spans_strict([pred[1]], [gold[1]]) == (0, 1, 1)

    assert match_spans_partial([pred[0]], [gold[0]]) == (1, 0, 0)
    assert match_spans_partial([pred[1]], [gold[1]]) == (1, 0, 0)


def test_partial_matching_is_one_to_one() -> None:
    gold = [SpanRecord("AADHAAR", 0, 12)]
    preds = [SpanRecord("AADHAAR", 0, 6), SpanRecord("AADHAAR", 6, 12)]
    tp, fp, fn = match_spans_partial(preds, gold)
    assert (tp, fp, fn) == (1, 1, 0)


def test_evaluate_records_tracks_leak_rate_and_hard_negatives() -> None:
    records: list[dict[str, object]] = [
        {
            "id": "synthetic-1",
            "text": "PAN ABCPK0000F IFSC DEMO0TEST01 ref 000000000000",
            "entities": [
                {"entity_type": "PAN", "start": 4, "end": 14},
                {"entity_type": "IFSC", "start": 20, "end": 31},
            ],
            "hard_negatives": [{"kind": "non_aadhaar_12digit", "start": 36, "end": 48}],
        }
    ]

    def fake_detector(_text: str) -> list[Candidate]:
        return [
            Candidate("PAN", 4, 14, 0.95, "context"),
            Candidate("AADHAAR", 36, 48, 0.90, "checksum"),
        ]

    report = evaluate_records(records, dataset_name="toy.jsonl", detector=fake_detector)
    assert report.strict["PAN"].f1 == 1.0
    assert report.strict["PAN"].leak_rate == 0.0
    assert report.strict["IFSC"].leak_rate == 1.0
    assert report.strict["AADHAAR"].fp == 1
    assert report.strict["MICRO_AVG"].precision == 0.5
    assert report.strict["MICRO_AVG"].recall == 0.5
    assert report.strict["MICRO_AVG"].leak_rate == 0.5
    assert report.hard_negatives_total == 1
    assert report.hard_negatives_flagged == 1


def test_evaluate_jsonl_writes_markdown_and_prints_no_pii(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    jsonl_path = tmp_path / "mini.jsonl"
    md_path = tmp_path / "evaluation.md"
    record = {
        "id": "mini-1",
        "text": "UPI demo_10@okdemo and ref ORD-2026-000001",
        "entities": [{"entity_type": "UPI_ID", "start": 4, "end": 18}],
        "hard_negatives": [{"kind": "order_id", "start": 27, "end": 42}],
    }
    jsonl_path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    from app.detection.pipeline import detect

    def detector_no_ner(text: str) -> list[Candidate]:
        return detect(text, use_ner=False)

    report = evaluate_jsonl(jsonl_path, detector=detector_no_ner)
    assert report.strict["UPI_ID"].f1 == 1.0
    assert report.strict["UPI_ID"].leak_rate == 0.0
    assert report.hard_negatives_flagged == 0

    table = format_markdown_table(report)
    assert "| UPI_ID | 1 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |" in table

    exit_code = main(["--input", str(jsonl_path), "--output-md", str(md_path)])
    assert exit_code == 0
    assert md_path.exists()
    assert "Strict Leak" in md_path.read_text(encoding="utf-8")

    stdout = capsys.readouterr().out
    assert "MICRO_AVG" in stdout
    assert "demo_10@okdemo" not in stdout
