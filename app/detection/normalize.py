from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

# Invisible format characters commonly injected to break regex/token matching.
ZERO_WIDTH_CHARS: frozenset[str] = frozenset(
    {
        "\u00ad",  # Soft hyphen
        "\u180e",  # Mongolian vowel separator
        "\u200b",  # Zero-width space
        "\u200c",  # Zero-width non-joiner
        "\u200d",  # Zero-width joiner
        "\u200e",  # Left-to-right mark
        "\u200f",  # Right-to-left mark
        "\u2060",  # Word joiner
        "\ufeff",  # Zero-width no-break space / BOM
    }
)


@dataclass(frozen=True)
class NormalizedText:
    """Normalized text paired with character-level original-string spans.

    Keeping one ``(orig_start, orig_end)`` tuple per normalized character
    lets downstream recognizers run on clean ASCII/NFKC text while still
    redacting the exact byte/character range in the caller's original text.
    """

    text: str
    offset_map: tuple[tuple[int, int], ...]

    def to_original_span(self, start: int, end: int) -> tuple[int, int]:
        """Map a normalized ``[start, end)`` span back to the original string."""
        return to_original_span(self.offset_map, start, end)


def _is_zero_width(ch: str) -> bool:
    return ch in ZERO_WIDTH_CHARS or unicodedata.category(ch) == "Cf"


def _to_ascii_digit_if_decimal(ch: str) -> str:
    # Restrict to category "Nd" so superscripts/vulgar fractions aren't coerced
    # outside NFKC, while Indic and fullwidth decimal digits map cleanly to 0-9.
    if unicodedata.category(ch) == "Nd":
        return str(unicodedata.digit(ch))
    return ch


def normalize(text: str) -> NormalizedText:
    """Normalize text character by character while preserving span alignment.

    Strips zero-width/format characters, applies NFKC per character, converts
    Unicode decimal digits (including Indic scripts) to ASCII, collapses
    whitespace runs to a single space, and keeps hyphens intact.
    """
    out_chars: list[str] = []
    offset_map: list[tuple[int, int]] = []
    ws_start: int | None = None
    ws_end: int = 0

    def flush_whitespace() -> None:
        nonlocal ws_start
        if ws_start is not None:
            out_chars.append(" ")
            offset_map.append((ws_start, ws_end))
            ws_start = None

    for orig_idx, raw_ch in enumerate(text):
        if _is_zero_width(raw_ch):
            # Invisible chars inside whitespace shouldn't split a single run.
            continue

        orig_span = (orig_idx, orig_idx + 1)
        for ch in unicodedata.normalize("NFKC", raw_ch):
            if _is_zero_width(ch):
                continue
            if ch.isspace():
                if ws_start is None:
                    ws_start = orig_idx
                ws_end = orig_idx + 1
                continue

            flush_whitespace()
            out_chars.append(_to_ascii_digit_if_decimal(ch))
            offset_map.append(orig_span)

    flush_whitespace()
    return NormalizedText(text="".join(out_chars), offset_map=tuple(offset_map))


def to_original_span(
    offset_map: Sequence[tuple[int, int]],
    start: int,
    end: int,
) -> tuple[int, int]:
    """Translate a half-open ``[start, end)`` span in normalized text to original indices."""
    length = len(offset_map)
    if start < 0 or end < start or end > length:
        raise ValueError(f"Invalid normalized span [{start}, {end}) for length {length}")

    if start == end:
        if length == 0:
            return (0, 0)
        if start == length:
            pos = offset_map[-1][1]
            return (pos, pos)
        pos = offset_map[start][0]
        return (pos, pos)

    return (offset_map[start][0], offset_map[end - 1][1])
