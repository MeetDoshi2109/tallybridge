"""
Bank detector — identifies which Indian bank a statement belongs to.

Detection is signal-weighted rather than "first substring wins" so a bank name
mentioned inside a narration (e.g. "NEFT TO SBI A/C ...") never overrides the
bank that actually issued the statement:

  * the *letterhead* — the first lines of the statement, where the issuing bank
    prints its own name and its own IFSC — is decisive,
  * IFSC prefixes (HDFC0001234, SBIN0001234, ...) found in the letterhead are
    near-certain evidence, while the same prefix appearing further down is
    usually a *counterparty* bank inside a narration and must not win,
  * the uploaded filename is also considered,
  * matches are whole-word/phrase, so "axis" no longer matches "taxes".

Only the letterhead and the leading block are scored; text past it is treated
as transaction body (noise for bank identification). The bank with the highest
score wins; if nothing scores highly enough the statement is treated as GENERIC
and parsed with the universal column map.
"""
import re
import logging

logger = logging.getLogger(__name__)

# The letterhead region - issuing bank name / own IFSC live here.
_LETTERHEAD_CHARS = 1500

# A slightly wider leading block. Matches here are weak (the transaction table
# frequently starts inside it) but still more meaningful than body text.
_HEADER_CHARS = 6000

# Minimum total score required before we commit to a specific bank.
_MIN_SCORE = 6

# code -> {display, keywords, ifsc}
#   keywords : lower-cased phrases/acronyms; longer phrases are more specific.
#   ifsc     : 4-letter IFSC bank prefixes (the leading code before branch).
BANK_PROFILES: dict[str, dict] = {
    "HDFC":     {"display": "HDFC Bank",           "keywords": ["hdfc bank", "hdfcbank", "hdfc"], "ifsc": ["HDFC"]},
    "ICICI":    {"display": "ICICI Bank",          "keywords": ["icici bank", "icici"], "ifsc": ["ICIC"]},
    "SBI":      {"display": "State Bank of India", "keywords": ["state bank of india", "sbi", "sbin"], "ifsc": ["SBIN", "SBHY", "SBBJ", "SBTR", "STBP", "SBTN"]},
    "AXIS":     {"display": "Axis Bank",           "keywords": ["axis bank", "axis"], "ifsc": ["UTIB", "AXIS"]},
    "KOTAK":    {"display": "Kotak Mahindra Bank", "keywords": ["kotak mahindra bank", "kotak mahindra", "kotak bank", "kotak"], "ifsc": ["KKBK"]},
    "BOB":      {"display": "Bank of Baroda",      "keywords": ["bank of baroda", "baroda"], "ifsc": ["BARB"]},
    "PNB":      {"display": "Punjab National Bank", "keywords": ["punjab national bank", "pnb"], "ifsc": ["PUNB"]},
    "IDFC":     {"display": "IDFC FIRST Bank",     "keywords": ["idfc first bank", "idfc bank", "idfc"], "ifsc": ["IDFB"]},
    "YES":      {"display": "YES Bank",            "keywords": ["yes bank"], "ifsc": ["YESB"]},
    "CANARA":   {"display": "Canara Bank",         "keywords": ["canara bank", "canara"], "ifsc": ["CNRB"]},
    "UNION":    {"display": "Union Bank of India", "keywords": ["union bank of india", "union bank"], "ifsc": ["UBIN"]},
    "BOI":      {"display": "Bank of India",       "keywords": ["bank of india"], "ifsc": ["BKID"]},
    "INDIAN":   {"display": "Indian Bank",         "keywords": ["indian bank"], "ifsc": ["IDIB"]},
    "IOB":      {"display": "Indian Overseas Bank", "keywords": ["indian overseas bank"], "ifsc": ["IOBA"]},
    "CENTRAL":  {"display": "Central Bank of India", "keywords": ["central bank of india"], "ifsc": ["CBIN"]},
    "UCO":      {"display": "UCO Bank",            "keywords": ["uco bank"], "ifsc": ["UCBA"]},
    "IDBI":     {"display": "IDBI Bank",           "keywords": ["idbi bank", "idbi"], "ifsc": ["IBKL"]},
    "FEDERAL":  {"display": "Federal Bank",        "keywords": ["federal bank"], "ifsc": ["FDRL"]},
    "INDUSIND": {"display": "IndusInd Bank",       "keywords": ["indusind bank", "indusind"], "ifsc": ["INDB"]},
    "BANDHAN":  {"display": "Bandhan Bank",        "keywords": ["bandhan bank", "bandhan"], "ifsc": ["BDBL"]},
    "RBL":      {"display": "RBL Bank",            "keywords": ["rbl bank"], "ifsc": ["RATN"]},
    "KARUR":    {"display": "Karur Vysya Bank",    "keywords": ["karur vysya bank"], "ifsc": ["KVBL"]},
    "SOUTH":    {"display": "South Indian Bank",   "keywords": ["south indian bank"], "ifsc": ["SIBL"]},
    "TMB":      {"display": "Tamilnad Mercantile Bank", "keywords": ["tamilnad mercantile bank"], "ifsc": ["TMBL"]},
    "PAYTM":    {"display": "Paytm Payments Bank", "keywords": ["paytm payments bank", "paytm bank"], "ifsc": ["PYTM"]},
    "AIRTEL":   {"display": "Airtel Payments Bank", "keywords": ["airtel payments bank"], "ifsc": ["AIRP"]},
    "DBS":      {"display": "DBS Bank",            "keywords": ["dbs bank"], "ifsc": ["DBSS"]},
    "HSBC":     {"display": "HSBC",                "keywords": ["hsbc bank", "hsbc"], "ifsc": ["HSBC"]},
    "CITI":     {"display": "Citibank",            "keywords": ["citibank", "citi bank"], "ifsc": ["CITI"]},
    "SC":       {"display": "Standard Chartered",  "keywords": ["standard chartered"], "ifsc": ["SCBL"]},
    "MAHA":     {"display": "Bank of Maharashtra", "keywords": ["bank of maharashtra", "mahabank"], "ifsc": ["MAHB"]},
    "AKOLA":    {"display": "Akola Janata Commercial Co-op Bank", "keywords": ["akola janata"], "ifsc": ["AKJB"]},
}

# Backwards-compatible views (kept because other modules/tests import them).
BANK_SIGNATURES = {code: p["keywords"] for code, p in BANK_PROFILES.items()}
BANK_DISPLAY_NAMES = {code: p["display"] for code, p in BANK_PROFILES.items()}

_ACCOUNT_RE = re.compile(
    r"(?:account|a/?c|acct)\s*(?:no\.?|num(?:ber)?|#)?\s*[:\-]?\s*([0-9Xx*]{6,})",
    re.I,
)

# The statement's *own* IFSC is printed in the metadata block next to a label
# ("IFSC: HDFC0001234", "IFSC / MICR Code : AKJB0000015", "IFS Code : SBIN0000357").
# Matching the label before the code distinguishes it from the flood of
# counterparty IFSCs that appear inside individual transaction narrations.
_OWN_IFSC_RE = re.compile(r"ifsc?\b[\s\S]{0,40}?([A-Z]{4})0[A-Z0-9]{6}", re.IGNORECASE)


def _compile_keyword_re(keywords: list[str]) -> re.Pattern:
    # Longest first so "bank of india" is preferred over a bare "india"-style hit.
    ordered = sorted(keywords, key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(k) for k in ordered) + r")(?![a-z0-9])")


_KEYWORD_RES = {code: _compile_keyword_re(p["keywords"]) for code, p in BANK_PROFILES.items()}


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

    def detect(self, text: str, filename: str | None = None) -> str:
        """Return the detected bank code or 'GENERIC'.

        `filename` (the original upload name) is used as an extra hint because
        net-banking exports are commonly named e.g. "HDFC_statement_dec.xlsx".
        """
        text = text or ""
        upper = text.upper()
        lower = text.lower()
        letterhead = lower[:_LETTERHEAD_CHARS]
        lead_block = lower[_LETTERHEAD_CHARS:_HEADER_CHARS]
        # A filename hint excludes the extension so ".xls" never matches a bank.
        fname = ""
        if filename:
            fname = re.sub(r"\.[a-z0-9]{1,5}$", "", filename.lower())

        # IFSC prefixes printed next to an "IFSC" label — these belong to the
        # issuing bank, not to counterparty banks named in narrations.
        own_ifsc = {m.group(1) for m in _OWN_IFSC_RE.finditer(upper[:_HEADER_CHARS])}

        scores: dict[str, int] = {}
        for code in BANK_PROFILES:
            profile = BANK_PROFILES[code]
            score = 0
            kw_re = _KEYWORD_RES[code]
            # Issuing-bank name in the letterhead is decisive.
            for match in kw_re.finditer(letterhead):
                score += len(match.group(0)) * 10
            # A name further into the leading block is weak — the transaction
            # table usually starts inside this window.
            for match in kw_re.finditer(lead_block):
                score += len(match.group(0)) * 2
            if fname and kw_re.search(fname):
                score += 20
            # The statement's own (labelled) IFSC prefix is near-conclusive.
            if own_ifsc & set(profile["ifsc"]):
                score += 60
            if score:
                scores[code] = score

        if not scores:
            return "GENERIC"

        best_code, best_score = max(scores.items(), key=lambda kv: kv[1])
        if best_score < _MIN_SCORE:
            return "GENERIC"
        logger.info("Detected bank: %s (score=%d, candidates=%s)", best_code, best_score, scores)
        return best_code

    def display_name(self, bank_code: str) -> str | None:
        """Human-friendly bank name for a detected code (None when generic)."""
        return BANK_DISPLAY_NAMES.get(bank_code)
