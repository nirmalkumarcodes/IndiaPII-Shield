from __future__ import annotations

from app.detection.recognizers.aadhaar import AadhaarRecognizer
from app.detection.recognizers.aadhaar_vid import AadhaarVidRecognizer
from app.detection.recognizers.bank_account import BankAccountRecognizer
from app.detection.recognizers.card import CardRecognizer
from app.detection.recognizers.dob import DobRecognizer
from app.detection.recognizers.email import EmailRecognizer
from app.detection.recognizers.gstin import GstinRecognizer
from app.detection.recognizers.ifsc import IfscRecognizer
from app.detection.recognizers.pan import PanRecognizer
from app.detection.recognizers.passport import PassportRecognizer
from app.detection.recognizers.phone import PhoneRecognizer
from app.detection.recognizers.pin_code import PinCodeRecognizer
from app.detection.recognizers.upi import UpiRecognizer
from app.detection.recognizers.vehicle_reg import VehicleRegRecognizer
from app.detection.recognizers.voter_id import VoterIdRecognizer

__all__ = [
    "AadhaarRecognizer",
    "AadhaarVidRecognizer",
    "BankAccountRecognizer",
    "CardRecognizer",
    "DobRecognizer",
    "EmailRecognizer",
    "GstinRecognizer",
    "IfscRecognizer",
    "PanRecognizer",
    "PassportRecognizer",
    "PhoneRecognizer",
    "PinCodeRecognizer",
    "UpiRecognizer",
    "VehicleRegRecognizer",
    "VoterIdRecognizer",
]
