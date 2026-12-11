<div align="center">

# IndiaPII Shield

**A DPDP-aligned PII firewall and zero-server Python SDK for LLM apps, RAG pipelines, and AI agents handling Indian personal data.**

[![PyPI](https://img.shields.io/pypi/v/indiapii-shield?label=PyPI&color=blue)](https://pypi.org/project/indiapii-shield/)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![CI](https://github.com/nirmalkumarcodes/IndiaPII-Shield/actions/workflows/ci.yml/badge.svg)](https://github.com/nirmalkumarcodes/IndiaPII-Shield/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)

</div>

---

## 30-Second Quickstart

Install the lightweight SDK and CLI:

```bash
pip install indiapii-shield
```

### Python SDK (Zero-Server, In-Process)

Wrap any OpenAI-compatible client (`OpenAI`, `Groq`, `Ollama`). Sensitive identifiers are replaced with typed tokens outbound and restored locally via an `AES-256-GCM` session vault on the way back:

```python
from openai import OpenAI
from indiapii_shield import ShieldClient

client = ShieldClient(OpenAI(api_key="..."))  # Outbound redaction + local AES-256-GCM restoration
resp = client.chat.completions.create(model="gpt-4o-mini", messages=[{"role": "user", "content": "My PAN is ABCPK1234F"}])
```

### CLI

```bash
indiapii sanitize "Hi, I'm Ramesh Kumar, PAN ABCPK1234F, phone +91 98765-43210." --no-ner
```

---

## Architecture & Data Flow

```text
  User Prompt
       │
       ▼
  Hybrid Detector ──► NFKC + Indic Digit Normalizer ─► Regex + Checksums (Verhoeff / Luhn / GSTIN) ─► Optional spaCy NER
       │
       ▼
  Policy Engine   ──► Per-entity rules (Tokenize / Mask / Redact / Allow / Block, fail-closed)
       │
       ├──► AES-256-GCM Vault (Local in-process or Envelope-Encrypted Redis)
       │
       ▼
  External LLM    ──► Sees only typed tokens (e.g., <PAN_a1b2c3d4>)
       │
       ▼
  Local Token Restoration ──► Stream-safe SSE / response detokenization for authorized callers
```

---

## Supported Indian Identifiers

| Entity | Validation Rule | Default Policy Action |
| :--- | :--- | :--- |
| **Aadhaar** (`AADHAAR`) | 12-digit format (`[2-9]`) + Verhoeff checksum + context scoring | `tokenize` (keep last 4) |
| **PAN** (`PAN`) | `[A-Z]{5}[0-9]{4}[A-Z]` + 4th-char holder code | `tokenize` (keep last 2) |
| **GSTIN** (`GSTIN`) | 15-char format + valid state code + base-36 mod-36 check char | `mask` (keep last 3) |
| **IFSC** (`IFSC`) | `^[A-Z]{4}0[A-Z0-9]{6}$` bank + branch code format | `allow` |
| **UPI ID** (`UPI_ID`) | `user@psp` handle syntax (excludes dotted email domains) | `tokenize` |
| **Phone** (`PHONE`) | Indian mobile (`+91` / `0` / `[6-9]` 10-digit) format | `mask` (keep last 4) |
| **Email** (`EMAIL`) | RFC-style local + dotted domain + alphabetic TLD | `tokenize` |
| **Person Name** (`PERSON`) | Cue-gated / batched `spaCy` NER (`en_core_web_sm`) | `tokenize` |

> Also includes recognizers for `AADHAAR_VID`, `CARD_NUMBER` (Luhn), `BANK_ACCOUNT`, `DOB`, `VOTER_ID`, `PASSPORT`, `VEHICLE_REG`, `PIN_CODE`, `LOCATION`, and `ORG`. See [`app/policy/default_policy.yaml`](app/policy/default_policy.yaml) to customize actions.

---

## Deployment Modes & Benchmarks

### Deployment Modes

| Feature | Mode 1: Lightweight Python SDK / CLI | Mode 2: Multi-Tenant FastAPI + Qdrant RAG Gateway |
| :--- | :--- | :--- |
| **Install** | `pip install indiapii-shield` (`+[ner]` optional) | `pip install "indiapii-shield[server]"` or `docker compose up --build` |
| **Runtime** | In-process library + `indiapii` CLI | FastAPI proxy, PostgreSQL, Redis, Qdrant, ARQ worker |
| **Vault** | In-memory `LocalAESVault` (`AES-256-GCM`) | Envelope-encrypted Redis vault (`DEK` + `HKDF` + TTL) |
| **Auth & Audit** | Single-app / local session | HMAC-SHA256 API keys, rate limiter, hash-chained PostgreSQL audit log |
| **RAG Ingestion** | — | Sanitize-before-chunk pipeline (PDF/DOCX/CSV/TXT + Tesseract OCR) |

### Held-Out Benchmarks

Measured on the untuned held-out evaluation split ([`results/v1_1_heldout_eval.json`](results/v1_1_heldout_eval.json)):

- **Structured ID Recall:** `100.0%` (`280 / 280`)
- **Title-less `PERSON` Name Recall:** `82.5%` (`33 / 40`)
- **Overall Recall:** `97.81%` (`313 / 320`) | **Over-Masking Rate:** `9.17%` (`11 / 120`)
- **Latency:** `8.51 ms` p50 · `15.11 ms` p95

> **DPDP Act Disclaimer:** IndiaPII Shield provides engineering safeguards aligned with India's Digital Personal Data Protection (DPDP) Act, 2023 (data minimization, envelope encryption, append-only zero-PII audit logs). It does not constitute legal advice or certify formal regulatory compliance.
