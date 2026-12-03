from __future__ import annotations

import re

# Verhoeff (1969) dihedral group D_5 tables.
# Reference: J. Verhoeff, "Error Detecting Decimal Codes", Mathematical Centre Tract 29 (1969);
# also documented in UIDAI Aadhaar specification and Wikipedia ("Verhoeff algorithm").
_VERHOEFF_D: tuple[tuple[int, ...], ...] = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)

# Row i is the i-th power of permutation p[1] = (1, 5, 7, 6, 2, 8, 3, 0, 9, 4) (order 8).
_VERHOEFF_P: tuple[tuple[int, ...], ...] = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

_VERHOEFF_INV: tuple[int, ...] = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)

# GSTN Mod-36 alphabet (values 0..35).
# Reference: GSTN Goods and Services Tax Identification Number (GSTIN) checksum specification.
_GSTIN_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_GSTIN_CHAR_TO_VAL: dict[str, int] = {ch: idx for idx, ch in enumerate(_GSTIN_ALPHABET)}
_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

# Income Tax PAN: 4th character denotes entity type (A, B, C, F, G, H, L, J, P, T).
_PAN_RE = re.compile(r"^[A-Z]{3}[ABCFGHLJPT][A-Z][0-9]{4}[A-Z]$")

# RBI IFSC: 4-letter bank code, literal '0', and 6-character branch code.
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")

_ASCII_DIGITS_RE = re.compile(r"^[0-9]+$")


def _strip_separators(value: str) -> str:
    return value.replace(" ", "").replace("-", "")


def verhoeff_check_digit(digits: str) -> str:
    """Compute the trailing Verhoeff check digit for an ASCII digit payload."""
    if not digits or not _ASCII_DIGITS_RE.fullmatch(digits):
        raise ValueError("Verhoeff payload must be a non-empty ASCII digit string")

    checksum = 0
    for idx, ch in enumerate(reversed(digits), start=1):
        checksum = _VERHOEFF_D[checksum][_VERHOEFF_P[idx % 8][int(ch)]]
    return str(_VERHOEFF_INV[checksum])


def is_valid_verhoeff(digits: str) -> bool:
    """Return True if an ASCII digit string (including trailing check digit) passes Verhoeff."""
    if not digits or not _ASCII_DIGITS_RE.fullmatch(digits):
        return False

    checksum = 0
    for idx, ch in enumerate(reversed(digits)):
        checksum = _VERHOEFF_D[checksum][_VERHOEFF_P[idx % 8][int(ch)]]
    return checksum == 0


def is_valid_aadhaar(value: str) -> bool:
    """Validate an Aadhaar number (12 digits, first digit 2-9, valid Verhoeff checksum)."""
    digits = _strip_separators(value)
    if len(digits) != 12 or not _ASCII_DIGITS_RE.fullmatch(digits):
        return False
    if digits[0] in ("0", "1"):
        return False
    return is_valid_verhoeff(digits)


def luhn_check_digit(digits: str) -> str:
    """Compute the trailing Luhn (ISO/IEC 7812-1) mod-10 check digit for a digit payload."""
    if not digits or not _ASCII_DIGITS_RE.fullmatch(digits):
        raise ValueError("Luhn payload must be a non-empty ASCII digit string")

    total = 0
    for idx, ch in enumerate(reversed(digits)):
        val = int(ch)
        if idx % 2 == 0:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return str((10 - (total % 10)) % 10)


def is_valid_luhn(digits: str) -> bool:
    """Return True if an ASCII digit string passes the Luhn mod-10 checksum."""
    if not digits or not _ASCII_DIGITS_RE.fullmatch(digits):
        return False

    total = 0
    for idx, ch in enumerate(reversed(digits)):
        val = int(ch)
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def is_valid_card_number(value: str) -> bool:
    """Validate a payment card number (13-19 digits and Luhn mod-10 valid)."""
    digits = _strip_separators(value)
    if not (13 <= len(digits) <= 19) or not _ASCII_DIGITS_RE.fullmatch(digits):
        return False
    return is_valid_luhn(digits)


def is_valid_pan(value: str) -> bool:
    """Validate a 10-character Indian PAN including entity-status code at index 3."""
    candidate = value.strip().upper()
    return _PAN_RE.fullmatch(candidate) is not None


def gstin_check_char(prefix14: str) -> str:
    """Compute the 15th GSTIN check character using the GSTN weighted mod-36 algorithm."""
    candidate = prefix14.strip().upper()
    if len(candidate) != 14:
        raise ValueError("GSTIN prefix must be exactly 14 characters")

    total = 0
    mod = len(_GSTIN_ALPHABET)
    for idx, ch in enumerate(candidate):
        code_val = _GSTIN_CHAR_TO_VAL.get(ch)
        if code_val is None:
            raise ValueError("GSTIN prefix contains an unsupported character")
        factor = 1 if idx % 2 == 0 else 2
        product = code_val * factor
        total += (product // mod) + (product % mod)

    remainder = total % mod
    return _GSTIN_ALPHABET[(mod - remainder) % mod]


def _is_valid_gst_state_code(code_str: str) -> bool:
    code = int(code_str)
    return 1 <= code <= 38 or code in (97, 99)


def is_valid_gstin(value: str) -> bool:
    """Validate a 15-character GSTIN (state code, structure, and mod-36 check character)."""
    candidate = value.strip().upper()
    if _GSTIN_RE.fullmatch(candidate) is None:
        return False
    if not _is_valid_gst_state_code(candidate[:2]):
        return False
    return gstin_check_char(candidate[:14]) == candidate[14]


def is_valid_ifsc(value: str) -> bool:
    """Validate an 11-character RBI IFSC code."""
    candidate = value.strip().upper()
    return _IFSC_RE.fullmatch(candidate) is not None


def is_valid_indian_mobile(value: str) -> bool:
    """Validate an Indian 10-digit mobile number (starts with 6-9, optional +91/91/0)."""
    compact = _strip_separators(value.strip())
    if compact.startswith("+91"):
        national = compact[3:]
    elif len(compact) == 12 and compact.startswith("91"):
        national = compact[2:]
    elif len(compact) == 11 and compact.startswith("0"):
        national = compact[1:]
    else:
        national = compact

    if len(national) != 10 or not _ASCII_DIGITS_RE.fullmatch(national):
        return False
    return national[0] in ("6", "7", "8", "9")
