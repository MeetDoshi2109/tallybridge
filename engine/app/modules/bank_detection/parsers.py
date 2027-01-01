"""
Bank-specific column-mapping templates.
Each entry maps the bank's raw column names to the canonical internal names.
"""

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


def normalise_row(row: dict, bank_code: str) -> dict:
    """Apply the bank's column map to produce a canonically named dict.

    The generic map is always the base so a detected bank whose map misses a
    particular header synonym still resolves every other column; the
    bank-specific entries take precedence where both define the same label.
    """
    col_map = dict(COLUMN_MAPS["GENERIC"])
    if bank_code != "GENERIC":
        col_map.update(COLUMN_MAPS.get(bank_code, {}))
    normalised: dict = {}
    for raw_col, value in row.items():
        canonical = col_map.get(str(raw_col).strip().lower(), raw_col)
        normalised[canonical] = value
    return normalised
