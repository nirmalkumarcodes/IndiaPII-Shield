from __future__ import annotations

import random

from faker import Faker

from app.detection.validators import (
    gstin_check_char,
    is_valid_aadhaar,
    is_valid_card_number,
    is_valid_gstin,
    is_valid_ifsc,
    is_valid_indian_mobile,
    is_valid_pan,
    is_valid_verhoeff,
    luhn_check_digit,
    verhoeff_check_digit,
)

_AADHAAR_LEADING = "23456789"
_PAN_STATUS_CODES = "ABCFGHLJPT"
_ASCII_UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_ALNUM_UPPER = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_GST_STATE_CODES: tuple[str, ...] = tuple(f"{c:02d}" for c in range(1, 39)) + ("97", "99")
_GST_ENTITY_CODES = "123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_SYNTHETIC_BANK_CODES = ("DEMO", "MOCK", "TEST", "FICT", "ACME", "EXMP")
_SYNTHETIC_UPI_PSPS = ("okdemo", "testupi", "mockbank", "paydemo", "simupi")
_MOBILE_LEADING = "6789"
_PASSPORT_FIRST = "ABCDEFGHJKLMNPRSTUVWXY"
_RTO_STATES = ("MH", "DL", "KA", "TN", "GJ", "UP", "RJ", "WB")
_DOB_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def generate_aadhaar(rng: random.Random) -> str:
    """Generate a synthetic 12-digit Aadhaar passing UIDAI prefix and Verhoeff checks."""
    first = rng.choice(_AADHAAR_LEADING)
    rest = "".join(str(rng.randint(0, 9)) for _ in range(10))
    payload = first + rest
    candidate = payload + verhoeff_check_digit(payload)
    if not is_valid_aadhaar(candidate):
        raise AssertionError("Generated Aadhaar failed validation")
    return candidate


def generate_pan(rng: random.Random) -> str:
    """Generate a synthetic 10-character PAN matching Income Tax structure rules."""
    prefix = "".join(rng.choice(_ASCII_UPPER) for _ in range(3))
    status = rng.choice(_PAN_STATUS_CODES)
    fifth = rng.choice(_ASCII_UPPER)
    digits = "".join(str(rng.randint(0, 9)) for _ in range(4))
    last = rng.choice(_ASCII_UPPER)
    candidate = f"{prefix}{status}{fifth}{digits}{last}"
    if not is_valid_pan(candidate):
        raise AssertionError("Generated PAN failed validation")
    return candidate


def generate_gstin(rng: random.Random) -> str:
    """Generate a synthetic 15-character GSTIN with a valid mod-36 check character."""
    state = rng.choice(_GST_STATE_CODES)
    pan = generate_pan(rng)
    entity = rng.choice(_GST_ENTITY_CODES)
    stub = f"{state}{pan}{entity}Z"
    candidate = stub + gstin_check_char(stub)
    if not is_valid_gstin(candidate):
        raise AssertionError("Generated GSTIN failed validation")
    return candidate


def generate_ifsc(rng: random.Random) -> str:
    """Generate a synthetic 11-character IFSC code using non-production bank prefixes."""
    bank = rng.choice(_SYNTHETIC_BANK_CODES)
    branch = "".join(rng.choice(_ALNUM_UPPER) for _ in range(6))
    candidate = f"{bank}0{branch}"
    if not is_valid_ifsc(candidate):
        raise AssertionError("Generated IFSC failed validation")
    return candidate


def generate_upi_id(rng: random.Random, faker: Faker) -> str:
    """Generate a synthetic UPI handle using clearly non-production PSP domains."""
    raw_token = "".join(ch for ch in faker.word().lower() if "a" <= ch <= "z")
    stem = raw_token[:8] if raw_token else "user"
    suffix = str(rng.randint(10, 9999))
    sep = rng.choice(("", ".", "_"))
    psp = rng.choice(_SYNTHETIC_UPI_PSPS)
    return f"{stem}{sep}{suffix}@{psp}"


def generate_phone(rng: random.Random) -> str:
    """Generate a synthetic 10-digit Indian mobile number starting with 6-9."""
    first = rng.choice(_MOBILE_LEADING)
    rest = "".join(str(rng.randint(0, 9)) for _ in range(9))
    candidate = first + rest
    if not is_valid_indian_mobile(candidate):
        raise AssertionError("Generated mobile number failed validation")
    return candidate


def generate_card_number(rng: random.Random) -> str:
    """Generate a synthetic 16-digit Luhn-valid payment card number."""
    prefix = rng.choice(("4000", "5100", "6000"))
    rest = "".join(str(rng.randint(0, 9)) for _ in range(11))
    payload = prefix + rest
    candidate = payload + luhn_check_digit(payload)
    if not is_valid_card_number(candidate):
        raise AssertionError("Generated card number failed validation")
    return candidate


def generate_aadhaar_vid(rng: random.Random) -> str:
    """Generate a synthetic 16-digit Verhoeff-valid Aadhaar Virtual ID."""
    payload = "".join(str(rng.randint(0, 9)) for _ in range(15))
    candidate = payload + verhoeff_check_digit(payload)
    if not is_valid_verhoeff(candidate):
        raise AssertionError("Generated Aadhaar VID failed validation")
    return candidate


def generate_bank_account(rng: random.Random) -> str:
    """Generate a synthetic 9-18 digit bank account number."""
    length = rng.randint(9, 16)
    first = str(rng.randint(1, 9))
    rest = "".join(str(rng.randint(0, 9)) for _ in range(length - 1))
    return first + rest


def generate_pin_code(rng: random.Random) -> str:
    """Generate a synthetic 6-digit Indian postal PIN code."""
    return f"{rng.randint(1, 8)}{rng.randint(10000, 99999)}"


def generate_dob(rng: random.Random) -> str:
    """Generate a synthetic date of birth in common Indian formats."""
    day = rng.randint(1, 28)
    month = rng.randint(1, 12)
    year = rng.randint(1960, 2004)
    fmt = rng.choice(("slash", "dash", "iso", "mon"))
    if fmt == "slash":
        return f"{day:02d}/{month:02d}/{year}"
    if fmt == "dash":
        return f"{day:02d}-{month:02d}-{year}"
    if fmt == "iso":
        return f"{year}-{month:02d}-{day:02d}"
    return f"{day:02d} {_DOB_MONTHS[month - 1]} {year}"


def generate_voter_id(rng: random.Random) -> str:
    """Generate a synthetic 10-character Indian EPIC / Voter ID."""
    letters = "".join(rng.choice(_ASCII_UPPER) for _ in range(3))
    digits = "".join(str(rng.randint(0, 9)) for _ in range(7))
    return f"{letters}{digits}"


def generate_passport(rng: random.Random) -> str:
    """Generate a synthetic 8-character Indian passport number."""
    first = rng.choice(_PASSPORT_FIRST)
    second = str(rng.randint(1, 9))
    rest = "".join(str(rng.randint(0, 9)) for _ in range(6))
    return f"{first}{second}{rest}"


def generate_vehicle_reg(rng: random.Random) -> str:
    """Generate a synthetic Indian RTO vehicle registration number."""
    state = rng.choice(_RTO_STATES)
    rto = f"{rng.randint(1, 50):02d}"
    series = "".join(rng.choice(_ASCII_UPPER) for _ in range(2))
    digits = f"{rng.randint(1, 9999):04d}"
    return f"{state}{rto}{series}{digits}"


def generate_entity(entity_type: str, rng: random.Random, faker: Faker) -> str:
    """Dispatch synthetic canonical entity generation by type."""
    if entity_type == "AADHAAR":
        return generate_aadhaar(rng)
    if entity_type == "AADHAAR_VID":
        return generate_aadhaar_vid(rng)
    if entity_type == "CARD_NUMBER":
        return generate_card_number(rng)
    if entity_type == "PAN":
        return generate_pan(rng)
    if entity_type == "GSTIN":
        return generate_gstin(rng)
    if entity_type == "IFSC":
        return generate_ifsc(rng)
    if entity_type == "UPI_ID":
        return generate_upi_id(rng, faker)
    if entity_type == "PHONE":
        return generate_phone(rng)
    if entity_type == "BANK_ACCOUNT":
        return generate_bank_account(rng)
    if entity_type == "PIN_CODE":
        return generate_pin_code(rng)
    if entity_type == "DOB":
        return generate_dob(rng)
    if entity_type == "VOTER_ID":
        return generate_voter_id(rng)
    if entity_type == "PASSPORT":
        return generate_passport(rng)
    if entity_type == "VEHICLE_REG":
        return generate_vehicle_reg(rng)
    raise ValueError(f"Unsupported entity type: {entity_type}")


def generate_non_aadhaar_12digit(rng: random.Random) -> str:
    """Generate a 12-digit lookalike that intentionally fails Aadhaar validation."""
    if rng.random() < 0.4:
        # Invalid UIDAI leading digit (0 or 1)
        first = rng.choice("01")
        rest = "".join(str(rng.randint(0, 9)) for _ in range(11))
        return first + rest

    # Valid prefix 2-9, but deliberately wrong Verhoeff check digit
    valid = generate_aadhaar(rng)
    offset = rng.randint(1, 9)
    bad_check = str((int(valid[-1]) + offset) % 10)
    candidate = valid[:-1] + bad_check
    if is_valid_aadhaar(candidate):
        raise AssertionError("Hard-negative 12-digit number unexpectedly validated as Aadhaar")
    return candidate


def generate_non_card_16digit(rng: random.Random) -> str:
    """Generate a 16-digit lookalike that intentionally fails Luhn validation."""
    valid = generate_card_number(rng)
    bad_check = str((int(valid[-1]) + rng.randint(1, 9)) % 10)
    return valid[:-1] + bad_check


def generate_hard_negative(rng: random.Random, kind: str | None = None) -> tuple[str, str]:
    """Generate a non-PII lookalike (order ID, tracking ID, 12-digit non-Aadhaar, date, etc.)."""
    chosen = kind or rng.choice(
        (
            "non_aadhaar_12digit",
            "non_card_16digit",
            "order_id",
            "tracking_number",
            "date",
            "utr_ref",
            "pin_code",
            "ref_code_8",
        )
    )
    if chosen == "non_aadhaar_12digit":
        return chosen, generate_non_aadhaar_12digit(rng)
    if chosen == "non_card_16digit":
        return chosen, generate_non_card_16digit(rng)
    if chosen == "order_id":
        return chosen, f"ORD-{rng.randint(2024, 2026)}-{rng.randint(100000, 999999)}"
    if chosen == "tracking_number":
        prefix = rng.choice(("AWB", "TRK", "SHIP"))
        return chosen, f"{prefix}{rng.randint(1000000000, 9999999999)}"
    if chosen == "date":
        day = rng.randint(1, 28)
        month = rng.randint(1, 12)
        year = rng.randint(1995, 2026)
        return chosen, f"{day:02d}/{month:02d}/{year}"
    if chosen == "utr_ref":
        return chosen, f"UTR{rng.randint(100000000000, 999999999999)}"
    if chosen == "pin_code":
        return chosen, f"{rng.randint(110001, 855117)}"
    if chosen == "ref_code_8":
        return (
            chosen,
            f"{rng.choice(_PASSPORT_FIRST)}{rng.randint(1, 9)}{rng.randint(100000, 999999)}",
        )
    raise ValueError(f"Unsupported hard negative kind: {chosen}")
