from __future__ import annotations

import re

from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates
from app.detection.validators import is_valid_pan

_PATTERN = re.compile(
    r"(?<![0-9A-Za-z])[A-Za-z]{3}[ABCFGHLJPTabcfghljpt][A-Za-z][0-9]{4}[A-Za-z](?![0-9A-Za-z])"
)
_CONTEXT_KEYWORDS = ("pan", "permanent account", "income tax", "पैन")


class PanRecognizer:
    """Detect Indian Income Tax PAN identifiers."""

    entity_type = "PAN"

    def find_normalized(self, norm: NormalizedText) -> list[Candidate]:
        return find_regex_candidates(
            norm,
            entity_type=self.entity_type,
            pattern=_PATTERN,
            base_confidence=0.85,
            base_source="regex",
            context_keywords=_CONTEXT_KEYWORDS,
            context_boost=0.10,
            validator=is_valid_pan,
        )

    def find(self, text: str) -> list[Candidate]:
        return self.find_normalized(normalize(text))


_DEFAULT = PanRecognizer()


def find(text: str) -> list[Candidate]:
    """Find PAN candidates in raw text."""
    return _DEFAULT.find(text)
