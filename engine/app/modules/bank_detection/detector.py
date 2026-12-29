"""
Bank detector — identifies which Indian bank a statement belongs to
and routes to the appropriate parser template.
"""
import re
import logging

logger = logging.getLogger(__name__)

BANK_SIGNATURES = {
    "HDFC":   ["hdfc bank", "hdfcbank"],
    "ICICI":  ["icici bank"],
    "SBI":    ["state bank of india", "sbi"],
    "AXIS":   ["axis bank"],
    "KOTAK":  ["kotak mahindra", "kotak bank"],
    "BOB":    ["bank of baroda"],
    "PNB":    ["punjab national bank", "pnb"],
    "IDFC":   ["idfc first bank", "idfc bank"],
}

# Human-friendly names used to label the bank ledger (e.g. "HDFC Bank").
BANK_DISPLAY_NAMES = {
    "HDFC":   "HDFC Bank",
    "ICICI":  "ICICI Bank",
    "SBI":    "State Bank of India",
    "AXIS":   "Axis Bank",
    "KOTAK":  "Kotak Mahindra Bank",
    "BOB":    "Bank of Baroda",
    "PNB":    "Punjab National Bank",
    "IDFC":   "IDFC FIRST Bank",
}

_ACCOUNT_RE = re.compile(
    r"(?:account|a/?c|acct)\s*(?:no\.?|num(?:ber)?|#)?\s*[:\-]?\s*([0-9Xx*]{6,})",
    re.I,
)


def find_account_number(text: str) -> str | None:
    """Best-effort extraction of an account number from statement text.

    Looks for a labelled number such as "Account No: 1234567890" or
    "A/c No. XXXXXXXX4477". Returns None when nothing suitable is found.
    """
    if not text:
        return None
    match = _ACCOUNT_RE.search(text)
    return match.group(1).strip() if match else None


def format_bank_ledger(bank_name: str | None, account_number: str | None) -> str | None:
    """Build a ledger label like "HDFC Bank A/c 1234", falling back gracefully."""
    if bank_name and account_number:
        return f"{bank_name} A/c {account_number}"
    if bank_name:
        return bank_name
    if account_number:
        return f"Bank A/c {account_number}"
    return None


class BankDetector:

    def detect(self, text: str) -> str:
        """Return bank code or 'GENERIC'."""
        lower = text.lower()
        for bank, signatures in BANK_SIGNATURES.items():
            if any(sig in lower for sig in signatures):
                logger.info("Detected bank: %s", bank)
                return bank
        return "GENERIC"

    def display_name(self, bank_code: str) -> str | None:
        """Human-friendly bank name for a detected code (None when generic)."""
        return BANK_DISPLAY_NAMES.get(bank_code)
