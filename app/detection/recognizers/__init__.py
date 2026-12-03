from __future__ import annotations

from app.detection.recognizers.aadhaar import AadhaarRecognizer
from app.detection.recognizers.email import EmailRecognizer
from app.detection.recognizers.gstin import GstinRecognizer
from app.detection.recognizers.ifsc import IfscRecognizer
from app.detection.recognizers.pan import PanRecognizer
from app.detection.recognizers.phone import PhoneRecognizer
from app.detection.recognizers.upi import UpiRecognizer

__all__ = [
    "AadhaarRecognizer",
    "EmailRecognizer",
    "GstinRecognizer",
    "IfscRecognizer",
    "PanRecognizer",
    "PhoneRecognizer",
    "UpiRecognizer",
]
