import string

from hypothesis import given
from hypothesis import strategies as st

from app.detection.validators import (
    gstin_check_char,
    is_valid_aadhaar,
    is_valid_card_number,
    is_valid_gstin,
    is_valid_ifsc,
    is_valid_indian_mobile,
    is_valid_luhn,
    is_valid_pan,
    is_valid_verhoeff,
    luhn_check_digit,
    verhoeff_check_digit,
)

_GSTIN_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_PAN_STATUS_CODES = "ABCFGHLJPT"
_VALID_GST_STATE_CODES = [f"{code:02d}" for code in range(1, 39)] + ["97", "99"]


@given(payload=st.text(alphabet=string.digits, min_size=1, max_size=24))
def test_verhoeff_valid_and_single_digit_corruption(payload: str) -> None:
    valid = payload + verhoeff_check_digit(payload)
    assert is_valid_verhoeff(valid) is True

    for idx, orig_ch in enumerate(valid):
        for replacement in string.digits:
            if replacement == orig_ch:
                continue
            corrupted = valid[:idx] + replacement + valid[idx + 1 :]
            assert is_valid_verhoeff(corrupted) is False


@given(payload=st.text(alphabet=string.digits, min_size=1, max_size=24))
def test_verhoeff_adjacent_transposition_fails(payload: str) -> None:
    valid = payload + verhoeff_check_digit(payload)
    for idx in range(len(valid) - 1):
        if valid[idx] == valid[idx + 1]:
            continue
        transposed = valid[:idx] + valid[idx + 1] + valid[idx] + valid[idx + 2 :]
        assert is_valid_verhoeff(transposed) is False


@given(
    first_digit=st.sampled_from("23456789"),
    rest_digits=st.text(alphabet=string.digits, min_size=10, max_size=10),
)
def test_aadhaar_valid_and_single_digit_corruption(
    first_digit: str,
    rest_digits: str,
) -> None:
    payload = first_digit + rest_digits
    aadhaar = payload + verhoeff_check_digit(payload)
    assert is_valid_aadhaar(aadhaar) is True

    for idx, orig_ch in enumerate(aadhaar):
        for replacement in string.digits:
            if replacement == orig_ch:
                continue
            corrupted = aadhaar[:idx] + replacement + aadhaar[idx + 1 :]
            assert is_valid_aadhaar(corrupted) is False


@given(payload=st.text(alphabet=string.digits, min_size=12, max_size=18))
def test_luhn_and_card_valid_and_single_digit_corruption(payload: str) -> None:
    card = payload + luhn_check_digit(payload)
    assert is_valid_luhn(card) is True
    assert is_valid_card_number(card) is True

    for idx, orig_ch in enumerate(card):
        for replacement in string.digits:
            if replacement == orig_ch:
                continue
            corrupted = card[:idx] + replacement + card[idx + 1 :]
            assert is_valid_luhn(corrupted) is False
            assert is_valid_card_number(corrupted) is False


@given(
    state=st.sampled_from(_VALID_GST_STATE_CODES),
    pan_prefix=st.text(alphabet=string.ascii_uppercase, min_size=3, max_size=3),
    pan_status=st.sampled_from(_PAN_STATUS_CODES),
    pan_fifth=st.sampled_from(string.ascii_uppercase),
    pan_digits=st.text(alphabet=string.digits, min_size=4, max_size=4),
    pan_last=st.sampled_from(string.ascii_uppercase),
    entity=st.sampled_from("123456789" + string.ascii_uppercase),
)
def test_gstin_valid_and_single_char_corruption(
    state: str,
    pan_prefix: str,
    pan_status: str,
    pan_fifth: str,
    pan_digits: str,
    pan_last: str,
    entity: str,
) -> None:
    pan = pan_prefix + pan_status + pan_fifth + pan_digits + pan_last
    assert is_valid_pan(pan) is True

    stub = f"{state}{pan}{entity}Z"
    gstin = stub + gstin_check_char(stub)
    assert is_valid_gstin(gstin) is True

    # Corrupting any single character in a valid GSTIN must break structure or checksum.
    for idx, orig_ch in enumerate(gstin):
        for replacement in _GSTIN_ALPHABET:
            if replacement == orig_ch:
                continue
            corrupted = gstin[:idx] + replacement + gstin[idx + 1 :]
            assert is_valid_gstin(corrupted) is False


@given(
    bank=st.text(alphabet=string.ascii_uppercase, min_size=4, max_size=4),
    branch=st.text(alphabet=string.ascii_uppercase + string.digits, min_size=6, max_size=6),
)
def test_ifsc_valid_and_fifth_char_corruption(bank: str, branch: str) -> None:
    ifsc = f"{bank}0{branch}"
    assert is_valid_ifsc(ifsc) is True
    assert is_valid_ifsc(f"{bank}1{branch}") is False


@given(
    first=st.sampled_from("6789"),
    rest=st.text(alphabet=string.digits, min_size=9, max_size=9),
    prefix=st.sampled_from(["", "+91", "91", "0"]),
)
def test_indian_mobile_valid_prefixes(first: str, rest: str, prefix: str) -> None:
    assert is_valid_indian_mobile(prefix + first + rest) is True
