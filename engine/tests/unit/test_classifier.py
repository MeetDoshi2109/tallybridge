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


def test_saved_rule_matches_cleaned_narration(clf):
    """A rule saved from the simplified narration must match even when the raw
    bank narration is a machine code that does not contain the rule text.

    HDFC raw narration is "NEFTDR-IDIB000A008-TREASURERANDSECRET …"; the rule
    (and the label shown in the review UI) is "NEFTDR TREASURERANDSECRET".
    Without matching on the cleaned narration every such row fell through to
    the generic "Bank Payments" default, unlike SBI rows (whose raw narration
    already embeds the party name).
    """
    rules = [("NEFTDR TREASURERANDSECRET", "Suspense Account", 100)]
    raw = "NEFTDR-IDIB000A008-TREASURERANDSECRET HDFCH01452733345 14/12/26"
    cleaned = "NEFT Payment to Neftdr Treasurerandsecret"

    ledger, conf = clf.classify(raw, debit_paise=100, custom_rules=rules, cleaned=cleaned)
    assert ledger == "Suspense Account"
    assert conf == 100

    # Same raw narration without the cleaned label must not match the rule.
    ledger, _ = clf.classify(raw, debit_paise=100, custom_rules=rules)
    assert ledger == "Bank Payments"


def test_raw_narration_still_matches_rule(clf):
    """Rules saved from a raw narration (SBI style) keep matching."""
    rules = [("NAIM CHOUDHARY", "NAIM CHAUDHARI", 100)]
    raw = "TO TRANSFER-INB NEFT UTR NO: SBIN526274324172- Naim Choudhary"
    ledger, conf = clf.classify(raw, debit_paise=100, custom_rules=rules)
    assert ledger == "NAIM CHAUDHARI"
    assert conf == 100

