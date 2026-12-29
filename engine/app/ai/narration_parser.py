"""
Narration parser — extracts structured fields and generates a simple,
human-readable narration (e.g. "UPI Payment to Gayatri Medisurge",
"NEFT Receipt from Paytm Payments", "Bank Charges", "ATM Cash Withdrawal")
for every bank transaction.
"""
import re
from dataclasses import dataclass


@dataclass
class ParsedNarration:
    payment_mode: str         # UPI | NEFT | IMPS | RTGS | CHQ | ATM | CASH | CHARGES | TAX | INTEREST | OTHER
    reference:    str | None
    counterparty: str | None
    cleaned:      str         # Simple automated narration for display & Tally


_UPIR  = re.compile(r"\b(UPIR|UPIDEBITREV|UPIREV|REVERSAL)\b", re.I)
_UPI   = re.compile(r"\bUPI\b|/\w{4}/", re.I)
_NEFT  = re.compile(r"\bNEFT\b|\bYESBN\d+|\bHDFCN\d+|\bSBIN\d{10,}", re.I)
_IMPS  = re.compile(r"\bIMPS\b", re.I)
_RTGS  = re.compile(r"\bRTGS\b", re.I)
_CHQ   = re.compile(r"\b(CHQ|CHEQUE)\b[\s/\-NO]*(\d+)?", re.I)
_ATM   = re.compile(r"\bATM\b", re.I)
_SELF_DEP = re.compile(r"\b(DEPOSIT\s+SELF|SELF\s+DEPOSIT|CASH\s+DEP)\b", re.I)
_GST   = re.compile(r"\b(GST|IGST|CGST|SGST)\b", re.I)
_CHG   = re.compile(r"\b(LF\s*CHG|CHG|CHARGE|CHARGES|SMS\s*ALERT|FEE|PENALTY|AMC|MIN\s*BAL)\b", re.I)
_INT   = re.compile(r"\b(INTEREST|INT\.)\b", re.I)
_SAL   = re.compile(r"\b(SALARY|SALARIES|PAYROLL)\b", re.I)
_RENT  = re.compile(r"\b(RENT|RENTAL)\b", re.I)
_BANK_ACCT = re.compile(r"bank\s*account\s*[x\d]+", re.I)
_LONG_CODE = re.compile(r"\b[A-Z]{2,6}\d{6,}\b|\b\d{6,}\b")


def _extract_party(text: str) -> str | None:
    """Pull a readable counterparty name from UPI/NEFT/IMPS narrations."""
    # Check slash-delimited UPI format: e.g. 986461377379/SBIN/GAYATRI MEDISURGE
    parts = [p.strip() for p in text.split("/") if p.strip()]
    if len(parts) >= 3:
        candidate = parts[2]
        if _BANK_ACCT.search(candidate):
            acct_match = re.search(r"(x+\d+|\d{4,})", candidate, re.I)
            return f"Bank A/c {acct_match.group(1).upper()}" if acct_match else "Bank Account"
        cleaned = _prettify_name(candidate)
        if cleaned:
            return cleaned

    # Strip known bank noise prefixes & long alphanumeric reference codes
    stripped = re.sub(r"\b(UPI|UPIR|NEFT|IMPS|RTGS|CHQ|CHEQUE|BY|TO|FROM|TRANSFER|PAYMENT|CREDIT|DEBIT)\b", " ", text, flags=re.I)
    stripped = _LONG_CODE.sub(" ", stripped)
    stripped = re.sub(r"\b(SBIN|UTIB|UBIN|BKID|YESB|HDFC|ICIC|MAHB|TAUB|BARB|PUNB|KKBK|INDB|CNRB)\b", " ", stripped, flags=re.I)
    stripped = re.sub(r"[/\-_]+", " ", stripped)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    if stripped and len(stripped) >= 3:
        return _prettify_name(stripped[:42])
    return None


def _prettify_name(raw: str) -> str:
    raw = re.sub(r"\s+", " ", raw).strip(" -/.,")
    if not raw:
        return ""
    if raw.upper().startswith("PAYTM PAYMENTS"):
        return "Paytm Payments"
    if raw.upper().startswith("PHONEPE"):
        return "PhonePe"
    if raw.upper().startswith("GOOGLE PAY") or raw.upper() == "GPAY":
        return "Google Pay"
    if raw.upper().startswith("AMAZON"):
        return "Amazon"
    if raw.upper().startswith("SWIGGY"):
        return "Swiggy"
    if raw.upper().startswith("ZOMATO"):
        return "Zomato"
    return raw.title()


def parse_narration(
    narration: str,
    debit_paise: int = 0,
    credit_paise: int = 0,
) -> ParsedNarration:
    text = re.sub(r"\s+", " ", (narration or "")).strip()
    is_credit = credit_paise > 0 and debit_paise == 0
    action = "Receipt" if is_credit else "Payment"
    prep = "from" if is_credit else "to"

    if not text:
        return ParsedNarration("OTHER", None, None, f"Bank {action}")

    # 1. Special accounting/bank narrations first
    if _UPIR.search(text):
        return ParsedNarration("UPI", None, None, "UPI Refund / Reversal")

    if _SELF_DEP.search(text):
        return ParsedNarration("CASH", None, None, "Self Cash Deposit")

    if _ATM.search(text):
        return ParsedNarration("ATM", None, None, "ATM Cash Withdrawal")

    if _GST.search(text):
        return ParsedNarration("TAX", None, None, "GST / Bank Tax Charges")

    if _CHG.search(text):
        if re.search(r"LF\s*CHG", text, re.I):
            return ParsedNarration("CHARGES", None, None, "Bank Ledger Folio Charges")
        if re.search(r"SMS", text, re.I):
            return ParsedNarration("CHARGES", None, None, "Bank SMS Alert Charges")
        return ParsedNarration("CHARGES", None, None, "Bank Charges")

    if _INT.search(text):
        return ParsedNarration("INTEREST", None, None, "Bank Interest Received" if is_credit else "Bank Interest Charged")

    if _SAL.search(text):
        return ParsedNarration("OTHER", None, None, "Salary Received" if is_credit else "Salary Payment")

    if _RENT.search(text):
        return ParsedNarration("OTHER", None, None, "Rent Received" if is_credit else "Rent Payment")

    # 2. Payment modes with counterparty extraction
    party = _extract_party(text)

    if _UPI.search(text):
        if party and "paytm" in party.lower():
            return ParsedNarration("UPI", None, party, f"UPI {action} — {party}")
        label = f"UPI {action} {prep} {party}" if party else f"UPI {action}"
        return ParsedNarration("UPI", None, party, label)

    if _NEFT.search(text):
        if "paytm" in text.lower():
            return ParsedNarration("NEFT", None, "Paytm Payments", f"NEFT {action} {prep} Paytm Payments")
        label = f"NEFT {action} {prep} {party}" if party else f"NEFT {action}"
        return ParsedNarration("NEFT", None, party, label)

    if _IMPS.search(text):
        label = f"IMPS {action} {prep} {party}" if party else f"IMPS {action}"
        return ParsedNarration("IMPS", None, party, label)

    if _RTGS.search(text):
        label = f"RTGS {action} {prep} {party}" if party else f"RTGS {action}"
        return ParsedNarration("RTGS", None, party, label)

    if m := _CHQ.search(text):
        ref = m.group(2) if m.group(2) else None
        label = f"Cheque {action}" + (f" #{ref}" if ref else "")
        return ParsedNarration("CHQ", ref, party, label)

    # 3. Clean fallback so every single transaction has a simple narration
    if party:
        return ParsedNarration("OTHER", None, party, f"Bank {action} {prep} {party}")
    return ParsedNarration("OTHER", None, None, f"Bank {action}")
