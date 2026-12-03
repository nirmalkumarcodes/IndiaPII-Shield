# AGENTS.md: IndiaPII Shield (project brief for AI coding assistants)

Read this file fully before writing any code. It is the single source of truth for the project. If code and this file disagree, stop and ask the human.

## 1. What we are building
A backend **PII firewall for LLM apps, RAG pipelines and AI agents**, focused on Indian personal data (Aadhaar, PAN, GSTIN, IFSC, UPI, phone, etc.) and India's DPDP Act.

It sits between applications and LLMs / vector databases and:
1. Detects PII with a hybrid engine (regex + checksum validators + context scoring + NER).
2. Replaces PII with typed tokens (mask, or reversible tokenization through an encrypted session vault).
3. Proxies LLM calls (OpenAI-compatible API) and sanitizes documents before they are chunked and embedded (RAG ingestion).
4. Writes a tamper-evident, zero-PII audit log (hash chain with keyed HMAC).
5. Reports measured results: precision, recall, F1, leak rate, latency p50/p95/p99, throughput.

This is a student portfolio project. Code quality, tests, measured numbers and written design decisions matter more than feature count.

## 2. The human and the working style
- The human is a B.Tech student (AI and Data Science) and must be able to explain every line in an interview.
- Explain what you are about to do in 2-3 sentences, then do it. Prefer small steps over big dumps.
- After each task, summarize: files changed, how to run it, what to learn from it.
- Do not add features, libraries or files that were not asked for. Ask first.
- If a requirement is unclear, ask one focused question instead of guessing.

## 3. Hard rules (never break)
1. **Synthetic data only.** Never use or generate real people's Aadhaar, PAN, phone numbers, etc. Generated numbers must be clearly synthetic and only for tests.
2. **Never log or print PII.** No raw text, entity values or request bodies in logs, exceptions or test output. Use entity type and counts only.
3. **Never use plain hashes (SHA-256, MD5) for low-entropy identifiers.** Use keyed HMAC.
4. **Secrets never in the repo.** Use environment variables and `.env.example`.
5. **Fail closed by default** in the firewall path: if detection fails, block, do not pass raw text through.
6. **Every module ships with tests.** No feature is done without tests.
7. **No legal claims.** The project supports DPDP-aligned safeguards; it does not certify compliance.
8. **Verify, do not invent.** If you are unsure about an algorithm (Verhoeff, GSTIN checksum, Luhn) or a library API, say so and check the reference rather than guessing.

## 4. Tech stack
- Python 3.12, FastAPI, Uvicorn, Pydantic v2
- PostgreSQL, Redis, Qdrant (or pgvector), MinIO
- Detection: custom recognizers (Presidio optional, decided in ADR-001), spaCy or transformer NER, ONNX runtime for speed
- Crypto: `cryptography` (AES-256-GCM, HMAC), envelope encryption
- Workers: ARQ or Celery
- Testing: pytest, Hypothesis (property tests), Locust or k6 (load)
- Tooling: Ruff, mypy, pre-commit, Docker Compose, GitHub Actions

## 5. Architecture (summary)
```
Client / Agent / RAG app
  -> API gateway (auth, rate limit, request id)
  -> Sanitize pipeline: normalize -> detect -> resolve overlaps -> policy -> tokenize
        -> Vault (Redis + Postgres, AES-GCM, TTL)
  -> LLM proxy (OpenAI-compatible, streaming, retries, circuit breaker, response scan)
  -> Ingestion workers: parse -> OCR -> sanitize -> chunk -> embed -> vector DB
  -> Audit log (hash-chained, zero-PII) + metrics and traces
```
Full detail lives in `docs/design.md` and `docs/research.md` (copy the two project documents there).

## 6. Repository layout
```
indiapii-shield/
  AGENTS.md  README.md  pyproject.toml  .env.example
  docs/ (design.md, research.md, threat-model.md, adr/, evaluation.md)
  app/
    api/  detection/  policy/  vault/  proxy/  ingestion/  audit/  observability/
  workers/
  data/ (generators/, templates/, eval/)
  tests/ (unit/, property/, integration/, load/)
  deploy/ (docker-compose.yml, Dockerfile)
  .github/workflows/
```

## 7. Coding conventions
- Type hints everywhere; mypy clean. Ruff for lint and format.
- Small pure functions for validators and recognizers (easy to test).
- One recognizer per entity type under `app/detection/recognizers/`, each exposing a common interface: `find(text) -> list[Candidate]`.
- Every Candidate has: `entity_type`, `start`, `end`, `confidence`, `source` (regex, checksum, context, ner).
- Config through Pydantic settings. No global mutable state.
- Docstrings explain *why*, not *what*.
- Commit messages: `type(scope): summary` (for example `feat(detection): add Aadhaar Verhoeff validator`).
- Each significant decision gets a short ADR in `docs/adr/` (context, options, decision, trade-offs).

## 8. Definition of done (for every task)
- [ ] Code implemented and typed
- [ ] Unit tests (and property tests where there is an algorithm)
- [ ] Lint, format and mypy pass
- [ ] No PII in logs or test output
- [ ] Docs or ADR updated if a decision was made
- [ ] Short summary written for the human

## 9. Roadmap (8 weeks)
| Week | Deliverable |
|---|---|
| 1 | Repo, CI, Docker Compose, synthetic data generator, normalization, first validators |
| 2 | Full Indian recognizer set, NER layer, resolver, evaluation harness |
| 3 | Policy engine, tokenizer, encrypted vault, `/v1/sanitize` and `/v1/desanitize` |
| 4 | Audit log with hash chain and verifier, auth, rate limiting, log scrubbing |
| 5 | LLM proxy (mock and real provider), streaming, retries, circuit breaker |
| 6 | Ingestion workers, OCR, vector DB, query path, RAG demo |
| 7 | Load tests, tuning, ablation table, dashboard |
| 8 | Docs, ADRs, README trade-offs, deploy, demo video |

## 10. Task backlog: Week 1 (work in this order, one task at a time)

**T1. Project scaffold**
- Create the repo layout above with `pyproject.toml`, Ruff, mypy, pytest, pre-commit.
- Add GitHub Actions running lint, type check and tests.
- Add `docs/adr/001-detection-framework.md` as a draft (Presidio vs custom). Human decides.
- Done when: `pytest` runs (even with one placeholder test) and CI is green.

**T2. Text normalization** (`app/detection/normalize.py`)
- Unicode NFKC, strip zero-width characters, convert Devanagari and other Indic digits to ASCII, normalize whitespace.
- Keep an offset map so detected spans map back to the original text.
- Tests: obfuscated numbers, mixed scripts, offsets stay correct.

**T3. Validators** (`app/detection/validators.py`)
- Verhoeff (Aadhaar), Luhn (cards), PAN structure, GSTIN check character, IFSC format, Indian mobile format.
- Property tests with Hypothesis: valid numbers pass, single-digit corruptions fail.
- Cite the reference algorithm in a comment. Do not guess checksum tables.

**T4. Synthetic data generator** (`data/generators/`)
- Generate *valid* synthetic Aadhaar, PAN, GSTIN, IFSC, UPI IDs, phones using the validators in reverse.
- Document templates (bank statement, KYC form, support chat) in English, Hindi and Hinglish, producing text plus ground-truth spans in JSONL.
- Hard negatives: order IDs, tracking numbers, 12-digit non-Aadhaar numbers, random dates.
- Fixed random seed for reproducibility. Add a clear README noting all data is synthetic.

**T5. First recognizers and evaluation harness**
- Regex recognizers for the entities above, using validators and context words.
- `eval/run_eval.py` computes precision, recall, F1 per entity type (strict and partial span match) on the generated set and prints a table.
- Done when: a baseline table exists and is saved in `docs/evaluation.md`.

## 11. How to start (first message to the AI)
Do task T1 only. Before coding, restate the plan in your own words, list any questions, and wait for my go-ahead.

## 12. Things to remind the human about
- Keep a decisions log: every time we choose between options, write it down.
- Never tune on the held-out test set.
- Ask for a code review of anything security-related (crypto, vault, audit chain) before moving on.
- Update this file when the plan changes, so any AI model picking up the work has current context.
