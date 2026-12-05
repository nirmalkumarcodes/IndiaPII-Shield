from __future__ import annotations

import re

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates

_PATTERN = re.compile(r"(?<![0-9A-Za-z])[1-9][0-9]{2}[ ]?[0-9]{3}(?![0-9A-Za-z])")


class PinCodeRecognizer:
    """Detect 6-digit Indian postal PIN codes when postal context is present."""

    entity_type = "PIN_CODE"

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
        )

    def find(self, text: str) -> list[Candidate]:
        return self.find_normalized(normalize(text))


_DEFAULT = PinCodeRecognizer()


def find(text: str) -> list[Candidate]:
    """Find PIN code candidates in raw text."""
    return _DEFAULT.find(text)
