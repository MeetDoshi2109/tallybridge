"""
Bank-specific column-mapping templates.
Each entry maps the bank's raw column names to the canonical internal names.
"""
import re


def normalise_label(value) -> str:
    """Reduce a header cell to a punctuation-insensitive key for *detection*.

    "Txn. Date", "TXN DATE" and "txn date" all collapse to "txn date", so a
    statement is recognised regardless of how the bank punctuated its headers.
    The original label is still stored on the row for the column map lookup.
    """
    if value is None:
        return ""
    text = str(value).strip().lower().replace("\n", " ")
    text = re.sub(r"[.\-_/()]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


COLUMN_MAPS: dict[str, dict[str, str]] = {
    "HDFC": {
        "date":           "transaction_date",
        "narration":      "narration",
        "chq./ref.no.":   "reference_number",
        "value dt":       "value_date",
        "withdrawal amt.": "debit_amount",
        "deposit amt.":   "credit_amount",
        "closing balance": "balance",
    },
    "ICICI": {
        "transaction date": "transaction_date",
        "transaction remarks": "narration",
        "ref no./cheque no.": "reference_number",
        "withdrawal amount (inr )": "debit_amount",
        "deposit amount (inr )": "credit_amount",
        "balance (inr )": "balance",
    },
    "SBI": {
        "txn date":   "transaction_date",
        "description": "narration",
        "ref no./cheque no.": "reference_number",
        "debit":      "debit_amount",
        "credit":     "credit_amount",
        "balance":    "balance",
    },
    "AXIS": {
        "tran. date": "transaction_date",
        "particulars": "narration",
        "chq no.":    "reference_number",
        "debit":      "debit_amount",
        "credit":     "credit_amount",
        "balance":    "balance",
    },
    "KOTAK": {
        "transaction date": "transaction_date",
        "description":      "narration",
        "chq / ref number": "reference_number",
        "debit amount":     "debit_amount",
        "credit amount":    "credit_amount",
        "balance":          "balance",
    },
    "BOB": {
        "txn date":    "transaction_date",
        "description": "narration",
        "ref. no.":    "reference_number",
        "debit":       "debit_amount",
        "credit":      "credit_amount",
        "balance":     "balance",
    },
    "PNB": {
        "date":        "transaction_date",
        "particulars": "narration",
        "cheque no":   "reference_number",
        "debit":       "debit_amount",
        "credit":      "credit_amount",
        "balance":     "balance",
    },
    "IDFC": {
        "date":        "transaction_date",
        "narration":   "narration",
        "ref. number": "reference_number",
        "debit":       "debit_amount",
        "credit":      "credit_amount",
        "balance":     "balance",
    },
    "GENERIC": {
        "date":                       "transaction_date",
        "txn date":                   "transaction_date",
        "txn. date":                  "transaction_date",
        "tran. date":                 "transaction_date",
        "tran date":                  "transaction_date",
        "trn date":                   "transaction_date",
        "transaction date":           "transaction_date",
        "date of transaction":        "transaction_date",
        "date of txn":                "transaction_date",
        "entry date":                 "transaction_date",
        "entry dt":                   "transaction_date",
        "entry dt.":                  "transaction_date",
        "date of entry":              "transaction_date",
        "post date":                  "transaction_date",
        "posting date":               "transaction_date",
        "booking date":               "transaction_date",
        "value dt":                   "value_date",
        "value dt.":                  "value_date",
        "value date":                 "value_date",
        "narration":                  "narration",
        "narrative":                  "narration",
        "description":                "narration",
        "particulars":                "narration",
        "transaction remarks":        "narration",
        "transaction details":        "narration",
        "transaction description":    "narration",
        "remarks":                    "narration",
        "details":                    "narration",
        "ref":                        "reference_number",
        "ref.":                       "reference_number",
        "ref no":                     "reference_number",
        "ref no.":                    "reference_number",
        "reference":                  "reference_number",
        "reference no":               "reference_number",
        "reference no.":              "reference_number",
        "reference number":           "reference_number",
        "cheque":                     "reference_number",
        "cheque no":                  "reference_number",
        "cheque no.":                 "reference_number",
        "chq":                        "reference_number",
        "chq no":                     "reference_number",
        "chq no.":                    "reference_number",
        "chq./ref.no.":               "reference_number",
        "chq no/ref no":              "reference_number",
        "chq / ref number":           "reference_number",
        "chq/ref no":                 "reference_number",
        "chq / ref no":               "reference_number",
        "cheque / reference no":      "reference_number",
        "cheque /reference no":       "reference_number",
        "cheque/reference no":        "reference_number",
        "ref no./cheque no.":         "reference_number",
        "instrument no":              "reference_number",
        "instrument number":          "reference_number",
        "utr":                        "reference_number",
        "debit":                      "debit_amount",
        "debits":                     "debit_amount",
        "debit amount":               "debit_amount",
        "debit amt":                  "debit_amount",
        "debit amt.":                 "debit_amount",
        "debit(inr)":                 "debit_amount",
        "withdrawal":                 "debit_amount",
        "withdrawal amt":             "debit_amount",
        "withdrawal amt.":            "debit_amount",
        "withdrawal amount":          "debit_amount",
        "withdrawal amount (inr)":    "debit_amount",
        "withdrawal amount (inr )":   "debit_amount",
        "dr":                         "debit_amount",
        "paid out":                   "debit_amount",
        "payments":                   "debit_amount",
        "credit":                     "credit_amount",
        "credits":                    "credit_amount",
        "credit amount":              "credit_amount",
        "credit amt":                 "credit_amount",
        "credit amt.":                "credit_amount",
        "credit(inr)":                "credit_amount",
        "deposit":                    "credit_amount",
        "deposit amt":                "credit_amount",
        "deposit amt.":               "credit_amount",
        "deposit amount":             "credit_amount",
        "deposit amount (inr)":       "credit_amount",
        "deposit amount (inr )":      "credit_amount",
        "cr":                         "credit_amount",
        "paid in":                    "credit_amount",
        "receipts":                   "credit_amount",
        "balance":                    "balance",
        "closing balance":            "balance",
        "closing bal":                "balance",
        "closing bal.":               "balance",
        "running balance":            "balance",
        "available balance":          "balance",
        "balance amount":             "balance",
    },
}

# Every raw header label we recognise across the generic and bank-specific maps.
# Used by the tabular parsers to locate the real header row inside a statement
# that carries account metadata before the table.
KNOWN_COLUMN_LABELS = frozenset(
    label for column_map in COLUMN_MAPS.values() for label in column_map
)

# Punctuation-insensitive view of the same labels, for tolerant header matching.
KNOWN_COLUMN_LABELS_NORM = frozenset(
    label for label in (normalise_label(l) for l in KNOWN_COLUMN_LABELS) if label
)


def generic_column_aliases(*canonical_names: str) -> dict[str, list[str]]:
    """Return the raw GENERIC header labels grouped by canonical column name.

    The tabular parsers (Excel/PDF) each need to recognise bank headers while
    locating the real header row. Rather than keep their own narrower copies of
    the synonym list — which drift and silently drop any bank whose wording
    isn't in *that* copy — they merge these in. The generic map therefore stays
    the single source of truth: a synonym learned here is honoured everywhere.
    """
    wanted = set(canonical_names)
    grouped: dict[str, list[str]] = {name: [] for name in canonical_names}
    for raw, canonical in COLUMN_MAPS["GENERIC"].items():
        if canonical in wanted:
            grouped[canonical].append(raw)
    return grouped


def _build_lookup(bank_code: str) -> dict[str, str]:
    """Merge the generic map with a bank's overrides and index every entry both
    by its raw label and by its punctuation-insensitive form, so a header cell
    matches no matter how the bank punctuated it ("Chq. No.", "CHQ NO")."""
    col_map = dict(COLUMN_MAPS["GENERIC"])
    if bank_code != "GENERIC":
        col_map.update(COLUMN_MAPS.get(bank_code, {}))
    lookup: dict[str, str] = {}
    for raw, canonical in col_map.items():
        lookup[raw.strip().lower()] = canonical
    for raw, canonical in col_map.items():
        lookup.setdefault(normalise_label(raw), canonical)
    return lookup


_LOOKUPS: dict[str, dict[str, str]] = {code: _build_lookup(code) for code in COLUMN_MAPS}


def normalise_row(row: dict, bank_code: str) -> dict:
    """Apply the bank's column map to produce a canonically named dict.

    The generic map is always the base so a detected bank whose map misses a
    particular header synonym still resolves every other column; the
    bank-specific entries take precedence where both define the same label.
    Matching is punctuation-insensitive so "Entry Date" and "entry date" both
    resolve to ``transaction_date``.
    """
    lookup = _LOOKUPS.get(bank_code) or _LOOKUPS["GENERIC"]
    normalised: dict = {}
    for raw_col, value in row.items():
        canonical = (
            lookup.get(str(raw_col).strip().lower())
            or lookup.get(normalise_label(raw_col))
            or raw_col
        )
        normalised[canonical] = value
    return normalised
