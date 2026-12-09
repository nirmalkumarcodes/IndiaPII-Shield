from __future__ import annotations

import json
import time
from pathlib import Path

from app.detection import ner as ner_mod
from app.detection.ner import NerRecognizer
from app.detection.pipeline import detect
from app.policy.engine import apply_policy
from app.policy.loader import load_default_policy
from app.vault.base import InMemoryVault

HELDOUT_FILE = Path("tests/eval/final_heldout.json")
OUT_FILE = Path("results/v1_1_ner_ablation.json")


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round((pct / 100.0) * (len(sorted_vals) - 1))))
    return sorted_vals[idx]


def run_config(name: str, *, cue_gating: bool, docs: list[dict[str, object]]) -> dict[str, object]:
    policy = load_default_policy()
    vault = InMemoryVault()
    recognizer = NerRecognizer()

    orig_has_cues = ner_mod.has_ner_cues
    if not cue_gating:
        ner_mod.has_ner_cues = lambda _text: True  # type: ignore[assignment]

    try:
        # Warmup spaCy model load outside latency measurement
        if docs:
            detect(str(docs[0]["text"]), use_ner=True, ner_recognizer=recognizer)

        latencies_ms: list[float] = []
        person_caught = 0
        person_total = 0
        struct_caught = 0
        struct_total = 0
        hn_overmasked = 0
        hn_total = 0

        for doc in docs:
            text = str(doc["text"])
            t0 = time.perf_counter()
            cands = detect(text, use_ner=True, ner_recognizer=recognizer)
            secret = vault.get_token_hmac_key(str(doc["id"]), tenant_id="ablation")
            res = apply_policy(
                text,
                cands,
                policy,
                session_id=str(doc["id"]),
                tenant_id="ablation",
                session_secret=secret,
                vault=vault,
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

            pii_items: list[str] = list(doc["pii_items"])  # type: ignore[arg-type]
            for idx, item in enumerate(pii_items):
                caught = item not in res.text
                if idx == 0:  # PERSON
                    person_total += 1
                    if caught:
                        person_caught += 1
                else:
                    struct_total += 1
                    if caught:
                        struct_caught += 1

            for hn in doc["hard_negatives"]:  # type: ignore[attr-defined]
                hn_total += 1
                if str(hn) not in res.text:
                    hn_overmasked += 1

        sorted_lat = sorted(latencies_ms)
        total_caught = person_caught + struct_caught
        total_pii = person_total + struct_total

        return {
            "config": name,
            "cue_gating": cue_gating,
            "person_caught": person_caught,
            "person_total": person_total,
            "person_recall": round(person_caught / person_total if person_total else 0.0, 4),
            "structured_caught": struct_caught,
            "structured_total": struct_total,
            "structured_recall": round(struct_caught / struct_total if struct_total else 0.0, 4),
            "overall_caught": total_caught,
            "overall_total": total_pii,
            "overall_recall": round(total_caught / total_pii if total_pii else 0.0, 4),
            "hard_neg_overmasked": hn_overmasked,
            "hard_neg_total": hn_total,
            "over_masking_rate": round(hn_overmasked / hn_total if hn_total else 0.0, 4),
            "p50_ms": round(_percentile(sorted_lat, 50.0), 2),
            "p95_ms": round(_percentile(sorted_lat, 95.0), 2),
        }
    finally:
        ner_mod.has_ner_cues = orig_has_cues


def main() -> None:
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(HELDOUT_FILE.read_text(encoding="utf-8"))
    docs: list[dict[str, object]] = data["docs"]

    res_a = run_config("Config A (NER_CUE_GATING=true)", cue_gating=True, docs=docs)
    res_b = run_config("Config B (NER_CUE_GATING=false)", cue_gating=False, docs=docs)

    report = {"seed": data["seed"], "configs": [res_a, res_b]}
    OUT_FILE.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
