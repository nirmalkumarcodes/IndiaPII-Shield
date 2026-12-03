import pytest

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


def test_verhoeff_published_vectors() -> None:
    # Published Wikipedia Verhoeff test vector: "236" -> check digit "3" -> "2363"
    assert verhoeff_check_digit("236") == "3"
    assert is_valid_verhoeff("2363") is True
    assert is_valid_verhoeff("2364") is False
    # Adjacent transpositions must fail Verhoeff
    assert is_valid_verhoeff("3263") is False
    assert is_valid_verhoeff("2633") is False
    assert is_valid_verhoeff("2336") is False

    # Additional deterministic vectors
    assert verhoeff_check_digit("0") == "4"
    assert is_valid_verhoeff("04") is True
    assert verhoeff_check_digit("20000000000") == "9"
    assert is_valid_verhoeff("200000000009") is True


def test_verhoeff_rejects_invalid_inputs_without_echoing() -> None:
    assert is_valid_verhoeff("") is False
    assert is_valid_verhoeff("123a") is False
    assert is_valid_verhoeff("²3") is False

    for bad in ("", "12a", "²"):
        with pytest.raises(ValueError) as exc_info:
            verhoeff_check_digit(bad)
        assert bad not in str(exc_info.value) or bad == ""


def test_aadhaar_validation_synthetic() -> None:
    valid_aadhaar = "200000000009"
    assert is_valid_aadhaar(valid_aadhaar) is True
    assert is_valid_aadhaar("2000 0000 0009") is True
    assert is_valid_aadhaar("2000-0000-0009") is True

    # Leading 0 or 1 is disallowed by UIDAI even if Verhoeff checksum passes
    zero_prefixed = "00000000000" + verhoeff_check_digit("00000000000")
    one_prefixed = "10000000000" + verhoeff_check_digit("10000000000")
    assert is_valid_verhoeff(zero_prefixed) is True
    assert is_valid_verhoeff(one_prefixed) is True
    assert is_valid_aadhaar(zero_prefixed) is False
    assert is_valid_aadhaar(one_prefixed) is False

    # Wrong length or bad checksum
    assert is_valid_aadhaar("200000000008") is False
    assert is_valid_aadhaar("20000000009") is False


def test_luhn_published_vectors_and_card_numbers() -> None:
    # Published ISO/IEC 7812 / Wikipedia Luhn vector: "7992739871" -> "3"
    assert luhn_check_digit("7992739871") == "3"
    assert is_valid_luhn("79927398713") is True
    assert is_valid_luhn("79927398714") is False
    assert is_valid_luhn("") is False
    assert is_valid_luhn("7992739871a") is False

    # Synthetic 16-digit card number built via Luhn helper
    card_payload = "400000000000000"
    card = card_payload + luhn_check_digit(card_payload)
    assert is_valid_card_number(card) is True
    assert is_valid_card_number(f"{card[:4]}-{card[4:8]}-{card[8:12]}-{card[12:]}") is True
    assert is_valid_card_number(card[:-1] + str((int(card[-1]) + 1) % 10)) is False
    # Too short for a payment card (< 13 digits)
    assert is_valid_card_number("79927398713") is False


def test_pan_validation_synthetic() -> None:
    assert is_valid_pan("AAACP0000A") is True
    assert is_valid_pan("abcpk1234f") is True
    # Invalid 4th character ('D' is not a valid Income Tax entity status code)
    assert is_valid_pan("ABCDE0000F") is False
    # Wrong length or digit/letter positions
    assert is_valid_pan("AAACP000A") is False
    assert is_valid_pan("AA1CP0000A") is False


def test_gstin_checksum_and_validation_synthetic() -> None:
    # Hand-verified synthetic GSTIN: 27 (Maharashtra) + AAAAA0000A + 1 + Z -> '2'
    stub = "27AAAAA0000A1Z"
    assert gstin_check_char(stub) == "2"
    assert is_valid_gstin(stub + "2") is True
    assert is_valid_gstin("27aaaaa0000a1z2") is True

    # Corrupted check character
    assert is_valid_gstin(stub + "3") is False
    # Invalid state code 00
    assert is_valid_gstin("00AAAAA0000A1Z" + gstin_check_char("00AAAAA0000A1Z")) is False
    # Missing 'Z' at position 13
    assert is_valid_gstin("27AAAAA0000A1X" + gstin_check_char("27AAAAA0000A1X")) is False

    for bad in ("27AAAAA0000A1", "27AAAAA0000A1$"):
        with pytest.raises(ValueError) as exc_info:
            gstin_check_char(bad)
        assert bad not in str(exc_info.value)


def test_ifsc_validation_synthetic() -> None:
    assert is_valid_ifsc("SBIN0000001") is True
    assert is_valid_ifsc("hdfc0001234") is True
    assert is_valid_ifsc("SBIN1000001") is False  # 5th char must be '0'
    assert is_valid_ifsc("SBI0000001") is False
    assert is_valid_ifsc("SBIN00000001") is False


def test_indian_mobile_validation_synthetic() -> None:
    assert is_valid_indian_mobile("9000000000") is True
    assert is_valid_indian_mobile("+91 90000-00000") is True
    assert is_valid_indian_mobile("919000000000") is True
    assert is_valid_indian_mobile("06000000000") is True
    assert is_valid_indian_mobile("5000000000") is False  # Must start with 6-9
    assert is_valid_indian_mobile("900000000") is False
    assert is_valid_indian_mobile("+91 5000000000") is False
