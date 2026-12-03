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
    require_context: bool = False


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
        "AADHAAR_VID": RecognizerRuleConfig(
            base_confidence=0.91,
            context_boost=0.08,
            base_source="checksum",
            context_keywords=("vid", "virtual id", "aadhaar vid", "वर्चुअल आईडी", "वीआईडी"),
        ),
        "GSTIN": RecognizerRuleConfig(
            base_confidence=0.92,
            context_boost=0.07,
            base_source="checksum",
            context_keywords=("gstin", "gst", "tax", "जीएसटी"),
        ),
        "CARD_NUMBER": RecognizerRuleConfig(
            base_confidence=0.88,
            context_boost=0.09,
            base_source="checksum",
            context_keywords=(
                "card",
                "visa",
                "mastercard",
                "rupay",
                "debit",
                "credit",
                "cvv",
                "कार्ड",
            ),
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
        "BANK_ACCOUNT": RecognizerRuleConfig(
            base_confidence=0.65,
            context_boost=0.25,
            base_source="regex",
            context_keywords=(
                "account",
                "acct",
                "a/c",
                "acc no",
                "bank account",
                "खाता",
                "अकाउंट",
            ),
            require_context=True,
        ),
        "PIN_CODE": RecognizerRuleConfig(
            base_confidence=0.60,
            context_boost=0.25,
            base_source="regex",
            context_keywords=("pin", "pincode", "pin code", "postal", "zip", "पिन", "पिन कोड"),
            require_context=True,
        ),
        "DOB": RecognizerRuleConfig(
            base_confidence=0.65,
            context_boost=0.25,
            base_source="regex",
            context_keywords=(
                "dob",
                "d.o.b",
                "date of birth",
                "birth date",
                "born",
                "जन्म तिथि",
                "जन्मदिन",
            ),
            require_context=True,
        ),
        "VOTER_ID": RecognizerRuleConfig(
            base_confidence=0.82,
            context_boost=0.13,
            base_source="regex",
            context_keywords=("voter", "epic", "election", "मतदाता", "वोटर"),
        ),
        "PASSPORT": RecognizerRuleConfig(
            base_confidence=0.70,
            context_boost=0.22,
            base_source="regex",
            context_keywords=("passport", "पासपोर्ट"),
            require_context=True,
        ),
        "VEHICLE_REG": RecognizerRuleConfig(
            base_confidence=0.82,
            context_boost=0.13,
            base_source="regex",
            context_keywords=("vehicle", "rc", "car", "bike", "registration", "वाहन", "गाड़ी"),
        ),
        "PERSON": RecognizerRuleConfig(
            base_confidence=0.78,
            context_boost=0.12,
            base_source="ner",
            context_keywords=(
                "name:",
                "mr.",
                "mrs.",
                "ms.",
                "smt.",
                "shri",
                "s/o",
                "d/o",
                "w/o",
                "नाम:",
            ),
        ),
    },
)
