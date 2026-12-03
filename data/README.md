# Synthetic Evaluation Data (`data/`)

> **Important:** All records, identifiers, phone numbers, UPI handles, IFSCs, PANs, GSTINs, Aadhaar numbers, names, and messages in this directory are **100% synthetic**. No real personal data is stored, used, or logged anywhere in this repository.

## Layout
- `generators/`: Pure-Python + `Faker` synthetic dataset generators:
  - `entities.py` — Generates valid synthetic `AADHAAR`, `PAN`, `GSTIN`, `IFSC`, `UPI_ID`, and `PHONE` values using the checksum helpers from `app/detection/validators.py`, plus hard negatives (`non_aadhaar_12digit`, `order_id`, `tracking_number`, `date`, `utr_ref`, `pin_code`).
  - `variations.py` — Injects spacing/hyphen formatting, `+91`/`0` phone prefixes, case variations, Devanagari numerals, and zero-width characters (`\u200b`, `\u200c`, `\u200d`).
  - `templates.py` — Bank statement, KYC form, and support chat templates in English (`en`), Hindi (`hi`), and Hinglish (`hinglish`), including hard-negative-only documents.
  - `builder.py` — Sequentially assembles documents and records exact `[start, end)` character offsets at insertion time.
  - `generate.py` — CLI entry point that generates reproducible `train`, `dev`, and `test` JSONL splits using distinct fixed seeds.
- `eval/`: Generated JSONL splits (`train.jsonl`, `dev.jsonl`, `test.jsonl`). **Never tune rules or thresholds on `test.jsonl`.**

## Regenerating Splits
Run from the repository root:

```bash
python -m data.generators.generate
```

Default fixed seeds and counts:
- `train.jsonl`: 300 documents (`seed=1001`)
- `dev.jsonl`: 100 documents (`seed=2002`)
- `test.jsonl`: 100 documents (`seed=3003`)

## JSONL Record Schema
Each line in `data/eval/*.jsonl` is a JSON object:

```json
{
  "id": "train-0001",
  "split": "train",
  "domain": "kyc_form",
  "language": "hinglish",
  "text": "...",
  "entities": [
    {
      "entity_type": "AADHAAR",
      "start": 42,
      "end": 56,
      "text": "...",
      "canonical": "...",
      "variations": ["spaces"]
    }
  ],
  "hard_negatives": [
    {
      "kind": "non_aadhaar_12digit",
      "start": 88,
      "end": 100,
      "text": "..."
    }
  ]
}
```
