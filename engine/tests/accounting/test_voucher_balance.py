"""
Accounting correctness tests — voucher balance validation.
A voucher is only valid if total debit == total credit.
These tests must pass before any Tally import is attempted.
"""
import pytest


def _total_debit(entries):
    return sum(e["debit_paise"] for e in entries)


def _total_credit(entries):
    return sum(e["credit_paise"] for e in entries)


def _is_balanced(entries):
    return _total_debit(entries) == _total_credit(entries)


# --- Test cases ---

def test_simple_payment_voucher_balances():
    """₹1200 payment: debit Expense, credit Bank"""
    entries = [
        {"ledger": "Amazon Expenses", "debit_paise": 120000, "credit_paise": 0},
        {"ledger": "HDFC Bank",       "debit_paise": 0,      "credit_paise": 120000},
    ]
    assert _is_balanced(entries)


def test_simple_receipt_voucher_balances():
    """₹50000 receipt: debit Bank, credit Income"""
    entries = [
        {"ledger": "HDFC Bank",    "debit_paise": 5000000, "credit_paise": 0},
        {"ledger": "Sales Income", "debit_paise": 0,       "credit_paise": 5000000},
    ]
    assert _is_balanced(entries)


def test_multi_ledger_voucher_balances():
    """₹10000 payment split across two expense ledgers"""
    entries = [
        {"ledger": "Office Supplies", "debit_paise": 600000,  "credit_paise": 0},
        {"ledger": "Stationery",      "debit_paise": 400000,  "credit_paise": 0},
        {"ledger": "HDFC Bank",       "debit_paise": 0,       "credit_paise": 1000000},
    ]
    assert _is_balanced(entries)


def test_unbalanced_voucher_fails():
    """Deliberately unbalanced — debit != credit"""
    entries = [
        {"ledger": "Amazon Expenses", "debit_paise": 120000, "credit_paise": 0},
        {"ledger": "HDFC Bank",       "debit_paise": 0,      "credit_paise": 100000},  # wrong
    ]
    assert not _is_balanced(entries)


def test_zero_amount_entries_still_balance():
    entries = [
        {"ledger": "Ledger A", "debit_paise": 0, "credit_paise": 0},
        {"ledger": "Ledger B", "debit_paise": 0, "credit_paise": 0},
    ]
    assert _is_balanced(entries)


def test_paise_arithmetic_precision():
    """Ensure paise arithmetic avoids floating-point drift"""
    # ₹1,00,000.01 split three ways
    entries = [
        {"ledger": "Expense A", "debit_paise": 3333334, "credit_paise": 0},
        {"ledger": "Expense B", "debit_paise": 3333334, "credit_paise": 0},
        {"ledger": "Expense C", "debit_paise": 3333333, "credit_paise": 0},
        {"ledger": "Bank",      "debit_paise": 0,       "credit_paise": 10000001},
    ]
    assert _is_balanced(entries)
