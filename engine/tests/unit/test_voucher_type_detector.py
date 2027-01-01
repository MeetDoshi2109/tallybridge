"""Unit tests — voucher type detector"""
import pytest
from unittest.mock import MagicMock
from app.modules.voucher_engine.type_detector import detect_voucher_type


def _tx(narration="", debit=0, credit=0):
    tx = MagicMock()
    tx.narration         = narration
    tx.narration_cleaned = narration
    tx.debit_paise       = debit
    tx.credit_paise      = credit
    return tx


@pytest.mark.parametrize("narration,debit,credit,expected", [
    ("UPI payment amazon",        120000, 0,       "Payment"),
    ("NEFT salary credit",        0,      5000000, "Receipt"),
    ("ATM cash withdrawal",       500000, 0,       "Contra"),
    ("cash deposit self",         0,      100000,  "Contra"),
    ("purchase vendor invoice",   250000, 0,       "Payment"),
    ("sales receipt customer",    0,      300000,  "Receipt"),
    ("journal entry adjustment",  100000, 0,       "Payment"),
])
def test_voucher_types(narration, debit, credit, expected):
    tx = _tx(narration, debit, credit)
    assert detect_voucher_type(tx) == expected


def test_debit_without_match_gives_payment():
    # No contra keyword here, so a plain outgoing debit falls through to Payment.
    tx = _tx("HDFC card payment xyz", 50000, 0)
    assert detect_voucher_type(tx) == "Payment"


def test_credit_without_match_gives_receipt():
    tx = _tx("dividend received", 0, 10000)
    # dividend does not match contra/purchase/sales patterns
    assert detect_voucher_type(tx) == "Receipt"
