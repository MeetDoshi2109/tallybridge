"""Unit tests — NarrationClassifier"""
import pytest
from app.ai.classifier import NarrationClassifier


@pytest.fixture
def clf():
    return NarrationClassifier()


@pytest.mark.parametrize("narration,expected_ledger", [
    ("UPI/AMAZON/123456",                   "Online Shopping Expenses"),
    ("SWIGGY ORDER 9876543",                "Food & Dining Expenses"),
    ("SALARY CREDIT DEC 2026",              "Salary Expenses"),
    ("RENT PAYMENT DEC",                    "Rent Expenses"),
    ("BESCOM ELECTRICITY BILL",             "Electricity Expenses"),
    ("AIRTEL MOBILE RECHARGE",              "Telephone Expenses"),
    ("HDFC BANK CHARGES SMS",               "Bank Charges"),
    ("LIC PREMIUM PAYMENT",                 "Insurance Expenses"),
    ("UBER RIDE DEC 15",                    "Travel Expenses"),
    ("PETROL PUMP HP BPCL",                 "Fuel Expenses"),
    ("IRCTC TRAIN BOOKING",                 "Travel Expenses"),
    ("FD INTEREST CREDIT",                  "Interest Income"),
    ("TDS DEDUCTED Q3",                     "TDS Payable"),
])
def test_known_narrations(clf, narration, expected_ledger):
    ledger, confidence = clf.classify(narration)
    assert ledger == expected_ledger, f"Expected {expected_ledger}, got {ledger} for '{narration}'"
    assert confidence > 0


def test_unknown_narration_returns_none(clf):
    ledger, confidence = clf.classify("XYZUNKNOWN12345")
    assert ledger is None
    assert confidence == 0


def test_confidence_range(clf):
    for _, _, conf in [("salary", "Salary Expenses", 0)]:
        pass
    ledger, confidence = clf.classify("salary payment")
    assert 0 <= confidence <= 100
