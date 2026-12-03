import unicodedata

import pytest

from app.detection.normalize import normalize, to_original_span


def test_empty_and_zero_width_only_strings() -> None:
    empty = normalize("")
    assert empty.text == ""
    assert empty.offset_map == ()
    assert empty.to_original_span(0, 0) == (0, 0)

    only_zw = normalize("\u200b\u200c\u200d\u2060\ufeff\u00ad")
    assert only_zw.text == ""
    assert only_zw.offset_map == ()
    assert only_zw.to_original_span(0, 0) == (0, 0)


def test_ascii_passthrough_keeps_hyphens_and_exact_offsets() -> None:
    raw = "Ref: 0000-1111-2222"
    res = normalize(raw)
    assert res.text == raw
    assert res.offset_map == tuple((i, i + 1) for i in range(len(raw)))

    start = res.text.index("0000-1111-2222")
    end = start + len("0000-1111-2222")
    orig_start, orig_end = res.to_original_span(start, end)
    assert raw[orig_start:orig_end] == "0000-1111-2222"


def test_strips_zero_width_characters_and_preserves_span() -> None:
    raw = "ID 0000\u200b1111\u200c2222\u200d\ufeff end"
    res = normalize(raw)
    assert res.text == "ID 000011112222 end"

    start = res.text.index("000011112222")
    end = start + 12
    orig_start, orig_end = res.to_original_span(start, end)
    assert raw[orig_start:orig_end] == "0000\u200b1111\u200c2222"

    end_word_start = res.text.index("end")
    orig_end_s, orig_end_e = res.to_original_span(end_word_start, end_word_start + 3)
    assert raw[orig_end_s:orig_end_e] == "end"


def test_converts_devanagari_and_other_indic_digits_to_ascii() -> None:
    # Synthetic digit sequences across Devanagari, Bengali, Gujarati, Tamil, Fullwidth
    raw = "Devanagari ०१२३-४५६७-८९०० | Bengali ০১২৩ | Gujarati ૦૧૨ | Tamil ௧௨௩ | FW ０１２"
    res = normalize(raw)
    assert res.text == (
        "Devanagari 0123-4567-8900 | Bengali 0123 | Gujarati 012 | Tamil 123 | FW 012"
    )

    idx = res.text.index("0123-4567-8900")
    orig_start, orig_end = res.to_original_span(idx, idx + 14)
    assert raw[orig_start:orig_end] == "०१२३-४५६७-८९००"


def test_nfkc_expansion_maps_back_to_original_character() -> None:
    raw = "ﬁle № 99"
    res = normalize(raw)
    assert res.text == "file No 99"

    # Both 'f' and 'i' came from original index 0 ('ﬁ')
    assert res.offset_map[0] == (0, 1)
    assert res.offset_map[1] == (0, 1)
    assert res.to_original_span(0, 4) == (0, 3)
    assert raw[0:3] == "ﬁle"

    no_start = res.text.index("No")
    orig_s, orig_e = res.to_original_span(no_start, no_start + 2)
    assert raw[orig_s:orig_e] == "№"


def test_collapses_whitespace_runs_across_invisible_chars_and_nbsp() -> None:
    raw = "PAN:\t\n \u00a0\u200b  ABCDE0000F   ok"
    res = normalize(raw)
    assert res.text == "PAN: ABCDE0000F ok"

    pan_start = res.text.index("ABCDE0000F")
    orig_s, orig_e = res.to_original_span(pan_start, pan_start + 10)
    assert raw[orig_s:orig_e] == "ABCDE0000F"

    # The collapsed space at index 4 spans the entire original whitespace+ZW run
    assert raw[slice(*res.to_original_span(4, 5))] == "\t\n \u00a0\u200b  "


def test_preserves_consecutive_hyphens() -> None:
    raw = "A--B - C"
    res = normalize(raw)
    assert res.text == "A--B - C"


def test_empty_and_invalid_spans() -> None:
    res = normalize("ab  cd")
    assert res.text == "ab cd"
    assert res.to_original_span(0, 0) == (0, 0)
    assert res.to_original_span(3, 3) == (4, 4)
    assert res.to_original_span(5, 5) == (6, 6)

    for bad_start, bad_end in [(-1, 1), (3, 2), (0, 6), (6, 6)]:
        with pytest.raises(ValueError):
            to_original_span(res.offset_map, bad_start, bad_end)


def test_non_decimal_numeric_characters_do_not_crash() -> None:
    # Vulgar fraction (category No) and Roman numeral (category Nl)
    raw = "½ Ⅻ ²"
    res = normalize(raw)
    # NFKC converts ² -> '2' and ½ -> '1⁄2' and Ⅻ -> 'XII'
    assert "XII" in res.text
    assert res.text.endswith("2")
    assert all(unicodedata.category(c) != "Cf" for c in res.text)
