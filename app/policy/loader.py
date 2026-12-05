from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from app.policy.models import PolicyConfig, PolicyLoadError

DEFAULT_POLICY_PATH = Path(__file__).resolve().parent / "default_policy.yaml"


def load_policy(path: Path) -> PolicyConfig:
    """Load and strictly validate a YAML policy file."""
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PolicyLoadError(f"Unable to read policy file: {path.name}") from exc

    try:
        data = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise PolicyLoadError(f"Invalid YAML syntax in policy file: {path.name}") from exc

    if not isinstance(data, dict):
        raise PolicyLoadError(f"Policy file must contain a YAML mapping: {path.name}")

    try:
        return PolicyConfig.model_validate(data)
    except ValidationError as exc:
        raise PolicyLoadError(
            f"Policy validation failed for {path.name}: {exc.error_count()} errors"
        ) from exc


def load_default_policy() -> PolicyConfig:
    """Load the bundled default Indian PII policy."""
    return load_policy(DEFAULT_POLICY_PATH)
