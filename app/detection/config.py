from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from app.detection.models import SourceType


@dataclass(frozen=True)
class RecognizerRuleConfig:
    """Immutable scoring and context configuration for a single recognizer."""

    base_confidence: float
    context_boost: float
    base_source: SourceType
    context_keywords: tuple[str, ...]


@dataclass(frozen=True)
class DetectionConfig:
    """Central configuration for detection context windows and entity thresholds."""

    context_window_chars: int
    max_confidence: float
    rules: Mapping[str, RecognizerRuleConfig]

    def rule_for(self, entity_type: str) -> RecognizerRuleConfig:
        """Return rule config for an entity type, raising KeyError if unconfigured."""
        return self.rules[entity_type]


DEFAULT_DETECTION_CONFIG = DetectionConfig(
    context_window_chars=50,
    max_confidence=0.99,
    rules={
        "AADHAAR": RecognizerRuleConfig(
            base_confidence=0.90,
            context_boost=0.08,
            base_source="checksum",
            context_keywords=("aadhaar", "aadhar", "uid", "uidai", "आधार"),
        ),
        "GSTIN": RecognizerRuleConfig(
            base_confidence=0.92,
            context_boost=0.07,
            base_source="checksum",
            context_keywords=("gstin", "gst", "tax", "जीएसटी"),
        ),
        "PAN": RecognizerRuleConfig(
            base_confidence=0.85,
            context_boost=0.10,
            base_source="regex",
            context_keywords=("pan", "permanent account", "income tax", "पैन"),
        ),
        "IFSC": RecognizerRuleConfig(
            base_confidence=0.80,
            context_boost=0.14,
            base_source="regex",
            context_keywords=("ifsc", "branch", "bank", "rtgs", "neft", "imps", "आईएफएससी", "बैंक"),
        ),
        "UPI_ID": RecognizerRuleConfig(
            base_confidence=0.82,
            context_boost=0.13,
            base_source="regex",
            context_keywords=("upi", "vpa", "pay", "gpay", "phonepe", "paytm", "bhim", "यूपीआई"),
        ),
        "PHONE": RecognizerRuleConfig(
            base_confidence=0.80,
            context_boost=0.14,
            base_source="regex",
            context_keywords=(
                "phone",
                "mobile",
                "mob",
                "call",
                "callback",
                "contact",
                "whatsapp",
                "sms",
                "मोबाइल",
                "फोन",
                "फ़ोन",
                "नंबर",
            ),
        ),
        "EMAIL": RecognizerRuleConfig(
            base_confidence=0.88,
            context_boost=0.09,
            base_source="regex",
            context_keywords=("email", "e-mail", "mail", "ईमेल", "मेल"),
        ),
    },
)
