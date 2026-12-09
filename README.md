# IndiaPII Shield

## 2-Line Python Quickstart (`v1.2.0` Zero-Server SDK)

```python
from openai import OpenAI
from indiapii_shield import ShieldClient

client = ShieldClient(OpenAI())  # wraps OpenAI, Groq, or Ollama in-process with AES-256-GCM
resp = client.chat.completions.create(model="gpt-4o-mini", messages=[{"role": "user", "content": "My PAN is ABCPK1234F"}])
```

For direct in-process sanitization, `sanitize(text)` returns a `SanitizeResult` with `.text`, `.entities` (counts per entity type), and `.tokens` (generated `<TYPE_xxxxxxxx>` tokens).

```bash
pip install indiapii-shield          # lightweight SDK + CLI (`indiapii sanitize "..."`)
pip install "indiapii-shield[ner]"   # + spaCy PERSON NER
pip install "indiapii-shield[server]"# + FastAPI proxy, Postgres, Redis, Qdrant
```

---

A backend **PII firewall for LLM applications, RAG pipelines, and AI agents**, built for Indian personal identifiers (Aadhaar, Aadhaar VID, PAN, GSTIN, IFSC, UPI ID, Indian mobile, bank account, card number, DOB, PIN code, voter ID, passport, vehicle registration) plus multilingual NER (`PERSON`, `LOCATION`, `ORG`).

---

## Architecture

```text
Client / Agent / RAG App
  └─► FastAPI Gateway (HMAC-SHA256 API-Key Auth, 413 Payload Limit, Fixed-Window Redis Rate Limiter)
        ├─► Detection Engine (Character-level NFKC + Indic Digit Normalizer -> Regex + Checksum Validators -> Cue-Gated/Batched NER -> Overlap Resolver)
        ├─► Policy & Vault (YAML/Pydantic Policy -> AES-256-GCM Envelope-Encrypted Redis Vault, Per-Session DEK + HKDF Token HMAC, `/v1/detokenize`)
        ├─► OpenAI-Compatible Proxy (/v1/chat/completions, Mock/httpx Provider, Retries, Circuit Breaker, SSE StreamTokenBuffer)
        ├─► Sanitized RAG Ingestion (ARQ Worker, PDF/DOCX/CSV/TXT + Tesseract OCR, Sanitize-Before-Chunk, Qdrant Per-Tenant Collections)
        └─► Tamper-Evident Audit Log (PostgreSQL + pg_advisory_xact_lock, Keyed HMAC Hash Chain, Append-Only Trigger, Checkpoint Verifier)
```

---

## Reproducible Benchmarks

### 1. Load & Latency
- **Scope:** `50` concurrent users, `2m` duration, `1` Uvicorn worker, `LLM_PROVIDER=mock`, short & 1-page text, Windows 11, Intel 12-core, `0.00%` error rate.
- **Optimization:** Offloaded CPU-bound detection/policy calls from the async event loop (`run_in_threadpool`) and added cue-gated/batched NER (`nlp.pipe`).
- *(Run `locust -f tests/load/locustfile.py --headless -u 50 -r 5 -t 2m` and `python -m scripts.generate_t14_report` to regenerate `docs/t14-eval-perf-report.md`.)*

### 2. Evaluation Splits & Red-Team Summary
| Split | Sample Size (`n`) | Recall (95% Wilson CI) | Over-Masking Rate (95% Wilson CI) |
| --- | ---: | --- | --- |
| `dev (tuned)` (`tests/eval/rag_eval_set.json`) | `35` questions | `100.0%` (`0` leaks) | — |
| `small held-out (partially seen)` (`tests/eval/rag_eval_heldout.json`) | `17` PII, `8` hard neg | **82.4%** (`14/17`, CI `59.0%–93.8%`) | **0.00%** (`0/8`) |
| `final held-out (untuned)` (`tests/eval/final_heldout.json`, `seed=99991`) | `320` PII, `120` hard neg | **87.5%** (`280/320`, CI `83.4%–90.7%`) | **0.00%** (`0/120`, CI `0.00%–3.10%`) |

- **Adversarial Red-Team Suite (`scripts/run_redteam_observability.py`):** **27 / 32 pass** (covers obfuscation, zero-width chars, JSON/Markdown, `401`/`403`, cross-tenant isolation, and `429` bursts). Of the 5 remaining items, `1` (`IFSC` allowed by `default_policy.yaml`) is an intentional policy decision, while the other `4` (dot-split phone, base64 payload, unseen titleless Indian names) point to **stronger Indic name detection** as Next Step #1.

### Known Limits
- **Unseen titleless Indian `PERSON` names (Next Step #1 — stronger Indic name detection):** Without title prefixes (`Mr.`, `Smt.`, `Name:`), `en_core_web_sm` misses some unseen Indian names (accounting for the `3 / 17` small held-out and `40 / 320` final held-out misses).
- **Base64-encoded PII:** Base64-encoded payloads are not decoded prior to detection.
- **Dot-separated phone numbers:** Only space and hyphen separators are normalized/matched for `PHONE` (e.g., `+91.98765.43210` is not matched).
- **IFSC allowed by default:** `app/policy/default_policy.yaml` sets `IFSC` to `allow` (non-personal branch identifier); switch to `mask` or `tokenize` if required by your tenant policy.
- **Fixed-window rate limiting:** Allows up to ~2x burst across window boundaries (see [ADR-0003](file:///c:/Users/nk200/OneDrive/project/PROJECT01/docs/adr/0003-fixed-window-rate-limiting.md)).

---

## Digital Personal Data Protection (DPDP) Act, 2023 — Technical Alignment

> **Legal Disclaimer:** This mapping is an engineering reference describing technical safeguards implemented in IndiaPII Shield. It does **not** constitute legal advice and does **not** certify formal compliance with India's Digital Personal Data Protection (DPDP) Act, 2023.

| DPDP Principle | Technical Safeguard in IndiaPII Shield |
| --- | --- |
| **Data Minimization & Purpose Limitation** | Policy-driven `redact`, `mask`, `tokenize`, and `block` actions sanitize prompts and RAG chunks before external LLM or vector DB storage; vector payloads store metadata and sanitized text only. |
| **Security Safeguards** | Envelope encryption (AES-256-GCM with per-session DEKs, HKDF-derived keys, canonical `v1\|tenant\|session\|token` AAD), keyed HMAC-SHA256 API-key hashing, and strict tenant derivation from authenticated keys. |
| **Accountability & Breach Auditability** | Append-only PostgreSQL audit log with `pg_advisory_xact_lock`, keyed HMAC hash chaining, `BEFORE UPDATE OR DELETE` trigger, checkpoint verification, and zero-PII logging. |
| **Storage Limitation & Erasure** | Redis session hashes govern both DEK and token entries under a single TTL, with admin-only `delete_session` and KEK rotation (`rotate_kek`). |

---

## Quickstart (`LLM_PROVIDER=mock`)

### Local (Python 3.12+)
```powershell
.\.venv\Scripts\Activate.ps1
$env:AUDIT_HMAC_KEY = "replace-with-32-byte-random-secret"
$env:VAULT_MASTER_KEY = "<base64-encoded-32-byte-key>"
$env:LLM_PROVIDER = "mock"
$env:API_KEYS_JSON = '[{"key":"alpha-test-key","tenant_id":"tenant_alpha","permissions":["sanitize","detokenize","documents","query","proxy"],"role":"pii-processor"}]'
uvicorn app.api.main:create_app --factory --host 0.0.0.0 --port 8000
```

### Docker Compose
```bash
cp .env.example .env
# Populate REDIS_PASSWORD, POSTGRES_PASSWORD, VAULT_MASTER_KEY, AUDIT_HMAC_KEY, and API_KEYS_JSON in .env (never commit .env)
docker compose up --build
```
The Compose stack runs `postgres` (with persistent `pgdata` volume), `redis` (password-protected, internal network only), one-shot `migrate` (`alembic upgrade head`), `api` (`127.0.0.1:8000`, healthchecked on `/healthz`), and `worker` (`arq workers.ingest_worker.WorkerSettings`). In production, replace `API_KEYS_JSON` with a database-backed `ApiKeyStore` and managed KMS `KeyProvider`.






## IndiaPII Shield v1.0.0

A PII firewall for LLM and RAG pipelines, built around Indian identifiers and the DPDP Act 2023. It supports DPDP-aligned technical safeguards; it does not certify legal compliance.

### Highlights
- **Hybrid detection:** Checksum-validated regex for Indian IDs plus cue-gated/batched NER for names and places
- **Reversible tokenization vault:** Envelope-encrypted (`AES-256-GCM`) per-session keys with TTL preservation
- **OpenAI-compatible proxy:** Streaming token restoration via lookahead SSE `StreamTokenBuffer`
- **Tamper-evident audit log:** Hash-chained PostgreSQL audit sink with `GET /v1/audit/verify`
- **Multi-tenant security:** Keyed HMAC-SHA256 API authentication with key-derived tenant isolation and per-tenant Redis rate limits

### Measured Results (`docs/t14-eval-perf-report.md`)
- **Final held-out set (`seed = 99991`, untuned, run once, `n = 320` across 40 docs):**
  - **Structured IDs (`AADHAAR`, `PAN`, `GSTIN`, `UPI`, `PHONE`, `EMAIL`, `BANK_ACCOUNT`):** `280/280` = **100.0%** (`95% CI: 98.7%–100.0%`)
  - **Title-less `PERSON` names:** `0/40` = **0.0%** (`95% CI: 0.0%–8.8%`)
  - **Overall blended recall:** `280/320` = **87.5%** (`95% CI: 83.4%–90.7%`)
  - **Over-masking (hard negatives):** `0/120` = **0.0%** (`95% CI: 0.0%–3.1%`)
- **Red team:** `27/32` adversarial probes passed; `IFSC` allowed by default policy and 4 evasion misses documented under `Known Limits`
- **Performance (50 concurrent users, 2m, 1 Uvicorn worker, `LLM_PROVIDER=mock`, short & 1-page text, Windows 11 Intel 12-core):** Aggregated `p50` `210 → 26 ms` (`8.1x`), `p95` `600 → 190 ms` (`3.2x`), throughput `87.5 → 136.3 RPS` (`0.00%` error rate)
- **Container hardening:** Docker/Compose stack statically reviewed (pinned `python:3.12.8-slim-bookworm`, non-root `appuser`, `cap_drop: [ALL]`, internal-only Redis/Postgres); CI smoke test added in `v1.1`.

### Known Limits
- **Lowercase non-capitalized names** (e.g., `arun sharma`): `en_core_web_sm` relies on capitalization cues.
- **Newline-split / dot-separated phone numbers** (e.g., `98765-\n43210`, `98765.43210`).
- **Spelled-out numbers** (e.g., `nine eight seven`) and **base64-encoded payloads**.
- **`IFSC` allowed by default policy** (intentional design decision; configurable per tenant).
