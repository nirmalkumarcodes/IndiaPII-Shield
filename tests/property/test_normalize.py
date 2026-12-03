import unicodedata

from hypothesis import given
from hypothesis import strategies as st

from app.detection.normalize import ZERO_WIDTH_CHARS, normalize, to_original_span


@given(text=st.text())
def test_normalize_invariants(text: str) -> None:
    res = normalize(text)

    assert len(res.offset_map) == len(res.text)

    prev_start = 0
    prev_end = 0
    for start, end in res.offset_map:
        assert 0 <= start < end <= len(text)
        assert start >= prev_start
        assert end >= prev_end
        prev_start = start
        prev_end = end

    # No zero-width or format characters remain
    for ch in res.text:
        assert ch not in ZERO_WIDTH_CHARS
        assert unicodedata.category(ch) != "Cf"

    # No non-ASCII decimal digits remain
    for ch in res.text:
        if unicodedata.category(ch) == "Nd":
            assert ch.isascii()

    # Whitespace is always a single ASCII space with no consecutive whitespace
    for idx, ch in enumerate(res.text):
        if ch.isspace():
            assert ch == " "
            if idx > 0:
                assert not res.text[idx - 1].isspace()

    # ASCII hyphens are never removed
    assert res.text.count("-") >= text.count("-")


@given(text=st.text(), data=st.data())
def test_to_original_span_bounds_and_monotonicity(text: str, data: st.DataObject) -> None:
    res = normalize(text)
    length = len(res.text)

    start = data.draw(st.integers(min_value=0, max_value=length))
    end = data.draw(st.integers(min_value=start, max_value=length))

    orig_start, orig_end = to_original_span(res.offset_map, start, end)
    assert 0 <= orig_start <= orig_end <= len(text)
    if start < end:
        assert orig_start < orig_end
    else:
        assert orig_start == orig_end
