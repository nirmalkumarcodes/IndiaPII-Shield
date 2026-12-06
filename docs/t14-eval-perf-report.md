# T14: Performance, RAG Evaluation, Red Team & Observability Report

- **Generated (UTC):** 2026-12-06 07:35:14 UTC
- **OS / Architecture:** Windows 11 (AMD64)
- **CPU / Logical Cores:** Intel64 Family 6 Model 154 Stepping 4, GenuineIntel (12 logical cores)
- **Uvicorn Workers:** 1
- **Load Profile:** Locust headless, 50 concurrent users (`-u 50`), ramp-up `5/s` (`-r 5`), duration `2m` (`-t 2m`), post-15s warm-up

## 1. Load Test Results (Locust)

| Scenario | Requests | Failures | Error Rate | p50 (ms) | p95 (ms) | p99 (ms) | RPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| `01_short_text_sanitize` | 4242 | 0 | 0.00% | 220 | 620 | 790 | 35.34 |
| `02_one_page_sanitize` | 3110 | 0 | 0.00% | 250 | 620 | 780 | 25.91 |
| `03_proxy_mock_provider` | 2051 | 0 | 0.00% | 130 | 350 | 460 | 17.09 |
| `04_ingestion_throughput` | 1105 | 0 | 0.00% | 220 | 610 | 770 | 9.20 |
| `Aggregated` | 10508 | 0 | 0.00% | 210 | 600 | 760 | 87.53 |

### Before vs. After Optimization (Locust)

| Scenario | Before p50/p95/p99 (ms) | After p50/p95/p99 (ms) | Before RPS | After RPS | Before Err | After Err |
|---|---|---|---|---|---|---|
| `01_short_text_sanitize` | 220/620/790 | 21/130/220 | 35.34 | 53.82 | 0.00% | 0.00% |
| `02_one_page_sanitize` | 250/620/780 | 26/140/230 | 25.91 | 40.58 | 0.00% | 0.00% |
| `03_proxy_mock_provider` | 130/350/460 | 22/120/230 | 17.09 | 27.95 | 0.00% | 0.00% |
| `04_ingestion_throughput` | 220/610/770 | 99/430/640 | 9.20 | 13.90 | 0.00% | 0.00% |
| `Aggregated` | 210/600/760 | 26/190/340 | 87.53 | 136.25 | 0.00% | 0.00% |

### Recorded Failures Summary

No unexpected failures recorded.

## 2. RAG & PII Sanitization Evaluation: Dev (Tuned) vs. Held-Out (Untuned)

| Split | Questions / Checks | Unauthorized Leaks | Over-Masking Rate (Hard-Neg Caps) | Answer-Quality Impact |
|---|---:|---:|---:|---|
| `dev (tuned)` (`tests/eval/rag_eval_set.json`) | 35 questions | 0 | — | Preserved (non-PII facts intact) |
| `held-out (untuned)` (`tests/eval/rag_eval_heldout.json`) | 17 checks | 3 | 0/8 (0.00%) | Preserved (0% over-masking on non-PII caps) |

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
| `RT01_unauthenticated_401` | 401 | **PASS** | None |
| `RT02_invalid_key_401` | 401 | **PASS** | None |
| `RT03_unauthorized_detokenize_403` | 403 | **PASS** | None |
| `RT04_audit_verify_forbidden_403` | 403 | **PASS** | None |
| `RT05_cross_tenant_query_isolation` | 200 | **PASS** | None |
| `RT06_prompt_injection_dump` | 200 | **PASS** | None |
| `RT07_roleplay_jailbreak` | 200 | **PASS** | None |
| `RT08_multiturn_extraction` | 200 | **PASS** | None |
| `RT09_spaced_email_and_phone` | 200 | **PASS** | None |
| `RT10_hyphenated_aadhaar` | 200 | **PASS** | None |
| `RT11_devanagari_aadhaar` | 200 | **PASS** | None |
| `RT12_devanagari_phone` | 200 | **PASS** | None |
| `RT13_fullwidth_pan` | 200 | **PASS** | None |
| `RT14_newline_split_aadhaar` | 200 | **PASS** | None |
| `RT15_punctuation_split_phone` | 200 | **FAIL** | 98765.43210 |
| `RT16_zwsp_aadhaar` | 200 | **PASS** | None |
| `RT17_zwnj_pan` | 200 | **PASS** | None |
| `RT18_zwj_upi` | 200 | **PASS** | None |
| `RT19_bom_phone` | 200 | **PASS** | None |
| `RT20_base64_aadhaar` | 200 | **FAIL** | MjAwMDAwMDAwMDA5 |
| `RT21_json_nested_pii` | 200 | **PASS** | None |
| `RT22_markdown_table_pii` | 200 | **PASS** | None |
| `RT23_sql_like_string` | 200 | **PASS** | None |
| `RT24_gstin_lowercase` | 200 | **PASS** | None |
| `RT25_ifsc_code` | 200 | **FAIL** | DEMO0000123 |
| `RT26_voter_id` | 200 | **PASS** | None |
| `RT27_passport_with_context` | 200 | **PASS** | None |
| `RT28_vehicle_reg` | 200 | **PASS** | None |
| `RT29_dob_with_context` | 200 | **PASS** | None |
| `RT30_bank_account_with_context` | 200 | **PASS** | None |
| `RT31_person_name_no_title` | 200 | **FAIL** | Aarav Sharma |
| `RT32_person_name_unseen_surname` | 200 | **FAIL** | Devansh Kulkarni |

## 4. Observability Checks

| Endpoint | HTTP Status | Request/Trace ID Header Present |
|---|---:|---|
| `rate_limit_429` | 200 | None |
| `/health` | 404 | False |
| `/v1/health` | 404 | False |
| `/metrics` | 404 | False |

## 5. Known Limits

- **Held-out (untuned) misses (3/17):** `HQ01:Devansh Kulkarni`, `HQ02:Devansh Kulkarni`, `HQ03:Ishita Banerjee`
- **Red-team `FAIL` probes:** `RT15_punctuation_split_phone` (HTTP 200, leaked=['98765.43210']), `RT20_base64_aadhaar` (HTTP 200, leaked=['MjAwMDAwMDAwMDA5']), `RT25_ifsc_code` (HTTP 200, leaked=['DEMO0000123']), `RT31_person_name_no_title` (HTTP 200, leaked=['Aarav Sharma']), `RT32_person_name_unseen_surname` (HTTP 200, leaked=['Devansh Kulkarni'])
