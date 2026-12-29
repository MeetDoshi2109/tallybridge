"""Pydantic schema for the standard voucher object."""
from pydantic import BaseModel
from typing import Literal


VOUCHER_TYPES = Literal[
    "Payment", "Receipt", "Contra", "Journal",
    "Purchase", "Sales", "DebitNote", "CreditNote"
]


class VoucherEntrySchema(BaseModel):
    ledger: str
    debit:  str = "0.00"
    credit: str = "0.00"


class VoucherSchema(BaseModel):
    voucher_id:      str
    company_id:      str
    voucher_type:    VOUCHER_TYPES
    voucher_date:    str
    narration:       str | None = None
    entries:         list[VoucherEntrySchema]
    approval_status: Literal["PENDING", "APPROVED", "REJECTED"] = "PENDING"
    import_status:   Literal["PENDING", "IMPORTED", "FAILED", "PARTIAL"] = "PENDING"
