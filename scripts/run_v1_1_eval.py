"""Dev (seed=42) and held-out evaluation with Precision/Recall/F1."""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import time
from pathlib import Path
from typing import Any

from app.detection.ner import NerRecognizer
from app.detection.pipeline import detect
from app.detection.validators import gstin_check_char, verhoeff_check_digit
from app.policy.engine import apply_policy
from app.policy.loader import load_default_policy
from app.vault.base import InMemoryVault

STATE_CODES = ["27", "29", "07", "33", "06", "19", "24", "36"]
UPI_HANDLES = ["okicici", "okaxis", "ybl", "paytm", "ibl"]
EMAIL_DOMAINS = ["example.in", "testmail.co.in", "sample.org"]

FIRST_NAMES = [
    "Aarav",
    "Vivaan",
    "Aditya",
    "Vihaan",
    "Arjun",
    "Sai",
    "Reyansh",
    "Ayaan",
    "Krishna",
    "Ishaan",
    "Ananya",
    "Diya",
    "Saanvi",
    "Aadhya",
    "Kiara",
    "Pari",
    "Rohan",
    "Kavya",
    "Meera",
    "Nikhil",
    "Priya",
    "Siddharth",
    "Tanvi",
    "Varun",
]
LAST_NAMES = [
    "Sharma",
    "Verma",
    "Patel",
    "Reddy",
    "Nair",
    "Iyer",
    "Kulkarni",
    "Deshmukh",
    "Joshi",
    "Mehta",
    "Gupta",
    "Singh",
    "Bhat",
    "Rao",
    "Menon",
    "Choudhary",
]

HARD_NEGATIVES_POOL = [
    "Pune Hub",
    "Hyderabad Desk",
    "Kolkata Branch",
    "Chennai Office",
    "Bengaluru Center",
    "Mumbai Depot",
    "Delhi Warehouse",
    "Jaipur Unit",
    "Invoice Summary",
    "Order Reference",
    "Quarterly Report",
    "Support Ticket",
    "National Highway",
    "Metro Station",
    "Express Delivery",
    "Standard Plan",
]


def _gen_aadhaar(rng: random.Random) -> str:
    first = str(rng.randint(2, 9))
    body = first + "".join(str(rng.randint(0, 9)) for _ in range(10))
    return f"{body[:4]} {body[4:8]} {body[8:]}{verhoeff_check_digit(body)}"


def _gen_pan(rng: random.Random) -> str:
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    p1 = "".join(rng.choice(letters) for _ in range(3))
    p2 = rng.choice("PCHFATBLJG")
    p3 = rng.choice(letters)
    digits = "".join(str(rng.randint(0, 9)) for _ in range(4))
    p5 = rng.choice(letters)
    return f"{p1}{p2}{p3}{digits}{p5}"


def _gen_gstin(rng: random.Random, pan: str) -> str:
    state = rng.choice(STATE_CODES)
    entity_num = str(rng.randint(1, 9))
    prefix14 = f"{state}{pan}{entity_num}Z"
    return f"{prefix14}{gstin_check_char(prefix14)}"


def _gen_phone(rng: random.Random) -> str:
    first = rng.choice("6789")
    rest = "".join(str(rng.randint(0, 9)) for _ in range(9))
    return f"+91 {first}{rest[:4]}-{rest[4:]}"


def _gen_upi(rng: random.Random, name: str) -> str:
    slug = name.lower().replace(" ", ".")
    suffix = rng.randint(10, 99)
    return f"{slug}{suffix}@{rng.choice(UPI_HANDLES)}"


def _gen_email(rng: random.Random, name: str) -> str:
    slug = name.lower().replace(" ", "_")
    suffix = rng.randint(10, 99)
    return f"{slug}{suffix}@{rng.choice(EMAIL_DOMAINS)}"


def _gen_bank_account(rng: random.Random) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(12))


def build_dataset(seed: int, num_docs: int = 40) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    docs: list[dict[str, Any]] = []
    for idx in range(num_docs):
        person = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        aadhaar = _gen_aadhaar(rng)
        pan = _gen_pan(rng)
        gstin = _gen_gstin(rng, pan)
        phone = _gen_phone(rng)
        upi = _gen_upi(rng, person)
        email = _gen_email(rng, person)
        bank = _gen_bank_account(rng)
        hns = rng.sample(HARD_NEGATIVES_POOL, 3)

        text = (
            f"Customer {person} submitted KYC at {hns[0]}.\n"
            f"Aadhaar: {aadhaar}, PAN: {pan}, GSTIN: {gstin}.\n"
            f"Phone: {phone}, UPI: {upi}, Email: {email}.\n"
            f"Bank Account: {bank}. Reference: {hns[1]} / {hns[2]}."
        )
        items = [
            {"type": "PERSON", "value": person},
            {"type": "AADHAAR", "value": aadhaar},
            {"type": "PAN", "value": pan},
            {"type": "GSTIN", "value": gstin},
            {"type": "PHONE", "value": phone},
            {"type": "UPI", "value": upi},
            {"type": "EMAIL", "value": email},
            {"type": "BANK_ACCOUNT", "value": bank},
        ]
        docs.append({"id": idx, "text": text, "pii": items, "hard_negatives": hns})
    return docs


def _prf_metrics(tp: int, fp: int, fn: int) -> dict[str, Any]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def evaluate(docs: list[dict[str, Any]]) -> dict[str, Any]:
    os.environ["NER_CUE_GATING"] = "false"
    ner = NerRecognizer()
    policy = load_default_policy()
    vault = InMemoryVault()

    # Warmup
    _ = detect(docs[0]["text"], use_ner=True, ner_recognizer=ner)

    person_tp = 0
    person_fp = 0
    person_fn = 0
    structured_tp = 0
    structured_fp = 0
    structured_fn = 0
    hn_masked = 0
    hn_total = 0
    latencies_ms: list[float] = []

    for doc in docs:
        t0 = time.perf_counter()
        cands = detect(doc["text"], use_ner=True, ner_recognizer=ner)
        res = apply_policy(
            doc["text"],
            cands,
            policy,
            session_id="eval-session",
            tenant_id="eval-tenant",
            session_secret=b"eval-secret-key-32-bytes-long!!!",
            vault=vault,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        sanitized = res.text
        for item in doc["pii"]:
            caught = item["value"] not in sanitized
            if item["type"] == "PERSON":
                if caught:
                    person_tp += 1
                else:
                    person_fn += 1
            elif caught:
                structured_tp += 1
            else:
                structured_fn += 1

        for hn in doc["hard_negatives"]:
            hn_total += 1
            if hn not in sanitized:
                hn_masked += 1
                hn_start = doc["text"].find(hn)
                hn_end = hn_start + len(hn) if hn_start >= 0 else -1
                matched_types = {
                    c.entity_type
                    for c in cands
                    if hn_start >= 0
                    and c.start < hn_end
                    and c.end > hn_start
                    and (
                        policy.entities[c.entity_type].action
                        if c.entity_type in policy.entities
                        else policy.default_action
                    )
                    != "allow"
                }
                if "PERSON" in matched_types or not matched_types:
                    person_fp += 1
                else:
                    structured_fp += 1

    person_total = person_tp + person_fn
    structured_total = structured_tp + structured_fn
    total_caught = person_tp + structured_tp
    total_pii = person_total + structured_total
    overall_fp = person_fp + structured_fp
    overall_fn = person_fn + structured_fn
    latencies_sorted = sorted(latencies_ms)
    p50 = statistics.median(latencies_sorted)
    p95_idx = min(len(latencies_sorted) - 1, int(0.95 * len(latencies_sorted)))
    p95 = latencies_sorted[p95_idx]

    return {
        "person": _prf_metrics(person_tp, person_fp, person_fn),
        "structured": _prf_metrics(structured_tp, structured_fp, structured_fn),
        "overall": _prf_metrics(total_caught, overall_fp, overall_fn),
        "person_recall": {
            "caught": person_tp,
            "total": person_total,
            "pct": round(100 * person_tp / person_total, 2),
        },
        "structured_recall": {
            "caught": structured_tp,
            "total": structured_total,
            "pct": round(100 * structured_tp / structured_total, 2),
        },
        "overall_recall": {
            "caught": total_caught,
            "total": total_pii,
            "pct": round(100 * total_caught / total_pii, 2),
        },
        "over_masking_rate": {
            "masked": hn_masked,
            "total": hn_total,
            "pct": round(100 * hn_masked / hn_total, 2),
        },
        "latency_ms": {"p50": round(p50, 2), "p95": round(p95, 2)},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run IndiaPII Shield evaluation.")
    parser.add_argument(
        "--seed", type=int, default=None, help="Run single evaluation for a specific seed."
    )
    parser.add_argument(
        "--num-docs", type=int, default=40, help="Number of synthetic documents to generate."
    )
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output path.")
    args = parser.parse_args()

    if args.seed is not None:
        docs = build_dataset(seed=args.seed, num_docs=args.num_docs)
        res = evaluate(docs)
        payload = {"seed": args.seed, "num_docs": args.num_docs, **res}
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"EVAL (seed={args.seed}):", json.dumps(payload, indent=2))
        return

    dev_docs = build_dataset(seed=42, num_docs=args.num_docs)
    dev_res = evaluate(dev_docs)
    print("DEV (seed=42):", json.dumps(dev_res, indent=2))

    heldout_docs = build_dataset(seed=202611, num_docs=args.num_docs)
    heldout_path = Path("tests/eval/v1_1_heldout.json")
    heldout_path.parent.mkdir(parents=True, exist_ok=True)
    heldout_path.write_text(json.dumps(heldout_docs, indent=2), encoding="utf-8")

    heldout_res = evaluate(heldout_docs)
    report_path = Path("results/v1_1_heldout_eval.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(heldout_res, indent=2), encoding="utf-8")
    print("HELD-OUT (seed=202611):", json.dumps(heldout_res, indent=2))


if __name__ == "__main__":
    main()
