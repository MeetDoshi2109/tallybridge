"""Unit tests — CSV parser robustness across different bank statement layouts."""
import pandas as pd  # noqa: F401  (ensures the parser package imports cleanly)

from app.modules.document_parser.csv_parser import CSVParser
from app.modules.bank_detection.detector import BankDetector
from app.modules.bank_detection.parsers import normalise_row
from app.modules.transaction_engine.normaliser import TransactionNormaliser


def _scan(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    parser = CSVParser()
    rows = parser.parse(path)
    bank = BankDetector().detect(content)
    rows = [normalise_row(r, bank) for r in rows]
    normaliser = TransactionNormaliser()
    return bank, [t for t in (normaliser.normalise(r, "f1", "BANK_STATEMENT") for r in rows) if t]


def test_comma_statement_with_preamble_is_scanned(tmp_path):
    content = (
        "ICICI Bank - Statement of Account\n"
        "Account Number: 001234567890\n"
        "Statement Period: 01/12/2026 to 31/12/2026\n"
        "Transaction Date,Transaction Remarks,Ref No./Cheque No.,"
        "Withdrawal Amount (INR ),Deposit Amount (INR ),Balance (INR )\n"
        "15/12/2026,UPI/PHONEPE/MERCHANT,UTR123,1500.00,,43500.00\n"
        "16/12/2026,SALARY CREDIT,,,50000.00,93500.00\n"
    )
    bank, txs = _scan(tmp_path, "icici.csv", content)
    assert bank == "ICICI"
    assert len(txs) == 2
    assert txs[0]["debit_paise"] == 150000
    assert txs[1]["credit_paise"] == 5000000


def test_semicolon_statement_with_thousands_separators(tmp_path):
    content = (
        "Axis Bank Statement\n"
        "Account No: 918020056789\n"
        "Tran. Date;Particulars;Chq No.;Debit;Credit;Balance\n"
        '15/12/2026;POS PURCHASE BIGBAZAAR;;"1,299.00";;43,701.00\n'
        "16/12/2026;SALARY INB CREDIT;;;60,000.00;1,03,701.00\n"
    )
    bank, txs = _scan(tmp_path, "axis.csv", content)
    assert bank == "AXIS"
    assert len(txs) == 2
    assert txs[0]["debit_paise"] == 129900


def test_unknown_bank_falls_back_to_generic_map(tmp_path):
    content = (
        "Northwind Cooperative Bank - Account Statement\n"
        "Customer: John Doe\n"
        "Date of Transaction,Particulars,Instrument No,Debit Amount,Credit Amount,Available Balance\n"
        "15/12/2026,UPI-AMAZON,UTR555,1200.00,,45000.00\n"
    )
    bank, txs = _scan(tmp_path, "unknown.csv", content)
    assert bank == "GENERIC"
    assert len(txs) == 1
    assert txs[0]["debit_paise"] == 120000


def test_additional_bank_is_detected(tmp_path):
    """A bank that the old first-match detector missed is now recognised, and
    the universal column map still extracts every row."""
    content = (
        "Yes Bank Ltd - Account Statement\n"
        "Customer: John Doe\n"
        "Date of Transaction,Particulars,Instrument No,Debit Amount,Credit Amount,Available Balance\n"
        "15/12/2026,UPI-AMAZON,UTR555,1200.00,,45000.00\n"
    )
    bank, txs = _scan(tmp_path, "yes.csv", content)
    assert bank == "YES"
    assert len(txs) == 1
    assert txs[0]["debit_paise"] == 120000


def test_bom_prefixed_statement_is_scanned(tmp_path):
    content = (
        "\ufeffTxn Date,Description,Ref No,Debit,Credit,Balance\n"
        "15/12/2026,CHARGE SMS,,25.00,,89975.00\n"
    )
    _, txs = _scan(tmp_path, "bom.csv", content)
    assert len(txs) == 1
    assert txs[0]["debit_paise"] == 2500
