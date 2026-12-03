from __future__ import annotations

import re

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates
from app.detection.validators import is_valid_ifsc

_PATTERN = re.compile(r"(?<![0-9A-Za-z])[A-Za-z]{4}0[A-Za-z0-9]{6}(?![0-9A-Za-z])")


class IfscRecognizer:
    """Detect 11-character RBI IFSC bank branch codes."""

    entity_type = "IFSC"

    def __init__(self, config: DetectionConfig = DEFAULT_DETECTION_CONFIG) -> None:
        self._config = config

    def find_normalized(self, norm: NormalizedText) -> list[Candidate]:
        return find_regex_candidates(
            norm,
            entity_type=self.entity_type,
            pattern=_PATTERN,
            rule=self._config.rule_for(self.entity_type),
            window=self._config.context_window_chars,
            max_confidence=self._config.max_confidence,
            validator=is_valid_ifsc,
        )

    def find(self, text: str) -> list[Candidate]:
        return self.find_normalized(normalize(text))


_DEFAULT = IfscRecognizer()


def find(text: str) -> list[Candidate]:
    """Find IFSC candidates in raw text."""
    return _DEFAULT.find(text)
