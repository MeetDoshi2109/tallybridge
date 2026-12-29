"""
Reusable test fixtures — sample transaction and voucher data.
"""

HDFC_BANK_ROWS = [
    {
        "transaction_date": "15/12/2026",
        "narration":        "UPI/AMAZON PAY/987654321",
        "reference_number": "UTR987654321",
        "debit_amount":     "1200.00",
        "credit_amount":    "0.00",
        "balance":          "45000.00",
    },
    {
        "transaction_date": "16/12/2026",
        "narration":        "NEFT/SALARY DEC 2026/EMPLOYER",
        "reference_number": "NEFT20261216",
        "debit_amount":     "0.00",
        "credit_amount":    "50000.00",
        "balance":          "95000.00",
    },
    {
        "transaction_date": "17/12/2026",
        "narration":        "ATM WITHDRAWAL SEC 15",
        "reference_number": "",
        "debit_amount":     "5000.00",
        "credit_amount":    "0.00",
        "balance":          "90000.00",
    },
    {
        "transaction_date": "18/12/2026",
        "narration":        "HDFC BANK CHARGES SMS ALERT",
        "reference_number": "",
        "debit_amount":     "25.00",
        "credit_amount":    "0.00",
        "balance":          "89975.00",
    },
]

VOUCHER_EXCEL_ROWS = [
    {
        "date":         "15/12/2026",
        "voucher type": "Payment",
        "ledger":       "Amazon Expenses",
        "debit":        "1200.00",
        "credit":       "0.00",
        "narration":    "Amazon purchase",
    },
    {
        "date":         "16/12/2026",
        "voucher type": "Receipt",
        "ledger":       "Sales Income",
        "debit":        "0.00",
        "credit":       "50000.00",
        "narration":    "Sales receipt",
    },
]

TALLY_IMPORT_SUCCESS_XML = """
<IMPORTRESULT>
  <CREATED>2</CREATED><ALTERED>0</ALTERED>
  <DELETED>0</DELETED><SKIPPED>0</SKIPPED>
</IMPORTRESULT>
"""

TALLY_IMPORT_PARTIAL_XML = """
<IMPORTRESULT>
  <CREATED>1</CREATED><ALTERED>0</ALTERED>
  <LINEERROR>Ledger not found: Amazon Expenses</LINEERROR>
</IMPORTRESULT>
"""
