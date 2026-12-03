from __future__ import annotations

import re

from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates
from app.detection.validators import is_valid_indian_mobile

_PATTERN = re.compile(
    r"(?<![0-9A-Za-z+])(?:\+91[ -]?|91[ -]?|0)?[6-9][0-9]{4}[ -]?[0-9]{5}(?![0-9A-Za-z])"
)
_CONTEXT_KEYWORDS = (
    "phone",
    "mobile",
    "mob",
    "call",
    "callback",
    "contact",
    "whatsapp",
    "sms",
    "मोबाइल",
    "फोन",
    "फ़ोन",
    "नंबर",
)


class PhoneRecognizer:
    """Detect 10-digit Indian mobile numbers with optional +91/91/0 prefixes."""

    entity_type = "PHONE"

    def find_normalized(self, norm: NormalizedText) -> list[Candidate]:
        return find_regex_candidates(
            norm,
            entity_type=self.entity_type,
            pattern=_PATTERN,
            base_confidence=0.80,
            base_source="regex",
            context_keywords=_CONTEXT_KEYWORDS,
            context_boost=0.14,
            validator=is_valid_indian_mobile,
        )

    def find(self, text: str) -> list[Candidate]:
        return self.find_normalized(normalize(text))


_DEFAULT = PhoneRecognizer()


def find(text: str) -> list[Candidate]:
    """Find Indian mobile phone candidates in raw text."""
    return _DEFAULT.find(text)
