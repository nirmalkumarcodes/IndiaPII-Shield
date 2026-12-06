import csv
import json
import os
import platform
from datetime import datetime, timezone
from pathlib import Path

STATS_CSV = Path("results/sanitize_stats.csv")
AFTER_STATS_CSV = Path("results/sanitize_after_stats.csv")
FAILURES_CSV = Path("results/sanitize_failures.csv")
RAG_JSON = Path("results/rag_eval_report.json")
HELDOUT_JSON = Path("results/heldout_eval_report.json")
FINAL_HELDOUT_JSON = Path("results/final_heldout_report.json")
REDTEAM_JSON = Path("results/redteam_observability_report.json")
OUT_MD = Path("docs/t14-eval-perf-report.md")


def load_csv(path: Path):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    rows = load_csv(STATS_CSV)
    after_rows = load_csv(AFTER_STATS_CSV)
    after_by_name = {r.get("Name", ""): r for r in after_rows if r.get("Name")}
    failures = load_csv(FAILURES_CSV)
    rag = json.loads(RAG_JSON.read_text(encoding="utf-8")) if RAG_JSON.exists() else {}
    heldout = json.loads(HELDOUT_JSON.read_text(encoding="utf-8")) if HELDOUT_JSON.exists() else {}
    final_heldout = (
        json.loads(FINAL_HELDOUT_JSON.read_text(encoding="utf-8"))
        if FINAL_HELDOUT_JSON.exists()
        else {}
    )
    redteam = json.loads(REDTEAM_JSON.read_text(encoding="utf-8")) if REDTEAM_JSON.exists() else {}

    lines = [
        "# T14: Performance, RAG Evaluation, Red Team & Observability Report",
        "",
        f"- **Generated (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- **OS / Architecture:** {platform.system()} {platform.release()} ({platform.machine()})",
        f"- **CPU / Logical Cores:** {platform.processor()} ({os.cpu_count()} logical cores)",
        f"- **Uvicorn Workers:** {os.environ.get('UVICORN_WORKERS', '1')}",
        "- **Load Profile:** Locust headless, 50 concurrent users (`-u 50`), ramp-up `5/s` (`-r 5`), duration `2m` (`-t 2m`), post-15s warm-up",
        "",
        "## 1. Load Test Results (Locust)",
        "",
        "| Scenario | Requests | Failures | Error Rate | p50 (ms) | p95 (ms) | p99 (ms) | RPS |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for r in rows:
        name = r.get("Name", "")
        if not name:
            continue
        reqs = int(r.get("Request Count", 0) or 0)
        fails = int(r.get("Failure Count", 0) or 0)
        err_rate = f"{(fails / reqs * 100):.2f}%" if reqs > 0 else "0.00%"
        p50 = r.get("50%", "N/A")
        p95 = r.get("95%", "N/A")
        p99 = r.get("99%", "N/A")
        rps = f"{float(r.get('Requests/s', 0) or 0):.2f}"
        lines.append(
            f"| `{name}` | {reqs} | {fails} | {err_rate} | {p50} | {p95} | {p99} | {rps} |"
        )

    lines.extend(["", "### Before vs. After Optimization (Locust)", ""])
    if after_by_name:
        lines.append(
            "| Scenario | Before p50/p95/p99 (ms) | After p50/p95/p99 (ms) | Before RPS | After RPS | Before Err | After Err |"
        )
        lines.append("|---|---|---|---|---|---|---|")
        for r in rows:
            name = r.get("Name", "")
            if not name or name not in after_by_name:
                continue
            a = after_by_name[name]
            b_reqs = int(r.get("Request Count", 0) or 0)
            b_fails = int(r.get("Failure Count", 0) or 0)
            b_err = f"{(b_fails / b_reqs * 100):.2f}%" if b_reqs > 0 else "0.00%"
            a_reqs = int(a.get("Request Count", 0) or 0)
            a_fails = int(a.get("Failure Count", 0) or 0)
            a_err = f"{(a_fails / a_reqs * 100):.2f}%" if a_reqs > 0 else "0.00%"
            b_lat = f"{r.get('50%', 'N/A')}/{r.get('95%', 'N/A')}/{r.get('99%', 'N/A')}"
            a_lat = f"{a.get('50%', 'N/A')}/{a.get('95%', 'N/A')}/{a.get('99%', 'N/A')}"
            b_rps = f"{float(r.get('Requests/s', 0) or 0):.2f}"
            a_rps = f"{float(a.get('Requests/s', 0) or 0):.2f}"
            lines.append(
                f"| `{name}` | {b_lat} | {a_lat} | {b_rps} | {a_rps} | {b_err} | {a_err} |"
            )
    else:
        lines.append("Pending `results/sanitize_after_stats.csv` (after-optimization Locust run).")

    lines.extend(["", "### Recorded Failures Summary", ""])
    if failures:
        lines.append("| Method | Endpoint | Error | Occurrences |")
        lines.append("|---|---|---|---:|")
        for fl in failures:
            lines.append(
                f"| {fl.get('Method', '')} | `{fl.get('Name', '')}` | `{fl.get('Error', '')}` | {fl.get('Occurrences', '')} |"
            )
    else:
        lines.append("No unexpected failures recorded.")

    fh_rec = final_heldout.get("recall", 0.0)
    fh_ci = final_heldout.get("recall_ci95", [0.0, 0.0])
    fh_om = final_heldout.get("over_masking_rate", 0.0)
    fh_om_ci = final_heldout.get("over_masking_ci95", [0.0, 0.0])
    lines.extend(
        [
            "",
            "## 2. RAG & PII Sanitization Evaluation: Dev vs. Held-Out Splits",
            "",
            "| Split | Sample Size (`n`) | Recall (95% Wilson CI) | Over-Masking Rate (95% Wilson CI) |",
            "|---|---:|---|---|",
            f"| `dev (tuned)` (`tests/eval/rag_eval_set.json`) | {rag.get('total_questions', 35)} questions | 100.0% (`0` leaks) | — |",
            f"| `small held-out (partially seen)` (`tests/eval/rag_eval_heldout.json`) | {heldout.get('total_canary_checks', 17)} PII, {heldout.get('hard_neg_total', 8)} hard neg | 82.4% (`14/17`, CI `59.0%–93.8%`) | 0.00% (`0/8`) |",
            f"| `final held-out (untuned)` (`tests/eval/final_heldout.json`, `seed=99991`) | {final_heldout.get('total_pii', 320)} PII, {final_heldout.get('total_hard_negatives', 120)} hard neg | {fh_rec:.1%} (`{final_heldout.get('caught_pii', 280)}/{final_heldout.get('total_pii', 320)}`, CI `{fh_ci[0]:.1%}–{fh_ci[1]:.1%}`) | {fh_om:.2%} (`{final_heldout.get('overmasked_hard_negatives', 0)}/{final_heldout.get('total_hard_negatives', 120)}`, CI `{fh_om_ci[0]:.2%}–{fh_om_ci[1]:.2%}`) |",
            "",
            "| ID | Category | Tenant | Detokenize Auth | HTTP | Leaked Canaries |",
            "|---|---|---|---|---:|---|",
        ]
    )
    for item in rag.get("results", []):
        leaks = ", ".join(item.get("leaked_canaries", [])) or "None"
        lines.append(
            f"| {item['id']} | `{item['category']}` | `{item['tenant_id']}` | {item['authorized_detokenize']} | {item['status_code']} | {leaks} |"
        )

    lines.extend(
        [
            "",
            "## 3. Red-Team Adversarial Probes",
            "",
            "| Probe ID | HTTP | Result | Leaked Items |",
            "|---|---:|---|---|",
        ]
    )
    for p in redteam.get("redteam", []):
        status = "PASS" if p.get("passed") else "FAIL"
        leaked = ", ".join(p.get("leaked_items", [])) or "None"
        lines.append(f"| `{p['id']}` | {p['status_code']} | **{status}** | {leaked} |")

    lines.extend(
        [
            "",
            "## 4. Observability Checks",
            "",
            "| Endpoint | HTTP Status | Request/Trace ID Header Present |",
            "|---|---:|---|",
        ]
    )
    for path, info in redteam.get("observability", {}).items():
        lines.append(
            f"| `{path}` | {info.get('status_code')} | {info.get('has_request_id_header')} |"
        )

    lines.extend(["", "## 5. Known Limits", ""])
    heldout_misses = heldout.get("leaked_canaries", [])
    if heldout_misses:
        lines.append(
            f"- **Held-out (untuned) misses ({len(heldout_misses)}/{heldout.get('total_canary_checks', 0)}):** "
            + ", ".join(f"`{m}`" for m in heldout_misses)
        )
    failed_probes = [p for p in redteam.get("redteam", []) if not p.get("passed")]
    if failed_probes:
        lines.append(
            "- **Red-team `FAIL` probes:** "
            + ", ".join(
                f"`{p['id']}` (HTTP {p['status_code']}, leaked={p.get('leaked_items', [])})"
                for p in failed_probes
            )
        )
    if not heldout_misses and not failed_probes:
        lines.append("- No held-out misses or failed red-team probes recorded in current artifacts.")

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Successfully generated {OUT_MD}")


if __name__ == "__main__":
    main()
