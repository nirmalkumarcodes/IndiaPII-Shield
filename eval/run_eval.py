from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.detection.models import Candidate
from app.detection.pipeline import detect

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEV_PATH = _REPO_ROOT / "data" / "eval" / "dev.jsonl"
DEFAULT_EVAL_DOC_PATH = _REPO_ROOT / "docs" / "evaluation.md"


@dataclass(frozen=True)
class SpanRecord:
    """Minimal ground-truth or predicted span used for evaluation."""

    entity_type: str
    start: int
    end: int


@dataclass(frozen=True)
class EntityMetrics:
    """Aggregate counts and precision/recall/F1/leak-rate metrics for one entity type."""

    entity_type: str
    support: int
    tp: int
    fp: int
    fn: int

    @property
    def precision(self) -> float:
        denom = self.tp + self.fp
        return self.tp / denom if denom > 0 else 0.0

    @property
    def recall(self) -> float:
        denom = self.tp + self.fn
        return self.tp / denom if denom > 0 else 0.0

    @property
    def f1(self) -> float:
        p = self.precision
        r = self.recall
        return (2.0 * p * r / (p + r)) if (p + r) > 0 else 0.0

    @property
    def leak_rate(self) -> float:
        """Fraction of ground-truth spans missed by the detector (FN / (TP + FN))."""
        denom = self.tp + self.fn
        return self.fn / denom if denom > 0 else 0.0


@dataclass(frozen=True)
class EvaluationReport:
    """Full strict and partial evaluation metrics for a dataset split."""

    dataset_name: str
    total_docs: int
    strict: dict[str, EntityMetrics]
    partial: dict[str, EntityMetrics]
    hard_negatives_total: int
    hard_negatives_flagged: int


def _overlap_len(a: SpanRecord, b: SpanRecord) -> int:
    return max(0, min(a.end, b.end) - max(a.start, b.start))


def match_spans_strict(
    predicted: Sequence[SpanRecord],
    gold: Sequence[SpanRecord],
) -> tuple[int, int, int]:
    """Compute (tp, fp, fn) for exact span equality within one document & entity type."""
    remaining_gold = list(gold)
    tp = 0
    for pred in predicted:
        match_idx = next(
            (
                idx
                for idx, g in enumerate(remaining_gold)
                if g.entity_type == pred.entity_type and g.start == pred.start and g.end == pred.end
            ),
            None,
        )
        if match_idx is not None:
            tp += 1
            remaining_gold.pop(match_idx)
    fp = len(predicted) - tp
    fn = len(remaining_gold)
    return tp, fp, fn


def match_spans_partial(
    predicted: Sequence[SpanRecord],
    gold: Sequence[SpanRecord],
) -> tuple[int, int, int]:
    """Compute (tp, fp, fn) using 1-to-1 greedy overlap matching within one document."""
    pairs: list[tuple[int, int, int]] = []
    for p_idx, pred in enumerate(predicted):
        for g_idx, g in enumerate(gold):
            if pred.entity_type != g.entity_type:
                continue
            ov = _overlap_len(pred, g)
            if ov > 0:
                pairs.append((ov, p_idx, g_idx))

    # Greedily pair highest-overlap spans first so each span matches at most once.
    pairs.sort(key=lambda item: (-item[0], item[1], item[2]))
    used_pred: set[int] = set()
    used_gold: set[int] = set()
    for _, p_idx, g_idx in pairs:
        if p_idx in used_pred or g_idx in used_gold:
            continue
        used_pred.add(p_idx)
        used_gold.add(g_idx)

    tp = len(used_pred)
    fp = len(predicted) - tp
    fn = len(gold) - tp
    return tp, fp, fn


def evaluate_records(
    records: Sequence[dict[str, object]],
    *,
    dataset_name: str,
    detector: Callable[[str], Sequence[Candidate]] = detect,
) -> EvaluationReport:
    """Evaluate a sequence of parsed JSONL records against a detector."""
    strict_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    partial_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    hn_total = 0
    hn_flagged = 0

    for record in records:
        text = str(record["text"])
        raw_entities = record.get("entities", [])
        raw_hard_negatives = record.get("hard_negatives", [])
        if not isinstance(raw_entities, list) or not isinstance(raw_hard_negatives, list):
            raise ValueError("Invalid JSONL record structure")

        gold_by_type: dict[str, list[SpanRecord]] = defaultdict(list)
        for ent in raw_entities:
            span = SpanRecord(
                entity_type=str(ent["entity_type"]),
                start=int(ent["start"]),
                end=int(ent["end"]),
            )
            gold_by_type[span.entity_type].append(span)

        preds = detector(text)
        pred_spans = [
            SpanRecord(entity_type=c.entity_type, start=c.start, end=c.end) for c in preds
        ]
        pred_by_type: dict[str, list[SpanRecord]] = defaultdict(list)
        for span in pred_spans:
            pred_by_type[span.entity_type].append(span)

        all_types = set(gold_by_type) | set(pred_by_type)
        for entity_type in all_types:
            g_list = gold_by_type[entity_type]
            p_list = pred_by_type[entity_type]

            s_tp, s_fp, s_fn = match_spans_strict(p_list, g_list)
            strict_counts[entity_type][0] += len(g_list)
            strict_counts[entity_type][1] += s_tp
            strict_counts[entity_type][2] += s_fp
            strict_counts[entity_type][3] += s_fn

            p_tp, p_fp, p_fn = match_spans_partial(p_list, g_list)
            partial_counts[entity_type][0] += len(g_list)
            partial_counts[entity_type][1] += p_tp
            partial_counts[entity_type][2] += p_fp
            partial_counts[entity_type][3] += p_fn

        for hn in raw_hard_negatives:
            hn_total += 1
            hn_span = SpanRecord(
                entity_type=str(hn["kind"]),
                start=int(hn["start"]),
                end=int(hn["end"]),
            )
            if any(_overlap_len(hn_span, p) > 0 for p in pred_spans):
                hn_flagged += 1

    return EvaluationReport(
        dataset_name=dataset_name,
        total_docs=len(records),
        strict=_finalize_metrics(strict_counts),
        partial=_finalize_metrics(partial_counts),
        hard_negatives_total=hn_total,
        hard_negatives_flagged=hn_flagged,
    )


def _finalize_metrics(counts: dict[str, list[int]]) -> dict[str, EntityMetrics]:
    result: dict[str, EntityMetrics] = {}
    tot_sup = tot_tp = tot_fp = tot_fn = 0
    for entity_type in sorted(counts):
        sup, tp, fp, fn = counts[entity_type]
        result[entity_type] = EntityMetrics(
            entity_type=entity_type,
            support=sup,
            tp=tp,
            fp=fp,
            fn=fn,
        )
        tot_sup += sup
        tot_tp += tp
        tot_fp += fp
        tot_fn += fn

    result["MICRO_AVG"] = EntityMetrics(
        entity_type="MICRO_AVG",
        support=tot_sup,
        tp=tot_tp,
        fp=tot_fp,
        fn=tot_fn,
    )
    return result


def evaluate_jsonl(
    jsonl_path: Path,
    *,
    detector: Callable[[str], Sequence[Candidate]] = detect,
) -> EvaluationReport:
    """Load a JSONL evaluation split and compute strict + partial metrics."""
    records: list[dict[str, object]] = []
    with jsonl_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                records.append(json.loads(stripped))
    return evaluate_records(records, dataset_name=jsonl_path.name, detector=detector)


def format_markdown_table(report: EvaluationReport) -> str:
    """Format strict/partial P, R, F1, and leak rate as a zero-PII Markdown table."""
    lines = [
        f"Dataset: `{report.dataset_name}` ({report.total_docs} synthetic documents)",
        f"Hard-negative false positives: `{report.hard_negatives_flagged} / "
        f"{report.hard_negatives_total}`",
        "",
        "| Entity Type | Support | Strict P | Strict R | Strict F1 | Strict Leak | "
        "Partial P | Partial R | Partial F1 | Partial Leak |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    entity_keys = [k for k in report.strict if k != "MICRO_AVG"] + ["MICRO_AVG"]
    for key in entity_keys:
        s = report.strict[key]
        p = report.partial[key]
        lines.append(
            f"| {key} | {s.support} | "
            f"{s.precision:.4f} | {s.recall:.4f} | {s.f1:.4f} | {s.leak_rate:.4f} | "
            f"{p.precision:.4f} | {p.recall:.4f} | {p.f1:.4f} | {p.leak_rate:.4f} |"
        )
    return "\n".join(lines)


def format_evaluation_document(report: EvaluationReport) -> str:
    """Build the full docs/evaluation.md Markdown report for a baseline run."""
    table = format_markdown_table(report)
    return (
        "# Evaluation Baseline (`docs/evaluation.md`)\n\n"
        "## Scope & Methodology\n"
        "- **Pipeline evaluated:** `normalize -> recognizers "
        "(regex + T3 validators + EN/HI/Hinglish context scoring) -> overlap resolver`.\n"
        "- **Config:** Central scoring & context keywords from `app/detection/config.py`.\n"
        "- **Held-out discipline:** `data/eval/test.jsonl` stays untouched during "
        "recognizer development.\n"
        "- **Metric definitions:**\n"
        "  - **Strict match:** Exact `(entity_type, start, end)` equality in "
        "original-text coordinates.\n"
        "  - **Partial match:** 1-to-1 greedy pairing where `entity_type` matches "
        "and spans overlap (`min(end) > max(start)`).\n"
        "  - **Leak rate:** `FN / (TP + FN)` (`1 - Recall`), the fraction of ground-truth "
        "PII spans missed.\n\n"
        "## Week 1 Baseline Results\n\n"
        "Generated by:\n"
        "```bash\n"
        "python -m eval.run_eval --input data/eval/dev.jsonl --output-md docs/evaluation.md\n"
        "```\n\n"
        f"{table}\n\n"
        "## Interpretation & Known Limitations\n"
        "- This Week 1 baseline verifies alignment across character-by-character "
        "normalization, `to_original_span` mapping (Devanagari numerals, zero-width "
        "obfuscation, spacing/hyphens), T3 checksum validation, and overlap resolution.\n"
        "- `EmailRecognizer` is verified in unit tests (`tests/unit/test_recognizers.py`); "
        "`data/eval/dev.jsonl` covers the 6 T4 entity types.\n"
        "- **Not yet covered (Week 2+):** Unstructured natural prose without template cues, "
        "OCR errors, ambiguous numeric entities (bank account numbers, cards, DOBs), "
        "and NER entities (`PERSON`, `LOCATION`, `ORGANIZATION`).\n"
    )


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate Indian PII recognizers on a synthetic JSONL dataset."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_DEV_PATH,
        help="Path to the JSONL evaluation split (default: data/eval/dev.jsonl).",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=None,
        help="Optional path to write the Markdown evaluation report (e.g. docs/evaluation.md).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    report = evaluate_jsonl(args.input)
    print(format_markdown_table(report))
    if args.output_md is not None:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(format_evaluation_document(report), encoding="utf-8")
        print(f"\nSaved evaluation report to {args.output_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
