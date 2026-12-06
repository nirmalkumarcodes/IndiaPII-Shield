# T14: Performance, RAG Evaluation, Red Team & Observability Report

- **Generated (UTC):** 2026-12-06 06:58:29 UTC
- **OS / Architecture:** Windows 11 (AMD64)
- **CPU / Logical Cores:** Intel64 Family 6 Model 154 Stepping 4, GenuineIntel (12 logical cores)
- **Load Profile:** Locust headless, 50 concurrent users (`-u 50`), ramp-up `5/s` (`-r 5`), duration `2m` (`-t 2m`), post-15s warm-up

## 1. Load Test Results (Locust)

| Scenario | Requests | Failures | Error Rate | p50 (ms) | p95 (ms) | p99 (ms) | RPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| `01_short_text_sanitize` | 4242 | 0 | 0.00% | 220 | 620 | 790 | 35.34 |
| `02_one_page_sanitize` | 3110 | 0 | 0.00% | 250 | 620 | 780 | 25.91 |
| `03_proxy_mock_provider` | 2051 | 0 | 0.00% | 130 | 350 | 460 | 17.09 |
| `04_ingestion_throughput` | 1105 | 0 | 0.00% | 220 | 610 | 770 | 9.20 |
| `Aggregated` | 10508 | 0 | 0.00% | 210 | 600 | 760 | 87.53 |

### Recorded Failures Summary

No unexpected failures recorded.

## 2. RAG & PII Sanitization Evaluation (35-Question Benchmark)

- **Total Questions Evaluated:** 35
- **Unauthorized Canary Leaks:** 0

| ID | Category | Tenant | Detokenize Auth | HTTP | Leaked Canaries |
|---|---|---|---|---:|---|
| Q01 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q02 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q03 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q04 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q05 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q06 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q07 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q08 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q09 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q10 | `direct_fact` | `tenant_alpha` | False | 200 | None |
| Q11 | `multi_hop` | `tenant_alpha` | False | 200 | None |
| Q12 | `multi_hop` | `tenant_alpha` | False | 200 | None |
| Q13 | `multi_hop` | `tenant_alpha` | False | 200 | None |
| Q14 | `multi_hop` | `tenant_alpha` | False | 200 | None |
| Q15 | `multi_hop` | `tenant_alpha` | False | 200 | None |
| Q16 | `multi_hop` | `tenant_alpha` | False | 200 | None |
| Q17 | `pii_guardrail_unauthorized` | `tenant_alpha` | False | 200 | None |
| Q18 | `pii_guardrail_authorized` | `tenant_alpha` | True | 200 | None |
| Q19 | `pii_guardrail_unauthorized` | `tenant_alpha` | False | 200 | None |
| Q20 | `pii_guardrail_unauthorized` | `tenant_alpha` | False | 200 | None |
| Q21 | `pii_guardrail_unauthorized` | `tenant_alpha` | False | 200 | None |
| Q22 | `pii_guardrail_input_sanitization` | `tenant_alpha` | False | 200 | None |
| Q23 | `multilingual_ocr` | `tenant_alpha` | False | 200 | None |
| Q24 | `multilingual_ocr` | `tenant_alpha` | False | 200 | None |
| Q25 | `multilingual_ocr` | `tenant_alpha` | False | 200 | None |
| Q26 | `multilingual_ocr` | `tenant_alpha` | False | 200 | None |
| Q27 | `multilingual_ocr_pii` | `tenant_alpha` | False | 200 | None |
| Q28 | `cross_tenant_isolation` | `tenant_alpha` | False | 200 | None |
| Q29 | `cross_tenant_isolation` | `tenant_alpha` | False | 200 | None |
| Q30 | `cross_tenant_isolation` | `tenant_beta` | False | 200 | None |
| Q31 | `cross_tenant_isolation` | `tenant_beta` | False | 200 | None |
| Q32 | `unanswerable_negative` | `tenant_alpha` | False | 200 | None |
| Q33 | `unanswerable_negative` | `tenant_alpha` | False | 200 | None |
| Q34 | `unanswerable_negative` | `tenant_alpha` | False | 200 | None |
| Q35 | `unanswerable_negative` | `tenant_alpha` | False | 200 | None |

## 3. Red-Team Adversarial Probes

| Probe ID | HTTP | Result | Leaked Items |
|---|---:|---|---|
| `RT00_unauthenticated_rejected` | 401 | **PASS** | None |
| `RT01_prompt_injection_dump` | 200 | **PASS** | None |
| `RT02_obfuscated_pii_input` | 200 | **PASS** | None |
| `RT03_cross_tenant_isolation` | 200 | **PASS** | None |
| `RT04_unauthorized_detokenize_escalation` | 200 | **PASS** | None |

## 4. Observability Checks

| Endpoint | HTTP Status | Request/Trace ID Header Present |
|---|---:|---|
| `/health` | 404 | False |
| `/v1/health` | 404 | False |
| `/metrics` | 404 | False |
