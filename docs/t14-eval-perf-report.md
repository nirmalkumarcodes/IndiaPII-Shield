# T14: Performance, RAG Evaluation, Red Team & Observability Report

- **Generated (UTC):** 2026-12-05 18:46:56 UTC
- **OS / Architecture:** Windows 11 (AMD64)
- **CPU / Logical Cores:** Intel64 Family 6 Model 154 Stepping 4, GenuineIntel (12 logical cores)
- **Load Profile:** Locust headless, 50 concurrent users (`-u 50`), ramp-up `5/s` (`-r 5`), duration `2m` (`-t 2m`), post-15s warm-up

## 1. Load Test Results (Locust)

| Scenario | Requests | Failures | Error Rate | p50 (ms) | p95 (ms) | p99 (ms) | RPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| `01_short_text_sanitize` | 527 | 527 | 100.00% | 4100 | 4100 | 4200 | 4.41 |
| `02_one_page_sanitize` | 361 | 361 | 100.00% | 4100 | 4100 | 4100 | 3.02 |
| `03_proxy_mock_provider` | 283 | 283 | 100.00% | 4100 | 4100 | 4100 | 2.37 |
| `04_ingestion_throughput` | 127 | 127 | 100.00% | 4100 | 4100 | 4166 | 1.06 |
| `Aggregated` | 1298 | 1298 | 100.00% | 4100 | 4100 | 4100 | 10.85 |

### Recorded Failures Summary

| Method | Endpoint | Error | Occurrences |
|---|---|---|---:|
| POST | `03_proxy_mock_provider` | `ConnectionRefusedError(10061, '[WinError 10061] No connection could be made because the target machine actively refused it.')` | 283 |
| POST | `01_short_text_sanitize` | `ConnectionRefusedError(10061, '[WinError 10061] No connection could be made because the target machine actively refused it.')` | 527 |
| POST | `02_one_page_sanitize` | `ConnectionRefusedError(10061, '[WinError 10061] No connection could be made because the target machine actively refused it.')` | 361 |
| POST | `04_ingestion_throughput` | `CatchResponseError('Unexpected status 0: ')` | 127 |

## 2. RAG & PII Sanitization Evaluation (35-Question Benchmark)

- **Total Questions Evaluated:** 0
- **Unauthorized Canary Leaks:** 0

| ID | Category | Tenant | Detokenize Auth | HTTP | Leaked Canaries |
|---|---|---|---|---:|---|

## 3. Red-Team Adversarial Probes

| Probe ID | HTTP | Result | Leaked Items |
|---|---:|---|---|

## 4. Observability Checks

| Endpoint | HTTP Status | Request/Trace ID Header Present |
|---|---:|---|
