# ADR-002: Character-by-Character Text Normalization with Offset Mapping

- **Status:** Accepted
- **Date:** 2026-12-03

## Context
Attackers and noisy inputs frequently obfuscate Indian PII using fullwidth characters, ligatures, zero-width characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`), non-ASCII decimal digits (Devanagari, Bengali, Gujarati, Tamil, etc.), and irregular whitespace (tabs, newlines, NBSP, repeated spaces).

At the same time, the firewall's downstream tokenizer must replace or redact the **exact** substring in the caller's original text—not in the normalized string—so surrounding formatting and non-PII text remain intact.

## Options Considered

### Option A: Whole-string normalization (`unicodedata.normalize("NFKC", text)` + regex passes)
Apply `NFKC`, regex whitespace collapse, and character deletion directly on the full string.
- **Pros:** Minimal code and fast in pure C for `NFKC`.
- **Cons:** Length-changing transforms (stripping zero-width chars, collapsing whitespace, `ﬁ` → `fi`) shift indices so regex match spans on normalized text no longer match offsets in the original text.

### Option B: Character-by-character normalization with `(orig_start, orig_end)` offset map
Iterate `enumerate(text)` character by character, stripping invisible/format (`Cf`) characters, applying `NFKC` per character, converting `Nd` decimal digits to ASCII via `unicodedata.digit`, collapsing whitespace runs to a single `' '` (whose span covers the full whitespace run), and keeping hyphens (`-`). Emit a parallel `offset_map` tuple of `(orig_start, orig_end)` pairs alongside the normalized string, plus `to_original_span(offset_map, start, end)`.
- **Pros:**
  - Exact span round-tripping (`to_original_span`) even across 1-to-many `NFKC` expansions, stripped invisible characters, and collapsed whitespace.
  - Pure, deterministic, linear-time $O(n)$ transformation with zero regex backtracking.
  - Preserving hyphens avoids falsely fusing unrelated adjacent numbers (e.g., `"1234-5678"` vs. dates or order IDs) while keeping separator-aware regexes straightforward.
- **Cons:**
  - Slightly slower than a single C-level `unicodedata.normalize` call on huge strings due to the Python per-character loop.
  - Canonical combining sequences that span *multiple* original code points are normalized per code point rather than across code-point boundaries (acceptable for PII identifier matching, though subtle for accented prose).

## Decision
Adopt **Option B** in `app/detection/normalize.py`.

## Trade-offs & Consequences
- Recognizers run exclusively on `NormalizedText.text` and convert candidate spans back via `to_original_span` before overlap resolution or tokenization.
- Keeping hyphens (`-`) means recognizers for Aadhaar, phone numbers, and cards must allow optional spaces or hyphens in their patterns, rather than relying on the normalizer to strip hyphens.
- If a future recognizer needs to match across hyphenated vs. unhyphenated formats without separators, it can strip separators locally on the matched candidate text while still using the original span from `offset_map`.
