"""
Accounting correctness tests — duplicate import prevention.
Same file imported twice must produce zero duplicates.
"""
import pytest
from app.modules.transaction_engine.normaliser import TransactionNormaliser


def _make_row(date="15/12/2026", narration="UPI/TEST/123", debit="1000", credit="0"):
    return {
        "transaction_date": date,
        "narration":        narration,
        "debit_amount":     debit,
        "credit_amount":    credit,
        "balance":          "50000",
    }


def test_same_row_produces_same_key():
    n  = TransactionNormaliser()
    r1 = n.normalise(_make_row(), "file_001", "BANK_STATEMENT")
    r2 = n.normalise(_make_row(), "file_001", "BANK_STATEMENT")
    assert r1 is not None
    assert r2 is not None
    assert r1["idempotency_key"] == r2["idempotency_key"]


def test_different_amounts_produce_different_keys():
    n  = TransactionNormaliser()
    r1 = n.normalise(_make_row(debit="1000"), "file_001", "BANK_STATEMENT")
    r2 = n.normalise(_make_row(debit="2000"), "file_001", "BANK_STATEMENT")
    assert r1["idempotency_key"] != r2["idempotency_key"]


def test_different_dates_produce_different_keys():
    n  = TransactionNormaliser()
    r1 = n.normalise(_make_row(date="15/12/2026"), "file_001", "BANK_STATEMENT")
    r2 = n.normalise(_make_row(date="16/12/2026"), "file_001", "BANK_STATEMENT")
    assert r1["idempotency_key"] != r2["idempotency_key"]


def test_different_files_produce_different_keys():
    n  = TransactionNormaliser()
    r1 = n.normalise(_make_row(), "file_001", "BANK_STATEMENT")
    r2 = n.normalise(_make_row(), "file_002", "BANK_STATEMENT")
    assert r1["idempotency_key"] != r2["idempotency_key"]
