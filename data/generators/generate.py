from __future__ import annotations

import argparse
import json
import random
from collections.abc import Mapping, Sequence
from pathlib import Path

from faker import Faker

from data.generators.builder import GeneratedDocument, render_template
from data.generators.templates import TEMPLATES

# Distinct fixed seeds keep train, dev, and held-out test splits reproducible and isolated.
SPLIT_SEEDS: dict[str, int] = {
    "train": 1001,
    "dev": 2002,
    "test": 3003,
}

DEFAULT_SPLIT_COUNTS: dict[str, int] = {
    "train": 300,
    "dev": 100,
    "test": 100,
}

DEFAULT_EVAL_DIR = Path(__file__).resolve().parent.parent / "eval"


def generate_split(
    split: str,
    count: int,
    seed: int,
    *,
    allow_obfuscation: bool = True,
) -> list[GeneratedDocument]:
    """Generate a deterministic list of synthetic documents for a single dataset split."""
    if count < 0:
        raise ValueError("Document count must be non-negative")

    rng = random.Random(seed)
    faker = Faker("en_IN")
    faker.seed_instance(seed)

    template_pool = list(TEMPLATES)
    documents: list[GeneratedDocument] = []

    for idx in range(count):
        if idx % len(template_pool) == 0:
            rng.shuffle(template_pool)
        template = template_pool[idx % len(template_pool)]
        doc_id = f"{split}-{idx + 1:04d}"
        doc = render_template(
            template.body,
            doc_id=doc_id,
            split=split,
            domain=template.domain,
            language=template.language,
            rng=rng,
            faker=faker,
            allow_obfuscation=allow_obfuscation,
        )
        documents.append(doc)

    return documents


def write_jsonl(docs: Sequence[GeneratedDocument], output_path: Path) -> None:
    """Write generated documents as UTF-8 JSONL records."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as handle:
        for doc in docs:
            handle.write(json.dumps(doc.to_dict(), ensure_ascii=False) + "\n")


def generate_all_splits(
    output_dir: Path = DEFAULT_EVAL_DIR,
    *,
    counts: Mapping[str, int] | None = None,
    seeds: Mapping[str, int] | None = None,
) -> dict[str, Path]:
    """Generate and persist train, dev, and test JSONL splits under output_dir."""
    resolved_counts = dict(DEFAULT_SPLIT_COUNTS)
    if counts is not None:
        resolved_counts.update(counts)

    resolved_seeds = dict(SPLIT_SEEDS)
    if seeds is not None:
        resolved_seeds.update(seeds)

    written: dict[str, Path] = {}
    for split_name in ("train", "dev", "test"):
        docs = generate_split(
            split_name,
            resolved_counts[split_name],
            resolved_seeds[split_name],
        )
        out_path = output_dir / f"{split_name}.jsonl"
        write_jsonl(docs, out_path)
        written[split_name] = out_path

    return written


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate synthetic Indian PII evaluation splits in JSONL format."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_EVAL_DIR,
        help="Target directory for train.jsonl, dev.jsonl, and test.jsonl.",
    )
    parser.add_argument("--train-count", type=int, default=DEFAULT_SPLIT_COUNTS["train"])
    parser.add_argument("--dev-count", type=int, default=DEFAULT_SPLIT_COUNTS["dev"])
    parser.add_argument("--test-count", type=int, default=DEFAULT_SPLIT_COUNTS["test"])
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    counts = {
        "train": args.train_count,
        "dev": args.dev_count,
        "test": args.test_count,
    }
    written = generate_all_splits(args.output_dir, counts=counts)
    for split_name, path in written.items():
        print(
            f"Generated {split_name}: {counts[split_name]} synthetic docs -> {path.name} "
            f"(seed={SPLIT_SEEDS[split_name]})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
