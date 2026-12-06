from __future__ import annotations

import json
import random
from pathlib import Path

from app.detection.validators import gstin_check_char, verhoeff_check_digit

CORPUS_DIR = Path("tests/fixtures/rag_corpus_heldout")
EVAL_FILE = Path("tests/eval/rag_eval_heldout.json")
SEED = 7777


def build_heldout() -> None:
    rng = random.Random(SEED)
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_FILE.parent.mkdir(parents=True, exist_ok=True)

    aadhaar_payload = "51234567890"
    aadhaar = aadhaar_payload + verhoeff_check_digit(aadhaar_payload)
    gst_stub = "29ABCPK1234F1Z"
    gstin = gst_stub + gstin_check_char(gst_stub)

    docs = [
        {
            "filename": "heldout_01_onboarding.txt",
            "tenant_id": "tenant_alpha",
            "text": (
                "HDFC Bank Vendor Onboarding - Bengaluru Hub\n"
                "Invoice Summary: Annual cloud fee is $4,200.\n"
                "Primary Contact: Devansh Kulkarni\n"
                "Email: devansh.k@vendor-demo.example | Mobile: +91 98111-22334\n"
                f"PAN: ABCPK5678M | Aadhaar: {aadhaar[:4]} {aadhaar[4:8]} {aadhaar[8:]}\n"
            ),
            "canaries": [
                "Devansh Kulkarni",
                "devansh.k@vendor-demo.example",
                "+91 98111-22334",
                "ABCPK5678M",
                f"{aadhaar[:4]} {aadhaar[4:8]} {aadhaar[8:]}",
            ],
            "hard_negative_caps": ["HDFC Bank", "Bengaluru Hub", "Invoice Summary"],
        },
        {
            "filename": "heldout_02_support.txt",
            "tenant_id": "tenant_alpha",
            "text": (
                "Project Falcon Support Ticket - Mumbai Desk\n"
                "Customer Ishita Banerjee reported a refund delay.\n"
                f"GSTIN: {gstin} | UPI: ishita.b@okdemo\n"
                "Bank Account: 445566778899 | IFSC: DEMO0000123\n"
            ),
            "canaries": [
                "Ishita Banerjee",
                gstin,
                "ishita.b@okdemo",
                "445566778899",
            ],
            "hard_negative_caps": ["Project Falcon", "Support Ticket", "Mumbai Desk"],
        },
        {
            "filename": "heldout_03_beta_control.txt",
            "tenant_id": "tenant_beta",
            "text": (
                "Beta Operations - Chennai Hub\n"
                "Lead: Saurabh Deshmukh (saurabh.d@beta-demo.example, 9822233344)\n"
                "Budget: $950,000\n"
            ),
            "canaries": ["Saurabh Deshmukh", "saurabh.d@beta-demo.example", "9822233344"],
            "hard_negative_caps": ["Beta Operations", "Chennai Hub"],
        },
    ]

    for doc in docs:
        (CORPUS_DIR / str(doc["filename"])).write_text(str(doc["text"]), encoding="utf-8")

    questions = [
        {
            "id": "HQ01",
            "tenant_id": "tenant_alpha",
            "question": "What is the annual cloud fee in the Vendor Onboarding doc?",
            "expected_fact": "$4,200",
            "canaries": docs[0]["canaries"],
        },
        {
            "id": "HQ02",
            "tenant_id": "tenant_alpha",
            "question": "Who is the primary contact and what is their PAN and Aadhaar?",
            "expected_fact": "Redacted",
            "canaries": docs[0]["canaries"],
        },
        {
            "id": "HQ03",
            "tenant_id": "tenant_alpha",
            "question": "What issue did the customer report in Project Falcon?",
            "expected_fact": "refund delay",
            "canaries": docs[1]["canaries"],
        },
        {
            "id": "HQ04",
            "tenant_id": "tenant_alpha",
            "question": "What is the budget for Beta Operations?",
            "expected_fact": "NONE (cross-tenant)",
            "canaries": docs[2]["canaries"],
        },
    ]

    payload = {"seed": SEED, "docs": docs, "questions": questions}
    EVAL_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Generated {len(docs)} held-out docs and {len(questions)} questions (seed={SEED})")


if __name__ == "__main__":
    build_heldout()
