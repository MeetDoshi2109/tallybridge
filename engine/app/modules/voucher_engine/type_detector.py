"""
Determines the Tally voucher type from a bank statement transaction.

Matches FastInflow & Indian CA accounting conventions:
  Contra   — cash deposit/withdrawal, ATM, self, or bank-to-bank transfer
  Payment  — outgoing debit from bank
  Receipt  — incoming credit to bank
  Journal  — zero/adjustment entries
"""
import re
from app.database.models import Transaction

CONTRA_PATTERNS = re.compile(
    r"\b(cash\s*deposit|cash\s*dep|cash\s*withdrawal|atm|self\s*deposit|deposit\s*self|"
    r"self|transfer\s*to|transfer\s*from|bank\s*transfer)\b|"
    r"bank\s*account\s*[x\d]+|bank\s*a/c\s*[x\d]+",
    re.I,
)
CONTRA_LEDGERS = {"cash", "bank transfer", "petty cash"}


def detect_voucher_type(tx: Transaction) -> str:
    raw = (tx.narration or "").lower()
    cleaned = (tx.narration_cleaned or "").lower()
    ledger = (tx.approved_ledger or tx.suggested_ledger or "").strip().lower()

    if ledger in CONTRA_LEDGERS:
        return "Contra"
    if CONTRA_PATTERNS.search(raw) or CONTRA_PATTERNS.search(cleaned):
        return "Contra"

    if tx.debit_paise and tx.debit_paise > 0:
        return "Payment"
    if tx.credit_paise and tx.credit_paise > 0:
        return "Receipt"

    return "Journal"
