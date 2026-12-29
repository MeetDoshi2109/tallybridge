"""
Pydantic schema for the standard transaction object.
Used for API validation and serialisation in the engine.
"""
from pydantic import BaseModel, Field
from typing import Literal


class TransactionSchema(BaseModel):
    transaction_id:   str
    source_type:      Literal["BANK_STATEMENT", "EXCEL_ACCOUNTING"]
    transaction_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    value_date:       str | None = None
    narration:        str
    reference_number: str | None = None
    debit_amount:     str = "0.00"
    credit_amount:    str = "0.00"
    balance:          str = "0.00"
    suggested_ledger: str | None = None
    confidence_score: int | None = Field(None, ge=0, le=100)
    approval_status:  Literal["PENDING", "APPROVED", "REJECTED"] = "PENDING"
