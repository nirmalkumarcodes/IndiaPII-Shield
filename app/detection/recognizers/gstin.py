from __future__ import annotations

import re

from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates
from app.detection.validators import is_valid_gstin

_PATTERN = re.compile(
    r"(?<![0-9A-Za-z])[0-9]{2}[A-Za-z]{5}[0-9]{4}[A-Za-z][1-9A-Za-z][Zz][0-9A-Za-z](?![0-9A-Za-z])"
)
_CONTEXT_KEYWORDS = ("gstin", "gst", "tax", "जीएसटी")


class GstinRecognizer:
    """Detect mod-36 checksum-validated 15-character Indian GSTIN numbers."""

    entity_type = "GSTIN"

    def find_normalized(self, norm: NormalizedText) -> list[Candidate]:
        return find_regex_candidates(
            norm,
            entity_type=self.entity_type,
            pattern=_PATTERN,
            base_confidence=0.92,
            base_source="checksum",
            context_keywords=_CONTEXT_KEYWORDS,
            context_boost=0.07,
            validator=is_valid_gstin,
        )

    def find(self, text: str) -> list[Candidate]:
        return self.find_normalized(normalize(text))


_DEFAULT = GstinRecognizer()


def find(text: str) -> list[Candidate]:
    """Find GSTIN candidates in raw text."""
    return _DEFAULT.find(text)
