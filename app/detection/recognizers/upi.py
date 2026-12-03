from __future__ import annotations

import re

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates

# Disallow dotted domains (.com, .in) so standard email addresses do not match as UPI IDs.
_PATTERN = re.compile(
    r"(?<![0-9A-Za-z._%+-])[A-Za-z0-9][A-Za-z0-9._-]{1,63}@[A-Za-z0-9]{2,32}(?![0-9A-Za-z]|\.[A-Za-z0-9])"
)


def _is_valid_upi(value: str) -> bool:
    local, sep, handle = value.partition("@")
    if sep != "@" or len(local) < 2 or len(handle) < 2:
        return False
    return ".." not in local and not local.endswith(".")


class UpiRecognizer:
    """Detect Indian UPI Virtual Payment Addresses (user@psp)."""

    entity_type = "UPI_ID"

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
            validator=_is_valid_upi,
        )

    def find(self, text: str) -> list[Candidate]:
        return self.find_normalized(normalize(text))


_DEFAULT = UpiRecognizer()


def find(text: str) -> list[Candidate]:
    """Find UPI ID candidates in raw text."""
    return _DEFAULT.find(text)
