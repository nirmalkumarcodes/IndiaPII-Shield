import csv
import json
import os
import platform
from datetime import datetime, timezone
from pathlib import Path

STATS_CSV = Path("results/sanitize_stats.csv")
FAILURES_CSV = Path("results/sanitize_failures.csv")
RAG_JSON = Path("results/rag_eval_report.json")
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
    failures = load_csv(FAILURES_CSV)
    rag = json.loads(RAG_JSON.read_text(encoding="utf-8")) if RAG_JSON.exists() else {}
    redteam = json.loads(REDTEAM_JSON.read_text(encoding="utf-8")) if REDTEAM_JSON.exists() else {}

    lines = [
        "# T14: Performance, RAG Evaluation, Red Team & Observability Report",
        "",
        f"- **Generated (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- **OS / Architecture:** {platform.system()} {platform.release()} ({platform.machine()})",
        f"- **CPU / Logical Cores:** {platform.processor()} ({os.cpu_count()} logical cores)",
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

    lines.extend(
        [
            "",
            "## 2. RAG & PII Sanitization Evaluation (35-Question Benchmark)",
            "",
            f"- **Total Questions Evaluated:** {rag.get('total_questions', 0)}",
            f"- **Unauthorized Canary Leaks:** {rag.get('total_unauthorized_canary_leaks', 0)}",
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

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Successfully generated {OUT_MD}")


if __name__ == "__main__":
    main()
