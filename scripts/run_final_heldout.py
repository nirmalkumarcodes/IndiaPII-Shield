from __future__ import annotations

import json
import math
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.auth import ApiKeyStore
from app.api.main import create_app

HELDOUT_FILE = Path("tests/eval/final_heldout.json")
REPORT_FILE = Path("results/final_heldout_report.json")


def wilson_ci(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Compute 95% Wilson score confidence interval for a binomial proportion."""
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return (max(0.0, center - margin), min(1.0, center + margin))


def main() -> None:
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(HELDOUT_FILE.read_text(encoding="utf-8"))

    hmac_key = b"final-heldout-hmac-key-32-bytes!"
    key_store = ApiKeyStore(hmac_key)
    key_store.register_key(
        "final-heldout-key",
        tenant_id="tenant_final_heldout",
        permissions=frozenset({"sanitize"}),
    )
    app = create_app(audit_hmac_key=hmac_key, api_key_store=key_store)
    client = TestClient(app)
    headers = {"Authorization": "Bearer final-heldout-key"}

    total_pii = 0
    caught_pii = 0
    missed_examples: list[str] = []
    total_hn = 0
    overmasked_hn = 0

    for doc in data["docs"]:
        resp = client.post(
            "/v1/sanitize",
            json={"text": doc["text"], "session_id": doc["id"]},
            headers=headers,
        )
        assert resp.status_code == 200
        san_text = resp.json()["text"]

        for pii in doc["pii_items"]:
            total_pii += 1
            if pii not in san_text:
                caught_pii += 1
            elif len(missed_examples) < 15:
                missed_examples.append(f"{doc['id']}:{pii}")

        for hn in doc["hard_negatives"]:
            total_hn += 1
            if hn not in san_text:
                overmasked_hn += 1

    recall = caught_pii / total_pii if total_pii else 0.0
    rec_lo, rec_hi = wilson_ci(caught_pii, total_pii)
    om_rate = overmasked_hn / total_hn if total_hn else 0.0
    om_lo, om_hi = wilson_ci(overmasked_hn, total_hn)

    report = {
        "seed": data["seed"],
        "total_docs": len(data["docs"]),
        "total_pii": total_pii,
        "caught_pii": caught_pii,
        "missed_pii": total_pii - caught_pii,
        "recall": round(recall, 4),
        "recall_ci95": [round(rec_lo, 4), round(rec_hi, 4)],
        "total_hard_negatives": total_hn,
        "overmasked_hard_negatives": overmasked_hn,
        "over_masking_rate": round(om_rate, 4),
        "over_masking_ci95": [round(om_lo, 4), round(om_hi, 4)],
        "missed_examples_sample": missed_examples,
    }
    REPORT_FILE.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"Final held-out (seed={data['seed']}): "
        f"Recall={caught_pii}/{total_pii} ({recall:.1%}, 95% CI {rec_lo:.1%}-{rec_hi:.1%}) | "
        f"Over-masking={overmasked_hn}/{total_hn} ({om_rate:.2%}, 95% CI {om_lo:.2%}-{om_hi:.2%})"
    )


if __name__ == "__main__":
    main()
