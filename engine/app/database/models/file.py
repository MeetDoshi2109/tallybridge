from sqlalchemy import Column, String, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import relationship
from app.database.connection import Base
import uuid


class UploadedFile(Base):
    __tablename__ = "uploaded_files"

    id          = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id  = Column(String, ForeignKey("companies.id"), nullable=False, index=True)
    filename    = Column(String, nullable=False)
    file_type   = Column(String, nullable=False)   # PDF | XLSX | XLS | CSV
    source_type = Column(String, nullable=False)   # BANK_STATEMENT | EXCEL_ACCOUNTING
    file_hash   = Column(String, nullable=False, index=True)
    file_path   = Column(String, nullable=False)
    status      = Column(String, default="UPLOADED")  # UPLOADED | PROCESSING | PROCESSED | FAILED
    bank_name      = Column(String)   # detected bank (bank statements only)
    account_number = Column(String)   # detected account number (best-effort)
    bank_ledger    = Column(String)   # exact Tally bank ledger chosen by the user
    created_at  = Column(DateTime, server_default=func.now())

    company          = relationship("Company", back_populates="uploaded_files")
    processing_jobs  = relationship("ProcessingJob", back_populates="file", lazy="select")
    transactions     = relationship("Transaction", back_populates="file", lazy="select")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id            = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    file_id       = Column(String, ForeignKey("uploaded_files.id"), nullable=False)
    job_type      = Column(String, default="EXTRACT")
    status        = Column(String, default="QUEUED")  # QUEUED | RUNNING | DONE | FAILED
    error_message = Column(String)
    # Granular progress so the UI never appears stuck: 0-100 plus a human label.
    progress      = Column(Integer, default=0)
    current_stage = Column(String)
    created_at    = Column(DateTime, server_default=func.now())
    updated_at    = Column(DateTime, server_default=func.now(), onupdate=func.now())

    file = relationship("UploadedFile", back_populates="processing_jobs")
