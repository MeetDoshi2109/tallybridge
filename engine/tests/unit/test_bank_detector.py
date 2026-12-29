"""Unit tests — BankDetector"""
import pytest
from app.modules.bank_detection.detector import BankDetector


@pytest.fixture
def detector():
    return BankDetector()


@pytest.mark.parametrize("text,expected", [
    ("HDFC Bank Statement December 2026",     "HDFC"),
    ("ICICI Bank Account Summary",            "ICICI"),
    ("State Bank of India Passbook",          "SBI"),
    ("Axis Bank Statement",                   "AXIS"),
    ("Kotak Mahindra Bank",                   "KOTAK"),
    ("Bank of Baroda Savings Account",        "BOB"),
    ("Punjab National Bank Statement",        "PNB"),
    ("IDFC FIRST Bank Account",               "IDFC"),
    ("Some Unknown Financial Institution",    "GENERIC"),
])
def test_bank_detection(detector, text, expected):
    assert detector.detect(text) == expected


def test_case_insensitive(detector):
    assert detector.detect("hdfc bank") == "HDFC"
    assert detector.detect("ICICI BANK") == "ICICI"
