from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PolicyAction = Literal["mask", "redact", "tokenize", "allow", "block"]


class PolicyLoadError(Exception):
    """Raised when a policy YAML file is missing, malformed, or fails validation."""


class PolicyBlockedError(Exception):
    """Raised when an entity triggers a 'block' action (contains counts only, never PII)."""

    def __init__(self, entity_counts: dict[str, int]) -> None:
        self.entity_counts = dict(entity_counts)
        summary = ", ".join(f"{k}={v}" for k, v in sorted(self.entity_counts.items()))
        super().__init__(f"Request blocked by PII policy ({summary})")


class EntityPolicy(BaseModel):
    """Per-entity policy rule."""

    model_config = ConfigDict(extra="forbid")

    action: PolicyAction
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    mask_char: str = Field(default="*", min_length=1, max_length=1)
    keep_last: int = Field(default=4, ge=0, le=16)


class PolicyConfig(BaseModel):
    """Top-level tenant/application PII policy configuration."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=1, ge=1)
    default_action: PolicyAction = "redact"
    fail_closed: bool = True
    entities: dict[str, EntityPolicy] = Field(default_factory=dict)


@dataclass(frozen=True)
class PolicyResult:
    """Sanitized output metadata (never stores original PII values)."""

    text: str
    entity_counts: dict[str, int]
    action_counts: dict[str, int]
    tokens_created: int
