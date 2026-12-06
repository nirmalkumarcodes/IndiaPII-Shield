from __future__ import annotations

import json
import random
from pathlib import Path

from app.detection.validators import gstin_check_char, verhoeff_check_digit

OUT_FILE = Path("tests/eval/final_heldout.json")
SEED = 99991

_FIRST_NAMES = (
    "Nikhil",
    "Tanvi",
    "Pranav",
    "Shruti",
    "Varun",
    "Nandini",
    "Gaurav",
    "Aishwarya",
    "Harish",
    "Bhavna",
    "Kunal",
    "Pallavi",
    "Manish",
    "Swati",
    "Deepak",
    "Ritika",
)
_LAST_NAMES = (
    "Joshi",
    "Patel",
    "Chatterjee",
    "Menon",
    "Iyer",
    "Reddy",
    "Malhotra",
    "Kapoor",
    "Bhatt",
    "Saxena",
    "Tiwari",
    "Verma",
)
_HARD_NEG_BANK_OR_ORG = (
    "Axis Bank",
    "Kotak Mahindra",
    "IndusInd Bank",
    "Federal Bank",
    "Cloud Operations",
    "Compliance Division",
    "Audit Committee",
    "Finance Desk",
)
_HARD_NEG_PLACE_OR_DOC = (
    "Pune Hub",
    "Hyderabad Desk",
    "Kolkata Branch",
    "Ahmedabad Center",
    "Quarterly Invoice",
    "Tax Summary",
    "Project Horizon",
    "Vendor Ledger",
    "Annual Statement",
    "Settlement Report",
)


def build_final_heldout() -> None:
    rng = random.Random(SEED)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    docs: list[dict[str, object]] = []

    for idx in range(40):
        name = f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}"
        # Mix title-prefixed (25%) and titleless (75%) unseen Indian names
        name_line = (
            f"Name: {name}" if idx % 4 == 0 else f"Primary reviewer {name} approved the request."
        )

        aad_payload = f"{rng.randint(2, 9)}{rng.randint(10**9, 10**10 - 1)}"
        aadhaar = aad_payload + verhoeff_check_digit(aad_payload)
        aadhaar_fmt = f"{aadhaar[:4]} {aadhaar[4:8]} {aadhaar[8:]}"

        pan = (
            f"{''.join(rng.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ') for _ in range(3))}"
            f"{rng.choice('ABCFGHLJPT')}"
            f"{rng.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ')}"
            f"{rng.randint(1000, 9999)}"
            f"{rng.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ')}"
        )
        gst_stub = f"{rng.randint(10, 35)}{pan}1Z"
        gstin = gst_stub + gstin_check_char(gst_stub)
        phone = f"+91 {rng.choice('6789')}{rng.randint(100000000, 999999999)}"
        slug = name.lower().replace(" ", ".")
        email = f"{slug}.{idx}@heldout-demo.example"
        upi = f"{slug}{idx}@okdemo"
        bank_acct = f"{rng.randint(1, 9)}{rng.randint(10**10, 10**11 - 1)}"

        hn1 = rng.choice(_HARD_NEG_BANK_OR_ORG)
        hn2 = rng.choice(_HARD_NEG_PLACE_OR_DOC)
        hn3 = f"Batch {rng.choice(('Alpha', 'Delta', 'Omega', 'Sigma'))}"

        text = (
            f"{hn1} - {hn2} ({hn3})\n"
            f"{name_line}\n"
            f"Email: {email} | Mobile: {phone} | UPI: {upi}\n"
            f"PAN: {pan} | Aadhaar: {aadhaar_fmt} | GSTIN: {gstin}\n"
            f"Bank Account: {bank_acct}\n"
        )
        docs.append(
            {
                "id": f"FH-{idx + 1:03d}",
                "text": text,
                "pii_items": [name, email, phone, upi, pan, aadhaar_fmt, gstin, bank_acct],
                "hard_negatives": [hn1, hn2, hn3],
            }
        )

    payload = {"seed": SEED, "docs": docs}
    OUT_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    total_pii = sum(len(d["pii_items"]) for d in docs)  # type: ignore[arg-type]
    total_hn = sum(len(d["hard_negatives"]) for d in docs)  # type: ignore[arg-type]
    print(f"Generated {len(docs)} docs: {total_pii} PII items, {total_hn} hard negatives (seed={SEED})")


if __name__ == "__main__":
    build_final_heldout()
