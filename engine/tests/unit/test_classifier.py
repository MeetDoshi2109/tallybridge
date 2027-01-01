"""Unit tests — NarrationClassifier"""
import pytest
from app.ai.classifier import NarrationClassifier


@pytest.fixture
def clf():
    return NarrationClassifier()


@pytest.mark.parametrize("narration,expected_ledger", [
    ("UPI/AMAZON/123456",                   "Online Purchases"),
    ("SWIGGY ORDER 9876543",                "Food & Refreshments"),
    ("SALARY CREDIT DEC 2026",              "Salary Expense"),
    ("RENT PAYMENT DEC",                    "Rent Expense"),
    ("BESCOM ELECTRICITY BILL",             "Electricity Expense"),
    ("AIRTEL MOBILE RECHARGE",              "Telephone Expenses"),
    ("HDFC BANK CHARGES SMS",               "Bank Charges"),
    ("LIC PREMIUM PAYMENT",                 "Insurance Expenses"),
    ("UBER RIDE DEC 15",                    "Travel & Conveyance"),
    ("PETROL PUMP HP BPCL",                 "Travel & Conveyance"),
    ("IRCTC TRAIN BOOKING",                 "Travel & Conveyance"),
    ("FD INTEREST CREDIT",                  "Interest Received"),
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
