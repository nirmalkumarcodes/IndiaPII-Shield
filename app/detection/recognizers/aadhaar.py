from __future__ import annotations

import re

from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates
from app.detection.validators import is_valid_aadhaar

_PATTERN = re.compile(r"(?<![0-9A-Za-z])[2-9][0-9]{3}[ -]?[0-9]{4}[ -]?[0-9]{4}(?![0-9A-Za-z])")
_CONTEXT_KEYWORDS = ("aadhaar", "aadhar", "uid", "uidai", "आधार")


class AadhaarRecognizer:
    """Detect Verhoeff-validated 12-digit Indian Aadhaar numbers."""

    entity_type = "AADHAAR"

    def find_normalized(self, norm: NormalizedText) -> list[Candidate]:
        return find_regex_candidates(
            norm,
            entity_type=self.entity_type,
            pattern=_PATTERN,
            base_confidence=0.90,
            base_source="checksum",
            context_keywords=_CONTEXT_KEYWORDS,
            context_boost=0.08,
            validator=is_valid_aadhaar,
        )

    def find(self, text: str) -> list[Candidate]:
        return self.find_normalized(normalize(text))


_DEFAULT = AadhaarRecognizer()


def find(text: str) -> list[Candidate]:
    """Find Aadhaar candidates in raw text."""
    return _DEFAULT.find(text)
