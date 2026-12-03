from __future__ import annotations

import re

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.normalize import NormalizedText, normalize
from app.detection.recognizers._base import find_regex_candidates

_PATTERN = re.compile(
    r"(?<![0-9A-Za-z._%+-])[A-Za-z0-9][A-Za-z0-9._%+-]{0,63}"
    r"@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?![0-9A-Za-z_-]|\.[A-Za-z0-9])"
)


def _is_valid_email(value: str) -> bool:
    local, sep, domain = value.partition("@")
    if sep != "@" or not local or ".." in local or local.endswith("."):
        return False
    labels = domain.split(".")
    if len(labels) < 2:
        return False
    if any(not label or label.startswith("-") or label.endswith("-") for label in labels):
        return False
    tld = labels[-1]
    return len(tld) >= 2 and tld.isalpha()


class EmailRecognizer:
    """Detect standard email addresses while keeping dotted domains distinct from UPI IDs."""

    entity_type = "EMAIL"

    def __init__(self, config: DetectionConfig = DEFAULT_DETECTION_CONFIG) -> None:
        self._config = config

    def find_normalized(self, norm: NormalizedText) -> list[Candidate]:
        rule = self._config.rule_for(self.entity_type)
        return find_regex_candidates(
            norm,
            entity_type=self.entity_type,
            pattern=_PATTERN,
            rule=rule,
            window=self._config.context_window_chars,
            max_confidence=self._config.max_confidence,
            validator=_is_valid_email,
        )

    def find(self, text: str) -> list[Candidate]:
        return self.find_normalized(normalize(text))


_DEFAULT = EmailRecognizer()


def find(text: str) -> list[Candidate]:
    """Find email candidates in raw text."""
    return _DEFAULT.find(text)
