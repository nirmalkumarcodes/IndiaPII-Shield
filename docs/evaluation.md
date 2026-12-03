# Evaluation Baseline (`docs/evaluation.md`)

## Scope & Methodology
- **Pipeline evaluated:** `normalize -> [Aadhaar, GSTIN, PAN, IFSC, UPI_ID, PHONE] recognizers (regex + checksum validators + EN/HI/Hinglish context scoring) -> overlap resolution`.
- **Dataset:** `data/eval/dev.jsonl` (100 synthetic documents across bank statements, KYC forms, and support chats in English, Hindi, and Hinglish, including Devanagari digits, zero-width obfuscation, spacing/hyphen variants, and 256 labeled hard negatives).
- **Held-out discipline:** `data/eval/test.jsonl` was **not** evaluated or tuned against during Week 1 development.
- **Span definitions:**
  - **Strict match:** Predicted `(entity_type, start, end)` equals ground-truth `(entity_type, start, end)` exactly in original-text coordinates.
  - **Partial match:** 1-to-1 greedy pairing where `entity_type` matches and spans overlap (`min(end) > max(start)`).

## Week 1 Baseline Results (`dev.jsonl`)

Command run:
```bash
python -m data.eval.run_eval --input data/eval/dev.jsonl
```

Dataset: `dev.jsonl` (100 synthetic documents)  
Hard-negative false positives: `0 / 256`

| Entity Type | Support | Strict P | Strict R | Strict F1 | Partial P | Partial R | Partial F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AADHAAR | 36 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| GSTIN | 28 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| IFSC | 58 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| PAN | 58 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| PHONE | 65 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| UPI_ID | 50 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| MICRO_AVG | 295 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |

## Interpretation & Known Limitations
- This `1.0000` Week 1 baseline validates end-to-end alignment between character-by-character normalization, `to_original_span` mapping (across Devanagari numerals and zero-width obfuscation), checksum validation (Verhoeff / GSTIN mod-36), and overlap resolution on template-generated synthetic text.
- **Not yet covered (Week 2+):** Unstructured natural prose without template cues, OCR character-confusion errors (e.g., `O`/`0`, `I`/`1`), ambiguous numeric strings (bank account numbers, card numbers, DOBs), and NER entities (`PERSON`, `LOCATION`, `ORGANIZATION`).
