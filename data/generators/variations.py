from __future__ import annotations

import random

_DEVANAGARI_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")
_ZERO_WIDTH_POOL = ("\u200b", "\u200c", "\u200d")


def to_devanagari_digits(text: str) -> str:
    """Convert ASCII digits 0-9 into Devanagari numerals."""
    return text.translate(_DEVANAGARI_DIGITS)


def insert_zero_width(rng: random.Random, text: str, count: int = 2) -> str:
    """Inject zero-width characters inside a string to simulate adversarial obfuscation."""
    if len(text) < 3:
        return text
    positions = sorted(rng.sample(range(1, len(text)), k=min(count, len(text) - 1)))
    chars = list(text)
    for offset, pos in enumerate(positions):
        chars.insert(pos + offset, rng.choice(_ZERO_WIDTH_POOL))
    return "".join(chars)


def inject_variation(
    entity_type: str,
    canonical: str,
    rng: random.Random,
    *,
    allow_obfuscation: bool = True,
) -> tuple[str, tuple[str, ...]]:
    """Apply realistic formatting or obfuscation variations to a canonical entity value."""
    tags: list[str] = []
    surface = canonical

    if entity_type == "AADHAAR":
        fmt = rng.choice(("canonical", "spaces", "hyphens"))
        if fmt == "spaces":
            surface = f"{canonical[:4]} {canonical[4:8]} {canonical[8:]}"
            tags.append("spaces")
        elif fmt == "hyphens":
            surface = f"{canonical[:4]}-{canonical[4:8]}-{canonical[8:]}"
            tags.append("hyphens")
        else:
            tags.append("canonical")

        if allow_obfuscation and rng.random() < 0.25:
            surface = to_devanagari_digits(surface)
            tags.append("devanagari_digits")
        if allow_obfuscation and rng.random() < 0.20:
            surface = insert_zero_width(rng, surface)
            tags.append("zero_width")
        return surface, tuple(tags)

    if entity_type == "PHONE":
        fmt = rng.choice(
            ("canonical", "plus91_space", "plus91_hyphen", "prefix91", "leading_zero", "hyphen")
        )
        if fmt == "plus91_space":
            surface = f"+91 {canonical}"
        elif fmt == "plus91_hyphen":
            surface = f"+91-{canonical[:5]}-{canonical[5:]}"
        elif fmt == "prefix91":
            surface = f"91{canonical}"
        elif fmt == "leading_zero":
            surface = f"0{canonical}"
        elif fmt == "hyphen":
            surface = f"{canonical[:5]}-{canonical[5:]}"
        tags.append(fmt)

        if allow_obfuscation and rng.random() < 0.20:
            surface = to_devanagari_digits(surface)
            tags.append("devanagari_digits")
        if allow_obfuscation and rng.random() < 0.15:
            surface = insert_zero_width(rng, surface)
            tags.append("zero_width")
        return surface, tuple(tags)

    if entity_type in ("PAN", "GSTIN", "IFSC"):
        if rng.random() < 0.30:
            surface = surface.lower()
            tags.append("lowercase")
        else:
            tags.append("canonical")
        if allow_obfuscation and rng.random() < 0.15:
            surface = to_devanagari_digits(surface)
            tags.append("devanagari_digits")
        if allow_obfuscation and rng.random() < 0.15:
            surface = insert_zero_width(rng, surface)
            tags.append("zero_width")
        return surface, tuple(tags)

    if entity_type == "UPI_ID":
        if rng.random() < 0.20:
            surface = surface.upper()
            tags.append("uppercase")
        else:
            tags.append("canonical")
        if allow_obfuscation and rng.random() < 0.15:
            surface = insert_zero_width(rng, surface, count=1)
            tags.append("zero_width")
        return surface, tuple(tags)

    if entity_type in ("CARD_NUMBER", "AADHAAR_VID"):
        fmt = rng.choice(("canonical", "spaces", "hyphens"))
        if fmt == "spaces":
            surface = " ".join(canonical[i : i + 4] for i in range(0, len(canonical), 4))
            tags.append("spaces")
        elif fmt == "hyphens":
            surface = "-".join(canonical[i : i + 4] for i in range(0, len(canonical), 4))
            tags.append("hyphens")
        else:
            tags.append("canonical")
        if allow_obfuscation and rng.random() < 0.15:
            surface = to_devanagari_digits(surface)
            tags.append("devanagari_digits")
        if allow_obfuscation and rng.random() < 0.15:
            surface = insert_zero_width(rng, surface)
            tags.append("zero_width")
        return surface, tuple(tags)

    if entity_type in ("BANK_ACCOUNT", "PIN_CODE", "DOB"):
        if allow_obfuscation and rng.random() < 0.15:
            surface = to_devanagari_digits(surface)
            tags.append("devanagari_digits")
        else:
            tags.append("canonical")
        return surface, tuple(tags)

    if entity_type in ("VOTER_ID", "PASSPORT", "VEHICLE_REG"):
        if entity_type == "VEHICLE_REG" and rng.random() < 0.4:
            surface = f"{canonical[:2]}-{canonical[2:4]}-{canonical[4:6]}-{canonical[6:]}"
            tags.append("hyphens")
        elif rng.random() < 0.25:
            surface = surface.lower()
            tags.append("lowercase")
        else:
            tags.append("canonical")
        if allow_obfuscation and rng.random() < 0.15:
            surface = insert_zero_width(rng, surface, count=1)
            tags.append("zero_width")
        return surface, tuple(tags)

    raise ValueError(f"Unsupported entity type: {entity_type}")
