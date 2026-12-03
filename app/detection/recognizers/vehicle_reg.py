from __future__ import annotations

import re

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates

_PATTERN = re.compile(
    r"(?<![0-9A-Za-z])[A-Za-z]{2}[ -]?[0-9]{1,2}[ -]?[A-Za-z]{1,3}[ -]?[0-9]{4}(?![0-9A-Za-z])"
)


class VehicleRegRecognizer:
    """Detect Indian RTO vehicle registration numbers (e.g., MH12AB1234)."""

    entity_type = "VEHICLE_REG"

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


_DEFAULT = VehicleRegRecognizer()


def find(text: str) -> list[Candidate]:
    """Find vehicle registration candidates in raw text."""
    return _DEFAULT.find(text)
