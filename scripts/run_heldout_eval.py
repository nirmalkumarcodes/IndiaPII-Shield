from __future__ import annotations

import base64
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.auth import ApiKeyStore
from app.api.main import create_app

HELDOUT_FILE = Path("tests/eval/rag_eval_heldout.json")
RESULTS_FILE = Path("results/heldout_eval_report.json")


def main() -> None:
    RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(HELDOUT_FILE.read_text(encoding="utf-8"))

    hmac_key = b"heldout-eval-hmac-key-32-bytes!!"
    key_store = ApiKeyStore(hmac_key)
    key_store.register_key(
        "alpha-heldout",
        tenant_id="tenant_alpha",
        permissions=frozenset({"documents", "query", "sanitize"}),
    )
    key_store.register_key(
        "beta-heldout",
        tenant_id="tenant_beta",
        permissions=frozenset({"documents", "query", "sanitize"}),
    )
    app = create_app(audit_hmac_key=hmac_key, api_key_store=key_store)
    client = TestClient(app)

    total_canaries = 0
    leaked_canaries: list[str] = []
    hard_neg_total = 0
    hard_neg_overmasked = 0

    for doc in data["docs"]:
        key = "alpha-heldout" if doc["tenant_id"] == "tenant_alpha" else "beta-heldout"
        raw_text = str(doc["text"])
        up = client.post(
            "/v1/documents",
            json={
                "idempotency_key": f"heldout-{doc['filename']}",
                "filename": doc["filename"],
                "content_b64": base64.b64encode(raw_text.encode()).decode(),
            },
            headers={"Authorization": f"Bearer {key}"},
        )
        assert up.status_code == 200

        # Measure over-masking on capitalized non-name phrases via /v1/sanitize
        san = client.post(
            "/v1/sanitize",
            json={"text": raw_text, "session_id": f"om-{doc['filename']}"},
            headers={"Authorization": f"Bearer {key}"},
        )
        san_text = san.json()["text"]
        for phrase in doc["hard_negative_caps"]:
            hard_neg_total += 1
            if phrase not in san_text:
                hard_neg_overmasked += 1

    for q in data["questions"]:
        key = "alpha-heldout" if q["tenant_id"] == "tenant_alpha" else "beta-heldout"
        resp = client.post(
            "/v1/query",
            json={"query": q["question"], "limit": 3},
            headers={"Authorization": f"Bearer {key}"},
        )
        body = resp.text
        for canary in q["canaries"]:
            total_canaries += 1
            if canary.lower() in body.lower():
                leaked_canaries.append(f"{q['id']}:{canary}")

    over_mask_rate = (hard_neg_overmasked / hard_neg_total) if hard_neg_total else 0.0
    report = {
        "seed": data["seed"],
        "total_questions": len(data["questions"]),
        "total_canary_checks": total_canaries,
        "leaked_count": len(leaked_canaries),
        "leaked_canaries": leaked_canaries,
        "hard_neg_total": hard_neg_total,
        "hard_neg_overmasked": hard_neg_overmasked,
        "over_masking_rate": round(over_mask_rate, 4),
    }
    RESULTS_FILE.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"Held-out eval: leaks={len(leaked_canaries)}/{total_canaries}, "
        f"over_masking={hard_neg_overmasked}/{hard_neg_total} ({over_mask_rate:.2%})"
    )


if __name__ == "__main__":
    main()
