# ADR-005: v1.1 PERSON NER Policy & Default LOCATION/ORG Handling

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
In the v1.1 NER ablation (`results/v1_1_ner_ablation.json`), enabling `use_ner=True` raised `PERSON` recall from `0.0%` to `77.5%` (`31/40`), but caused `33.33%` (`40/120`) hard-negative over-masking because `en_core_web_sm` tagged capitalized city/hub phrases (`Pune Hub`, `Hyderabad Desk`, `Kolkata Branch`) as `GPE`/`LOC` (`LOCATION`), and `default_policy.yaml` defaulted `LOCATION` to `mask`.

Meanwhile, ungated spaCy NER achieved `p95 = 14.49 ms` per 1-page document.

## Decision
1. Set `LOCATION.action: allow` in `app/policy/default_policy.yaml` (matching `ORG.action: allow`), while keeping `PERSON.action: tokenize` (`min_confidence: 0.50`). Tenants that require city/address masking can override `LOCATION.action: mask` in their tenant policy.
2. Keep `has_ner_cues()` lightweight cue-gating as an optional fast-path for purely numeric/structured payloads, knowing ungated `en_core_web_sm` `p95` is already ~14.5 ms.

## Trade-offs
- **Over-masking vs. location redaction:** Eliminates false-positive masking on benign business/city hub names (`0.00%` over-masking) at the cost of not masking standalone `LOCATION` entities by default.
