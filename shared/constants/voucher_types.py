VOUCHER_TYPES = [
    "Payment",
    "Receipt",
    "Contra",
    "Journal",
    "Purchase",
    "Sales",
    "DebitNote",
    "CreditNote",
]

TALLY_VERSIONS = ["PRIME", "ERP9"]

SOURCE_TYPES = ["BANK_STATEMENT", "EXCEL_ACCOUNTING"]

APPROVAL_STATUSES = ["PENDING", "APPROVED", "REJECTED"]

IMPORT_STATUSES = ["PENDING", "IMPORTED", "FAILED", "PARTIAL"]

CONFIDENCE_THRESHOLDS = {
    "STRONG":  95,
    "SUGGEST": 75,
}

SUPPORTED_BANKS = ["HDFC", "ICICI", "SBI", "AXIS", "KOTAK", "BOB", "PNB", "IDFC", "GENERIC"]

SUPPORTED_FILE_TYPES = ["PDF", "XLSX", "XLS", "CSV"]
