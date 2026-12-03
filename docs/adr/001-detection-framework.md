# ADR-001: Detection Framework (Presidio vs. Custom Recognizer Engine)

- **Status:** Accepted (Option B)
- **Date:** 2026-12-03

## Context
IndiaPII Shield needs a hybrid PII detection pipeline targeting Indian personal identifiers (Aadhaar, PAN, GSTIN, IFSC, UPI IDs, Indian phone numbers, etc.) plus contextual/NER signals in English, Hindi, and Hinglish. The detection layer must support:
- Script and zero-width normalization with exact character offset mapping back to the original text.
- Deterministic checksum validation (Verhoeff, Luhn, GSTIN check character) alongside regex and context scoring.
- Low-latency execution suitable for an inline LLM proxy and batch RAG ingestion.
- Clear, inspectable code that is easy to test, benchmark, and explain.

## Options Considered

### Option A: Microsoft Presidio (`presidio-analyzer` + custom Indian recognizers)
Use Presidio's `AnalyzerEngine` as the orchestration layer, registering custom `PatternRecognizer` subclasses for Indian entities alongside Presidio's built-in recognizers and spaCy NER integration.

- **Pros:**
  - Built-in overlap resolution, score aggregation, and `RecognizerResult` schema.
  - Recognized open-source baseline in industry and portfolio discussions.
  - Ready-made hooks for spaCy/Transformers NER models.
- **Cons:**
  - Pulls in heavy dependencies (`spacy`, `tldextract`, etc.) and startup/memory overhead even when running regex + checksum paths.
  - Presidio's default pipeline runs on raw text before custom normalization, making Indic digit / zero-width offset mapping awkward to integrate cleanly.
  - Overlap resolution and context scoring rules are harder to customize or ablate when debugging false positives on Indian IDs.

### Option B: Custom Lightweight Engine (`app/detection/`)
Build a minimal, typed detection pipeline with:
1. A dedicated normalizer producing `(normalized_text, offset_map)`.
2. Small, pure recognizer modules (`find(text) -> list[Candidate]`) with explicit checksum validators.
3. Explicit overlap resolution and context-scoring functions, plus an optional ONNX/NER stage.

- **Pros:**
  - Zero hidden framework magic; every line of normalization, validation, and scoring is transparent and interview-ready.
  - Clean offset mapping between normalized and original spans.
  - Minimal dependencies and fast startup/latency for inline proxy paths.
  - Easy to run ablation studies (regex only vs. +checksum vs. +context vs. +NER).
- **Cons:**
  - We must implement and test overlap resolution, context boosting, and NER integration ourselves.
  - Requires building our own adapters if we later want non-Indian recognizers (though standard entities like email/URL/card are straightforward).

### Option C: Custom Engine Core with Optional Presidio Benchmark Adapter
Implement Option B as the primary firewall detection engine, and optionally compare against Presidio as an external baseline in evaluation benchmarks.

## Decision
**Accepted: Option B (Custom Lightweight Engine).** We will implement pure, typed recognizer modules under `app/detection/recognizers/` running on `NormalizedText` with explicit checksum validators, context scoring, and overlap resolution. An optional Presidio comparison can still be added later as an external benchmark script without coupling runtime detection to Presidio.

## Trade-offs to Weigh
- **Control & explainability vs. batteries included:** Custom gives full control over Indic normalization and latency; Presidio provides prebuilt scaffolding at the cost of heavier dependencies and less transparent internals.
- **Scope:** Because Indian PII accuracy depends heavily on normalization + checksums + Hindi/Hinglish context, even Option A requires writing custom Indian recognizers from scratch.
