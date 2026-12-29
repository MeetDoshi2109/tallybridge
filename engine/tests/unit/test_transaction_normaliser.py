"""Unit tests — TransactionNormaliser"""
import pytest
from app.modules.transaction_engine.normaliser import TransactionNormaliser


@pytest.fixture
def normaliser():
    return TransactionNormaliser()


def test_basic_debit_row(normaliser):
    row = {
        "transaction_date": "15/12/2026",
        "narration":        "UPI/AMAZON/987654",
        "debit_amount":     "1200.00",
        "credit_amount":    "0.00",
        "balance":          "45000.00",
    }
    result = normaliser.normalise(row, file_id="file_001", source_type="BANK_STATEMENT")
    assert result is not None
    assert result["transaction_date"] == "2026-12-15"
    assert result["debit_paise"]  == 120000
    assert result["credit_paise"] == 0
    assert result["balance_paise"] == 4500000
    assert result["approval_status"] == "PENDING"
    assert result["idempotency_key"] is not None


def test_basic_credit_row(normaliser):
    row = {
        "transaction_date": "2026-12-16",
        "narration":        "NEFT/SALARY/DEC2026",
        "debit_amount":     "0",
        "credit_amount":    "50000.00",
        "balance":          "95000.00",
    }
    result = normaliser.normalise(row, file_id="file_001", source_type="BANK_STATEMENT")
    assert result is not None
    assert result["credit_paise"] == 5000000
    assert result["debit_paise"]  == 0


def test_zero_amounts_returns_none(normaliser):
    row = {
        "transaction_date": "15/12/2026",
        "narration":        "Some narration",
        "debit_amount":     "0",
        "credit_amount":    "0",
        "balance":          "45000",
    }
    result = normaliser.normalise(row, file_id="file_001", source_type="BANK_STATEMENT")
    assert result is None


def test_invalid_date_returns_none(normaliser):
    row = {
        "transaction_date": "not-a-date",
        "narration":        "Test",
        "debit_amount":     "500",
        "credit_amount":    "0",
    }
    result = normaliser.normalise(row, file_id="file_001", source_type="BANK_STATEMENT")
    assert result is None


def test_idempotency_key_is_deterministic(normaliser):
    row = {
        "transaction_date": "01/01/2026",
        "narration":        "Test narration",
        "debit_amount":     "1000.00",
        "credit_amount":    "0",
        "balance":          "5000",
    }
    r1 = normaliser.normalise(row, "file_001", "BANK_STATEMENT")
    r2 = normaliser.normalise(row, "file_001", "BANK_STATEMENT")
    assert r1["idempotency_key"] == r2["idempotency_key"]


def test_amount_with_commas(normaliser):
    row = {
        "transaction_date": "01/06/2026",
        "narration":        "Salary",
        "debit_amount":     "0",
        "credit_amount":    "1,00,000.00",
        "balance":          "2,00,000.00",
    }
    result = normaliser.normalise(row, "file_001", "BANK_STATEMENT")
    assert result is not None
    assert result["credit_paise"] == 10000000


def test_various_date_formats(normaliser):
    dates = [
        ("15-12-2026", "2026-12-15"),
        ("2026-12-15", "2026-12-15"),
        ("15/12/26",   "2026-12-15"),
        ("15 Dec 2026","2026-12-15"),
    ]
    for raw, expected in dates:
        row = {"transaction_date": raw, "narration": "Test", "debit_amount": "100", "credit_amount": "0"}
        result = normaliser.normalise(row, "f1", "BANK_STATEMENT")
        assert result is not None, f"Failed for date: {raw}"
        assert result["transaction_date"] == expected, f"Wrong date for {raw}"
