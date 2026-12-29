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
        "date":                 "transaction_date",
        "txn date":             "transaction_date",
        "tran. date":           "transaction_date",
        "tran date":            "transaction_date",
        "transaction date":     "transaction_date",
        "value dt":             "value_date",
        "value date":           "value_date",
        "narration":            "narration",
        "description":          "narration",
        "particulars":          "narration",
        "transaction remarks":  "narration",
        "remarks":              "narration",
        "ref":                  "reference_number",
        "ref.":                 "reference_number",
        "ref no":               "reference_number",
        "reference no":         "reference_number",
        "reference number":     "reference_number",
        "cheque /reference no": "reference_number",
        "chq./ref.no.":         "reference_number",
        "ref no./cheque no.":   "reference_number",
        "debit":                "debit_amount",
        "debit amount":         "debit_amount",
        "withdrawal":           "debit_amount",
        "withdrawal amt.":      "debit_amount",
        "credit":               "credit_amount",
        "credit amount":        "credit_amount",
        "deposit":              "credit_amount",
        "deposit amt.":         "credit_amount",
        "balance":              "balance",
        "closing balance":      "balance",
    },
}


def normalise_row(row: dict, bank_code: str) -> dict:
    """Apply the bank's column map to produce a canonically named dict."""
    col_map = COLUMN_MAPS.get(bank_code, COLUMN_MAPS["GENERIC"])
    normalised: dict = {}
    for raw_col, value in row.items():
        canonical = col_map.get(str(raw_col).strip().lower(), raw_col)
        normalised[canonical] = value
    return normalised
