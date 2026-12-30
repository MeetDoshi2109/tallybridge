from sqlalchemy import Column, String, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import relationship
from app.database.connection import Base
import uuid


class Voucher(Base):
    __tablename__ = "vouchers"

    id                 = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id         = Column(String, ForeignKey("companies.id"), nullable=False)
    file_id            = Column(String, ForeignKey("uploaded_files.id"))  # source upload (for grouping)
    voucher_type       = Column(String, nullable=False)   # Payment | Receipt | Contra | Journal | ...
    voucher_date       = Column(String, nullable=False)
    voucher_number     = Column(String)
    narration          = Column(String)
    source_type        = Column(String)                   # BANK_STATEMENT | EXCEL_ACCOUNTING
    voucher_reference  = Column(String)
    approval_status    = Column(String, default="PENDING")  # PENDING | APPROVED | REJECTED
    import_status      = Column(String, default="PENDING")  # PENDING | IMPORTED | FAILED | PARTIAL
    import_batch_id    = Column(String, index=True)
    idempotency_key    = Column(String, unique=True, index=True)
    confidence_score   = Column(Integer)
    created_at         = Column(DateTime, server_default=func.now())
    updated_at         = Column(DateTime, server_default=func.now(), onupdate=func.now())

    company      = relationship("Company", back_populates="vouchers")
    entries      = relationship("VoucherEntry", back_populates="voucher", lazy="joined", cascade="all, delete-orphan")
    import_logs  = relationship("ImportLog", back_populates="voucher", lazy="select")


class VoucherEntry(Base):
    __tablename__ = "voucher_entries"

    id           = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    voucher_id   = Column(String, ForeignKey("vouchers.id"), nullable=False)
    ledger_id    = Column(String, ForeignKey("ledgers.id"), nullable=False)
    ledger_name  = Column(String, nullable=False)   # denormalised for audit
    debit_paise  = Column(Integer, default=0)
    credit_paise = Column(Integer, default=0)

    voucher = relationship("Voucher", back_populates="entries")
    ledger  = relationship("Ledger", back_populates="voucher_entries")


class ImportLog(Base):
    __tablename__ = "import_logs"

    id             = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    voucher_id     = Column(String, ForeignKey("vouchers.id"), nullable=False)
    tally_response = Column(String)
    import_status  = Column(String)
    created_at     = Column(DateTime, server_default=func.now())

    voucher = relationship("Voucher", back_populates="import_logs")


class Reconciliation(Base):
    __tablename__ = "reconciliations"

    id                  = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    transaction_id      = Column(String, ForeignKey("transactions.id"), nullable=False)
    matched_voucher_id  = Column(String, ForeignKey("vouchers.id"))
    status              = Column(String, default="UNMATCHED")  # MATCHED | UNMATCHED | PARTIAL
    created_at          = Column(DateTime, server_default=func.now())

    transaction = relationship("Transaction", back_populates="reconciliations")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id          = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id     = Column(String, ForeignKey("users.id"))
    action      = Column(String, nullable=False)
    entity_type = Column(String)
    entity_id   = Column(String)
    created_at  = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="audit_logs")


class ErrorLog(Base):
    __tablename__ = "error_logs"

    id         = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    level      = Column(String, default="ERROR")   # ERROR | WARNING | INFO
    source     = Column(String)                     # failing action / endpoint
    message    = Column(String, nullable=False)
    detail     = Column(String)                     # full reason / raw response / traceback
    created_at = Column(DateTime, server_default=func.now(), index=True)
