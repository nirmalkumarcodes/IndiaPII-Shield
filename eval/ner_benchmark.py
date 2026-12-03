from __future__ import annotations

import argparse
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.detection.ner import BackendType, NerRecognizer
from eval.run_eval import DEFAULT_DEV_PATH, evaluate_records

NER_ENTITY_TYPES: tuple[str, ...] = ("PERSON", "LOCATION", "ORG")


@dataclass(frozen=True)
class ModelSpec:
    """Verified NER model entry with backend and license metadata."""

    backend: BackendType
    model_name: str
    license_name: str


BENCHMARK_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(backend="spacy", model_name="en_core_web_sm", license_name="MIT"),
    ModelSpec(
        backend="transformers",
        model_name="Davlan/xlm-roberta-base-ner-hrl",
        license_name="AFL-3.0",
    ),
    ModelSpec(backend="transformers", model_name="ai4bharat/IndicNER", license_name="MIT"),
)


@dataclass(frozen=True)
class NerBenchmarkResult:
    """Per-model NER evaluation metrics and per-document latency statistics."""

    spec: ModelSpec
    total_docs: int
    mean_ms: float
    p50_ms: float
    p95_ms: float
    metrics_by_type: dict[str, tuple[float, float, float]]


def _percentile(sorted_values: Sequence[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, int(round((pct / 100.0) * (len(sorted_values) - 1))))
    return sorted_values[idx]


def benchmark_model(
    spec: ModelSpec,
    records: Sequence[dict[str, object]],
) -> NerBenchmarkResult:
    """Run one NER model over records and collect P/R/F1 and latency per document."""
    recognizer = NerRecognizer(backend=spec.backend, model_name=spec.model_name)
    latencies_ms: list[float] = []

    def timed_detect(text: str) -> list[object]:
        t0 = time.perf_counter()
        hits = recognizer.find(text)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        return list(hits)

    # Warm up model loading outside per-document latency measurement.
    if records:
        recognizer.find(str(records[0]["text"]))
        latencies_ms.clear()

    report = evaluate_records(records, dataset_name=spec.model_name, detector=timed_detect)  # type: ignore[arg-type]
    sorted_lat = sorted(latencies_ms)
    mean_ms = sum(sorted_lat) / len(sorted_lat) if sorted_lat else 0.0

    metrics_by_type: dict[str, tuple[float, float, float]] = {}
    for etype in NER_ENTITY_TYPES:
        if etype in report.partial:
            m = report.partial[etype]
            metrics_by_type[etype] = (m.precision, m.recall, m.f1)
        else:
            metrics_by_type[etype] = (0.0, 0.0, 0.0)

    return NerBenchmarkResult(
        spec=spec,
        total_docs=len(records),
        mean_ms=mean_ms,
        p50_ms=_percentile(sorted_lat, 50.0),
        p95_ms=_percentile(sorted_lat, 95.0),
        metrics_by_type=metrics_by_type,
    )


def format_benchmark_table(results: Sequence[NerBenchmarkResult]) -> str:
    """Format a neutral comparison table across NER models (no winner selected)."""
    lines = [
        "| Model | Backend | License | PERSON (P/R/F1) | LOCATION (P/R/F1) | "
        "ORG (P/R/F1) | Mean ms/doc | p50 ms | p95 ms |",
        "| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |",
    ]
    for res in results:
        p = res.metrics_by_type["PERSON"]
        loc = res.metrics_by_type["LOCATION"]
        org = res.metrics_by_type["ORG"]
        lines.append(
            f"| `{res.spec.model_name}` | {res.spec.backend} | {res.spec.license_name} | "
            f"{p[0]:.3f}/{p[1]:.3f}/{p[2]:.3f} | "
            f"{loc[0]:.3f}/{loc[1]:.3f}/{loc[2]:.3f} | "
            f"{org[0]:.3f}/{org[1]:.3f}/{org[2]:.3f} | "
            f"{res.mean_ms:.2f} | {res.p50_ms:.2f} | {res.p95_ms:.2f} |"
        )
    return "\n".join(lines)


def _load_records(jsonl_path: Path) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    with jsonl_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                records.append(json.loads(stripped))
    return records


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark NER models on the dev split.")
    parser.add_argument("--input", type=Path, default=DEFAULT_DEV_PATH)
    args = parser.parse_args(argv)

    records = _load_records(args.input)
    results = [benchmark_model(spec, records) for spec in BENCHMARK_MODELS]
    print(format_benchmark_table(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
