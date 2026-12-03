from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

SourceType = Literal["regex", "checksum", "context", "ner"]


@dataclass(frozen=True)
class Candidate:
    """Detected PII candidate span in original-text coordinates."""

    entity_type: str
    start: int
    end: int
    confidence: float
    source: SourceType


class Recognizer(Protocol):
    """Common interface exposed by every entity recognizer module."""

    entity_type: str

    def find(self, text: str) -> list[Candidate]:
        """Return candidate spans found in raw input text."""
        ...
