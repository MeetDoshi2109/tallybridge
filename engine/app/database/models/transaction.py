from sqlalchemy import Column, String, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import relationship
from app.database.connection import Base
import uuid


class Transaction(Base):
    __tablename__ = "transactions"

    id                 = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    file_id            = Column(String, ForeignKey("uploaded_files.id"), nullable=False, index=True)
    source_type        = Column(String, nullable=False)   # BANK_STATEMENT | EXCEL_ACCOUNTING
    transaction_date   = Column(String, nullable=False, index=True)   # ISO date string
    value_date         = Column(String)
    narration          = Column(String, nullable=False)   # original, never overwritten
    narration_cleaned  = Column(String)                   # sanitised version
    reference_number   = Column(String)
    # Store amounts as integer paise to avoid floating-point errors
    debit_paise        = Column(Integer, default=0)
    credit_paise       = Column(Integer, default=0)
    balance_paise      = Column(Integer, default=0)
    # AI suggestion
    suggested_ledger   = Column(String)
    confidence_score   = Column(Integer)                  # 0-100
    # User decision
    approved_ledger    = Column(String)
    approval_status    = Column(String, default="PENDING")  # PENDING | APPROVED | REJECTED
    approval_timestamp = Column(DateTime)
    # Duplicate detection
    idempotency_key    = Column(String, unique=True, index=True)
    created_at         = Column(DateTime, server_default=func.now())

    file            = relationship("UploadedFile", back_populates="transactions")
    reconciliations = relationship("Reconciliation", back_populates="transaction", lazy="select")
