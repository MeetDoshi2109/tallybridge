"""
Narration parser — extracts structured fields and generates a simple,
human-readable narration (e.g. "UPI Payment to Gayatri Medisurge",
"NEFT Receipt from Paytm Payments", "Bank Charges", "ATM Cash Withdrawal")
for every bank transaction.

The generated ``cleaned`` narration doubles as the grouping key for the
"Group by Party" / bulk-clear view, so it has to stay stable and meaningful
across the very different narration styles used by Indian banks.

Narration rules
---------------
  * Never treat a date, amount, reference code or bank code as a counterparty.
    (This is what collapsed every HDFC row ending in "01/10/26" into the
    meaningless group "Bank Payment to 26".)
  * Counterparty names are kept in full — no length cap — so two different
    creditors that happen to share a long prefix can never be confused.
  * Bank/template tokens (INF, INFT, NEFT, CTS, OWCLG, …) are never a party.
  * When no counterparty can be confidently identified, fall back to a
    normalised form of the original narration instead of a generic
    "Bank Payment", so unrelated transactions never merge into one bucket.

Grouping rule ("Hybrid: parties + known fees/tax, split the rest")
------------------------------------------------------------------
The ``cleaned`` label is the group key, and it distinguishes rows as follows:

  * Identified party      → group by the full counterparty name
                            ("UPI Payment to Ayush").
  * Known bank category   → group by the category (fees, GST/tax, interest,
                            salary, rent, fixed deposit, cash, ATM, refund…),
                            because these map to one ledger.
  * No party / no category → split by a distinguishing identifier taken from
                            the bank reference column (cheque no. / UTR /
                            mandate id) or, failing that, from the longest
                            code inside the narration itself.  This stops
                            boilerplate rows like "By Owclg Cts From Br 15"
                            (1,000+ unrelated cheques) from collapsing into a
                            single group.
"""
import re
from dataclasses import dataclass


@dataclass
class ParsedNarration:
    payment_mode: str         # UPI | NEFT | IMPS | RTGS | CHQ | ATM | CASH | CHARGES | TAX | INTEREST | OTHER
    reference:    str | None
    counterparty: str | None
    cleaned:      str         # Simple automated narration for display & Tally


# ---------------------------------------------------------------------------
# Noise patterns — dates, amounts, reference codes and bank identifiers that
# must never be mistaken for a counterparty name.
# ---------------------------------------------------------------------------
_MONTHS = r"JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC"

# 01/10/26  ·  1-10-2026  ·  01.10.26  ·  2026-10-01  ·  01 OCT 26  ·  01OCT26
_DATE_RE = re.compile(
    r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b"
    r"|\b\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}\b"
    rf"|\b\d{{1,2}}[\s\-.]*(?:{_MONTHS})[A-Za-z]*[\s\-.]*\d{{2,4}}\b",
    re.I,
)

# USD7100.0@91.0  ·  @91.0  ·  7100.0@  ·  2,00,000.00  ·  17.41
_AMOUNT_RE = re.compile(
    r"\b(?:USD|EUR|GBP|INR|AED|SGD|JPY|AUD|CAD|CHF|NZD|HKD|SAR|MYR)\s?\d[\d,.]*@?[\d.,]*"
    r"|\d+\.\d+@[\d.,]*"
    r"|@\s?[\d.,]+"
    r"|\b\d{1,3}(?:,\d{2,3})+\.\d{1,2}\b",
    re.I,
)

# SBIN126274280356  ·  50301427047150  ·  0000071026172229
_LONG_CODE = re.compile(r"\b[A-Z]{2,6}\d{6,}\b|\b\d{6,}\b", re.I)
_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.I)

# Bank / branch routing identifiers (SBIN, HDFC0001234, …) are never a party.
_BANK_CODE = re.compile(
    r"^(?:SBIN|UTIB|UBIN|BKID|YESB|HDFC|ICIC|MAHB|TAUB|BARB|PUNB|KKBK|INDB|"
    r"CNRB|IDIB|IOBA|FDRL|RATN|SVCB|JSBL|SIBL|KVBL|TMBL|DCBL|COSB|PJSB|APGB)"
    r"[0-9A-Z]*$",
    re.I,
)

# Words that carry no counterparty information.
_NOISE_WORDS = {
    "UPI", "UPIR", "UPIDEBITREV", "UPIREV", "NEFT", "NEFTCR", "INF", "INFT", "IMPS",
    "RTGS", "CHQ", "CHEQUE", "BY", "TO", "FROM", "TRANSFER", "PAYMENT",
    "CREDIT", "DEBIT", "DR", "CR", "INB", "UTR", "NO", "TXN", "TRF", "AMT",
    "AMOUNT", "BRANCH", "REF", "REFERENCENO", "BANKREFERENCENO", "ONLINE",
    "BULK", "DTR", "ATM", "SERVICE", "FUND", "SELF", "CASH", "CLG", "CTS",
    "OW", "OWCLG", "RTN", "NACH", "MMT", "BIL", "INT", "INTT", "FD", "RD",
    "PROP", "AND", "THE", "LTD", "LIMITED", "PVT", "PRIVATE", "COMPANY",
    "CO", "AT", "ON", "BR", "CHARGES", "CHARGE", "CHG", "FEE", "PENALTY",
    "SMS", "ALERT", "GST", "IGST", "CGST", "SGST", "CHQPAID", "MONEYTRF",
    "FOR", "WITH", "VIA", "PER", "OF", "IN", "SMT", "SHRI", "SRI", "MRS", "MR", "MS",
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT",
    "NOV", "DEC",
}

# ---------------------------------------------------------------------------
# Category rules — checked first, before generic payment-mode handling.
# ---------------------------------------------------------------------------
_UPIR     = re.compile(r"UPIR|UPIDEBITREV|UPIREV|REVERSAL|REFUND", re.I)
_SELF_DEP = re.compile(r"DEPOSIT\s*SELF|SELF\s*DEPOSIT|CASH\s*DEP\b", re.I)
_ATM      = re.compile(r"\bATM\b|\bNWD\b|\bCWDR\b", re.I)
_CASH     = re.compile(r"\bCASH\b|\bCDM\b", re.I)
_GST      = re.compile(r"GST|\bCBIC\b|CENTRAL\s*BOARD\s*OF\s*INDIRECT", re.I)
_CHARGES  = re.compile(
    r"LF\s*CHG|CHG|CHARGE|SMS\s*ALERT|\bFEE\b|PENALTY|\bAMC\b|MIN\s*BAL|SERVICE\s*CHARGE",
    re.I,
)
_RETURNED = re.compile(r"CHEQUE\s*RETURN|CHQ\s*RETURN|\bRTN\b|INSUFFICIENT", re.I)
_INTEREST = re.compile(r"INTEREST|\bINT\b|\bINTT\b", re.I)
_SALARY   = re.compile(r"SALARY|SALARIES|PAYROLL", re.I)
_RENT     = re.compile(r"\bRENT\b|RENTAL", re.I)
_FIXED_DEPOSIT = re.compile(
    r"FDTHROUGH|FDREDEEM|FIXED\s*DEPOSIT|\bFD\b|TERM\s*DEPOSIT|FD\s*MATURITY", re.I
)
_FOREIGN  = re.compile(
    r"\bINW\d|FOREIGN\s*REMITTANCE|(?:USD|EUR|GBP|AED|SGD|JPY|AUD|CAD|CHF)\s?\d", re.I
)
_ADVANCE  = re.compile(r"ADVANCE\s*PAYMENT|IMPORT\s*BILL|ADVANCE\s*IMPORT", re.I)

# Payment-mode markers — matched as substrings so glued forms still work
# (NEFTCR-…, …CGST, MMT/IMPS/…).
_UPI  = re.compile(r"\bUPI\b|UPI[/\-]|\bUPIR\b", re.I)
_NEFT = re.compile(r"NEFT|INFT", re.I)
_IMPS = re.compile(r"IMPS", re.I)
_RTGS = re.compile(r"RTGS", re.I)
_CHQ  = re.compile(r"\bCHQ|\bCHEQUE", re.I)


def _is_name_token(tok: str) -> bool:
    """Heuristic: does this token look like a real counterparty name?

    Real names can be oddly vowel-poor ("MYNTRA"), so a single vowel is enough
    for reasonably short tokens; long tokens still need a healthy vowel ratio so
    reference-like strings ("NBNKGEVBEVBNDVLP") are rejected.
    """
    if not tok.isalpha() or not 3 <= len(tok) <= 40:
        return False
    if tok.upper() in _NOISE_WORDS:
        return False
    if _BANK_CODE.match(tok):
        return False
    vowels = sum(1 for c in tok.lower() if c in "aeiou")
    if vowels == 0:
        # Allow short acronyms (FDC, SBI) but reject long consonant runs (codes).
        return len(tok) <= 4
    if len(tok) <= 14:
        return True
    return vowels / len(tok) >= 0.2


def _extract_party(text: str) -> str | None:
    """Pull a readable counterparty name out of a bank narration."""
    s = _DATE_RE.sub(" ", text)
    s = _AMOUNT_RE.sub(" ", s)
    s = _IFSC.sub(" ", s)

    names: list[str] = []
    for tok in re.split(r"[^A-Za-z0-9]+", s):
        if not tok or not _is_name_token(tok):
            continue
        if names and names[-1].upper() == tok.upper():
            continue
        names.append(tok)
    if not names:
        return None
    # Keep the counterparty name in full — a length cap here previously
    # truncated genuine creditors (e.g. "…Medical Stores Priva Bki") and could
    # even merge two distinct long names that shared a 48-character prefix.
    return _prettify_name(" ".join(names))


def _fallback_narration(text: str) -> str:
    """Stable, human label for rows we cannot attribute to a party.

    Returns a normalised form of the original narration (dates, amounts and
    reference codes stripped) so distinct transactions never collapse into a
    single generic bucket.  The raw text is used only as a last resort and a
    date is never allowed back into the label.
    """
    base = _DATE_RE.sub(" ", text)
    base = _AMOUNT_RE.sub(" ", base)
    base = _IFSC.sub(" ", base)

    s = _LONG_CODE.sub(" ", base)
    s = re.sub(r"[^A-Za-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        # Everything was a reference code — keep the codes, but never the date.
        s = re.sub(r"[^A-Za-z0-9]+", " ", base)
        s = re.sub(r"\s+", " ", s).strip()
    if not s:
        # Nothing but a date/amount survived — the raw text is all we have.
        s = re.sub(r"\s+", " ", _DATE_RE.sub(" ", text)).strip()
    # No length cap: the full normalised narration is the group label.
    return _prettify_name(s) if s else "Bank Transaction"


def _prettify_name(raw: str) -> str:
    raw = re.sub(r"\s+", " ", raw).strip(" -/.,")
    if not raw:
        return ""
    upper = raw.upper()
    if upper.startswith("PAYTM"):
        return "Paytm Payments"
    if upper.startswith("PHONEPE"):
        return "PhonePe"
    if upper.startswith("GOOGLE PAY") or upper.startswith("GOOGLEPAY") or upper == "GPAY":
        return "Google Pay"
    if "GOOGLEADS" in upper or upper.startswith("GOOGLE ADS"):
        return "Google Ads"
    if upper.startswith("AMAZON"):
        return "Amazon"
    if upper.startswith("SWIGGY"):
        return "Swiggy"
    if upper.startswith("ZOMATO"):
        return "Zomato"
    if upper.startswith("MYNTRA"):
        return "Myntra"
    return raw.title()


def _branch_stripped(text: str) -> str:
    """Drop the trailing "/BRANCH : <branch name>" segment many banks append."""
    return re.split(r"\bBRANCH\b", text, maxsplit=1, flags=re.I)[0]


def _disambiguator(text: str) -> str | None:
    """A short reference/alphanumeric code that tells otherwise-identical rows apart.

    Used only when no counterparty could be identified, so that distinct
    transfers (e.g. "MMT/IMPS/6285125") never collapse into one group just
    because they share a payment mode.
    """
    text = _DATE_RE.sub(" ", text)
    for tok in re.split(r"[^A-Za-z0-9]+", text):
        if not 5 <= len(tok) <= 22:
            continue
        if not (any(c.isdigit() for c in tok) and any(c.isalpha() for c in tok)):
            continue
        if _BANK_CODE.match(tok) or _IFSC.match(tok) or tok.upper() in _NOISE_WORDS:
            continue
        return tok
    m = re.search(r"\b\d{4,}\b", text)
    return m.group(0) if m else None


def _reference_token(reference_number: str | None) -> str | None:
    """The bank reference (cheque no. / UTR / mandate id) as a label suffix.

    Some banks print an identical boilerplate narration for thousands of
    unrelated rows ("BY OWCLG-CTS From Br :15").  The only column that tells
    those rows apart is the reference, so it is appended to keep their groups
    split instead of collapsing into one bucket.
    """
    if reference_number is None:
        return None
    ref = re.sub(r"\s+", " ", str(reference_number)).strip()
    if not ref or ref.lower() in ("nan", "none", "null"):
        return None
    return ref


def _with_ref(label: str, text: str, ref_token: str | None) -> str:
    """Keep a no-party label unique so unrelated transactions never share a group.

    Appends the bank reference when one is available, otherwise a distinguishing
    code found inside the narration itself.  A token already present in the
    label is never duplicated (so a mandate id that already survived into the
    label does not get appended twice).
    """
    low = label.lower()
    if ref_token and ref_token.lower() not in low:
        return f"{label} · {ref_token}"
    if not ref_token:
        dis = _disambiguator(text)
        if dis and dis.lower() not in low:
            return f"{label} · {dis}"
    return label


def _mode_label(
    mode: str, action: str, prep: str, party: str | None, core: str, ref_token: str | None = None
) -> str:
    """Readable label for a payment-mode row; falls back to a distinguishing code."""
    if party:
        return f"{mode} {action} {prep} {party}"
    dis = _disambiguator(core)
    if dis:
        return f"{mode} {action} {dis}"
    return _with_ref(f"{mode} {action}", core, ref_token)


def parse_narration(
    narration: str,
    debit_paise: int = 0,
    credit_paise: int = 0,
    reference_number: str | None = None,
) -> ParsedNarration:
    text = re.sub(r"\s+", " ", (narration or "")).strip()
    is_credit = credit_paise > 0 and debit_paise == 0
    action = "Receipt" if is_credit else "Payment"
    prep = "from" if is_credit else "to"
    ref_token = _reference_token(reference_number)

    if not text:
        return ParsedNarration("OTHER", None, None, f"Bank {action}")

    # The branch suffix (e.g. "ATM SERVICE BRANCH") is metadata, not narration —
    # stripping it keeps words like "ATM" from being read as the transaction type.
    core = _branch_stripped(text)
    party = _extract_party(core)
    # A strong electronic-transfer marker plus a real counterparty means the row
    # is a transfer; an incidental word like "Charges 17.41" (common in the
    # "Txn Amt. … Charges. …/NEFT/…/Party" template) must not hijack it.
    transfer_with_party = party is not None and bool(
        _UPI.search(core) or _NEFT.search(core) or _IMPS.search(core) or _RTGS.search(core)
    )

    # 1. Special accounting / statutory / fee narrations
    if _UPIR.search(core):
        return ParsedNarration("UPI", None, None, "UPI Refund / Reversal")

    if _SELF_DEP.search(core):
        return ParsedNarration("CASH", None, None, "Self Cash Deposit")

    if _ATM.search(core):
        return ParsedNarration("ATM", None, None, "ATM Cash Withdrawal")

    if _CASH.search(core):
        return ParsedNarration(
            "CASH", None, None,
            "Cash Deposit" if is_credit else "Cash Withdrawal",
        )

    if _GST.search(core):
        return ParsedNarration("TAX", None, None, "GST / Bank Tax Charges")

    if _CHARGES.search(core) and not transfer_with_party:
        if re.search(r"LF\s*CHG", core, re.I):
            return ParsedNarration("CHARGES", None, None, "Bank Ledger Folio Charges")
        if re.search(r"SMS", core, re.I):
            return ParsedNarration("CHARGES", None, None, "Bank SMS Alert Charges")
        return ParsedNarration("CHARGES", None, None, "Bank Charges")

    if _RETURNED.search(core):
        # A returned cheque belongs to one specific original transaction, not a
        # shared category (unlike fees/tax/interest/cash), so each return is
        # kept in its own group by appending the bank reference (cheque no.).
        return ParsedNarration(
            "OTHER", None, None, _with_ref("Cheque / Bank Return", core, ref_token)
        )

    if _INTEREST.search(core):
        return ParsedNarration(
            "INTEREST", None, None,
            "Bank Interest Received" if is_credit else "Bank Interest Charged",
        )

    if _SALARY.search(core):
        return ParsedNarration(
            "OTHER", None, None,
            "Salary Received" if is_credit else "Salary Payment",
        )

    if _RENT.search(core):
        return ParsedNarration(
            "OTHER", None, None,
            "Rent Received" if is_credit else "Rent Payment",
        )

    if _FIXED_DEPOSIT.search(core):
        return ParsedNarration("OTHER", None, None, "Fixed Deposit")

    if _FOREIGN.search(core):
        return ParsedNarration(
            "OTHER", None, None,
            "Foreign Remittance Received" if is_credit else "Foreign Remittance Paid",
        )

    if _ADVANCE.search(core):
        return ParsedNarration("OTHER", None, None, "Advance Payment / Import Bill")

    # 2. Payment modes with counterparty extraction. When no counterparty is
    #    found, a distinguishing reference keeps distinct rows in separate
    #    groups instead of collapsing them into one generic bucket.
    if _UPI.search(core):
        if party and "paytm" in party.lower():
            return ParsedNarration("UPI", None, party, f"UPI {action} - {party}")
        return ParsedNarration("UPI", None, party, _mode_label("UPI", action, prep, party, core, ref_token))

    if _NEFT.search(core):
        if "paytm" in core.lower():
            return ParsedNarration("NEFT", None, "Paytm Payments", f"NEFT {action} {prep} Paytm Payments")
        return ParsedNarration("NEFT", None, party, _mode_label("NEFT", action, prep, party, core, ref_token))

    if _IMPS.search(core):
        return ParsedNarration("IMPS", None, party, _mode_label("IMPS", action, prep, party, core, ref_token))

    if _RTGS.search(core):
        return ParsedNarration("RTGS", None, party, _mode_label("RTGS", action, prep, party, core, ref_token))

    if _CHQ.search(core):
        ref_match = re.search(r"(?:CHQ|CHEQUE)[^\dA-Za-z]{0,6}(\d{3,})", core, re.I)
        ref = ref_match.group(1) if ref_match else None
        if party:
            label = f"Cheque {action} {prep} {party}"
        else:
            dis = ref or _disambiguator(core)
            label = f"Cheque {action} {dis}" if dis else f"Cheque {action}"
            label = _with_ref(label, core, ref_token)
        return ParsedNarration("CHQ", ref, party, label)

    # 3. Clean fallback so every single transaction has a stable narration.
    #    With no party the label is only a group key once it carries a
    #    distinguishing reference, so unrelated rows never share a group.
    if party:
        return ParsedNarration("OTHER", None, party, f"Bank {action} {prep} {party}")
    return ParsedNarration("OTHER", None, None, _with_ref(_fallback_narration(core), core, ref_token))
