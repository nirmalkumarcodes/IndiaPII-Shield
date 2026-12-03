from __future__ import annotations

import re

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates

_MONTHS = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_PATTERN = re.compile(
    rf"(?<![0-9A-Za-z])(?:"
    rf"(?:0?[1-9]|[12][0-9]|3[01])[/-](?:0?[1-9]|1[0-2])[/-](?:19|20)[0-9]{{2}}"
    rf"|(?:19|20)[0-9]{{2}}[/-](?:0?[1-9]|1[0-2])[/-](?:0?[1-9]|[12][0-9]|3[01])"
    rf"|(?:0?[1-9]|[12][0-9]|3[01])[ -]{_MONTHS}[ -](?:19|20)[0-9]{{2}}"
    rf")(?![0-9A-Za-z])",
    re.IGNORECASE,
)


class DobRecognizer:
    """Detect dates of birth when birth-date context is present."""

    entity_type = "DOB"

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


_DEFAULT = DobRecognizer()


def find(text: str) -> list[Candidate]:
    """Find DOB candidates in raw text."""
    return _DEFAULT.find(text)
