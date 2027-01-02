"""
Narration classifier — automatically selects the best Tally ledger based on
the transaction name/narration, payment mode, and debit/credit direction.

Supports:
  1. User-defined custom mapping rules (highest priority)
  2. Specific Indian banking, business, tax, vendor, and bank-transfer rules
  3. Smart direction-aware Tally defaults so every transaction has an accurate ledger
"""
import re
import logging

logger = logging.getLogger(__name__)

# Ledger name → Tally default parent group (used when auto-creating ledgers)
LEDGER_GROUPS: dict[str, str] = {
    "Paytm / UPI Settlement":            "Sales Accounts",
    "Bank Transfer":                     "Bank Accounts",
    "Medical & Pharma Purchases":        "Purchase Accounts",
    "Supplier / Vendor Purchases":       "Purchase Accounts",
    "Online Purchases":                  "Purchase Accounts",
    "Financial & Professional Services": "Indirect Expenses",
    "Food & Refreshments":               "Indirect Expenses",
    "Salary Expense":                    "Indirect Expenses",
    "Rent Expense":                      "Indirect Expenses",
    "Electricity Expense":               "Indirect Expenses",
    "Telephone Expenses":                "Indirect Expenses",
    "Internet Expenses":                 "Indirect Expenses",
    "Insurance Expenses":                "Indirect Expenses",
    "Travel & Conveyance":               "Indirect Expenses",
    "Hotel & Accommodation":             "Indirect Expenses",
    "Office Expenses":                   "Indirect Expenses",
    "Bank Charges":                      "Indirect Expenses",
    "GST Payable":                       "Duties & Taxes",
    "TDS Payable":                       "Duties & Taxes",
    "Loan Repayment":                    "Loans (Liability)",
    "Interest Received":                 "Indirect Incomes",
    "Cash":                              "Cash-in-Hand",
    "Customer Receipts":                 "Sundry Debtors",
    "Party / Personal Payments":         "Sundry Creditors",
    "UPI Refund / Reversal":             "Suspense A/c",
    "UPI Payments":                      "Indirect Expenses",
    "UPI Receipts":                      "Sales Accounts",
    "Bank Payments":                     "Indirect Expenses",
    "Bank Receipts":                     "Indirect Incomes",
}

# Keyword pattern → (ledger_name, confidence)
# Ordered from most specific to most general.
KEYWORD_RULES: list[tuple[re.Pattern, str, int]] = [
    # Reversals / refunds
    (re.compile(r"\b(upir|upidebitrev|upirev|reversal|refund)\b", re.I),
     "UPI Refund / Reversal", 92),

    # Taxes & statutory dues
    (re.compile(r"\b(gst|igst|cgst|sgst|central\s*board\s*of\s*indirect|cbic|indirect\s*ta)\b", re.I),
     "GST Payable", 92),
    (re.compile(r"\b(tds|income\s*tax|advance\s*tax|challan)\b", re.I),
     "TDS Payable", 90),

    # Bank charges & fees
    (re.compile(r"\b(lf\s*chg|chg|bank\s*charge|charges|bank\s*fee|sms\s*alert|sms\s*charge|penalty|amc|min\s*bal)\b", re.I),
     "Bank Charges", 92),

    # Cash & ATM
    (re.compile(r"\b(deposit\s*self|self\s*deposit|cash\s*dep)\b", re.I),
     "Cash", 92),
    (re.compile(r"\batm\b", re.I),
     "Cash", 90),

    # Internal / bank account transfers (e.g. "Bank Account XXXXXXXX4477")
    (re.compile(r"bank\s*account\s*[x\d]+|bank\s*a/c\s*[x\d]+", re.I),
     "Bank Transfer", 90),

    # Payment aggregators / settlements
    (re.compile(r"\b(paytm|phonepe|bharatpe|razorpay|cashfree|stripe|ptyes)\b", re.I),
     "Paytm / UPI Settlement", 88),

    # Medical / pharma / healthcare (handles singular + plural)
    (re.compile(r"\b(medical\w*|medisurge|pharma\w*|chemist\w*|drug\w*|clinic\w*|hospital\w*|diagnostic\w*|surgical\w*|health\w*)\b", re.I),
     "Medical & Pharma Purchases", 88),

    # Financial, accounting, legal & professional services
    (re.compile(r"\b(financial\w*|finance|consultan\w*|accountant|chartered|audit\w*|legal|advocate|broker\w*)\b", re.I),
     "Financial & Professional Services", 86),

    # Online shopping / e-commerce
    (re.compile(r"\b(amazon|flipkart|myntra|meesho|nykaa|bigbasket)\b", re.I),
     "Online Purchases", 88),

    # Food & dining
    (re.compile(r"\b(swiggy|zomato|uber\s*eats|restaurant|cafe|bakery|hotel\s*food)\b", re.I),
     "Food & Refreshments", 88),

    # Payroll & rent
    (re.compile(r"\b(salary|salaries|payroll|wages)\b", re.I),
     "Salary Expense", 95),
    (re.compile(r"\b(rent|rental|lease)\b", re.I),
     "Rent Expense", 92),

    # Utilities
    (re.compile(r"\b(electricity|bescom|msedcl|tnebl|mahavitaran|power|water\s*bill|gas\s*bill)\b", re.I),
     "Electricity Expense", 90),
    (re.compile(r"\b(telephone|mobile|airtel|jio|vodafone|recharge)\b", re.I),
     "Telephone Expenses", 87),
    (re.compile(r"\b(internet|broadband|bsnl|act\s*fibernet|wifi)\b", re.I),
     "Internet Expenses", 87),

    # Loans, insurance & interest
    (re.compile(r"\b(loan|emi|equated\s*monthly|bajaj\s*finserv)\b", re.I),
     "Loan Repayment", 85),
    (re.compile(r"\b(insurance|premium|lic|health\s*insurance|policy)\b", re.I),
     "Insurance Expenses", 86),
    (re.compile(r"\b(dividend|interest\s*received|fd\s*interest|int\.?\s*pd)\b", re.I),
     "Interest Received", 88),

    # Travel & accommodation
    (re.compile(r"\b(fuel|petrol|diesel|hpcl|ioc|bpcl|indian\s*oil)\b", re.I),
     "Travel & Conveyance", 84),
    (re.compile(r"\b(travel|cab|ola|uber|rapido|irctc|indigo|air\s*india|bus|train|flight)\b", re.I),
     "Travel & Conveyance", 82),
    (re.compile(r"\b(hotel|accommodation|oyo|makemytrip|goibibo)\b", re.I),
     "Hotel & Accommodation", 80),

    # Office / maintenance
    (re.compile(r"\b(stationary|stationery|paper|ink|printer|courier|maintenance|repair)\b", re.I),
     "Office Expenses", 80),

    # Business suppliers / distributors / traders / agencies
    (re.compile(r"\b(distributor\w*|agenc\w*|enterprise\w*|trader\w*|trading|wholesale\w*|supplier\w*|mart|emporium|hardware|electronics|store\w*)\b", re.I),
     "Supplier / Vendor Purchases", 82),
]


def get_parent_group(ledger_name: str) -> str:
    """Return the default Tally parent group for a suggested ledger name."""
    return LEDGER_GROUPS.get(ledger_name, "Indirect Expenses")


class NarrationClassifier:

    def classify(
        self,
        narration: str,
        debit_paise: int = 0,
        credit_paise: int = 0,
        custom_rules: list[tuple[str, str, int]] | None = None,
        cleaned: str | None = None,
    ) -> tuple[str | None, int]:
        """
        Returns (ledger_name, confidence).
        Checks custom user rules first, then specific keyword rules,
        then smart direction-aware defaults.

        ``cleaned`` is the simplified narration produced by ``parse_narration``.
        Rules must be matched against it as well as the raw bank narration,
        because user rules are saved from that simplified label (see the review
        UI).  Otherwise a bank whose raw narration is a machine code (HDFC:
        "NEFTDR-IDIB000A008-TREASURERANDSECRET …") never matches a rule saved as
        "NEFTDR TREASURERANDSECRET" and every row falls through to the generic
        Bank Payments / Bank Receipts default — while SBI, whose raw narration
        embeds the party name, matches normally.
        """
        text = narration or ""
        clean = cleaned or ""
        search_text = f"{text} {clean}"
        upper = search_text.upper()
        is_credit = credit_paise > 0 and debit_paise == 0

        # 1. User-defined mapping rules (highest priority)
        if custom_rules:
            for pattern, ledger_name, conf in custom_rules:
                if pattern and pattern.upper() in upper:
                    return ledger_name, conf

        # 2. Specific Indian accounting keyword rules
        for pattern, ledger, confidence in KEYWORD_RULES:
            if pattern.search(search_text):
                # For payment aggregator debits, treat as UPI/Party payment rather than sales settlement
                if ledger == "Paytm / UPI Settlement" and not is_credit:
                    return "Party / Personal Payments", 75
                logger.debug("Classifier matched '%s' → %s (%d%%)", text[:40], ledger, confidence)
                return ledger, confidence

        # 3. Smart direction-aware Tally defaults based on transfer/party type
        if is_credit:
            if re.search(r"\bupi\b|/\w{4}/", text, re.I):
                return "Customer Receipts", 75
            return "Bank Receipts", 65
        if debit_paise > 0:
            if re.search(r"\bupi\b|/\w{4}/", text, re.I):
                return "Party / Personal Payments", 72
            return "Bank Payments", 65
        return None, 0
