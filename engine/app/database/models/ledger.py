from sqlalchemy import Column, String, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import relationship
from app.database.connection import Base
import uuid


class Ledger(Base):
    __tablename__ = "ledgers"

    id              = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id      = Column(String, ForeignKey("companies.id"), nullable=False)
    ledger_name     = Column(String, nullable=False)
    parent_group    = Column(String)
    tally_guid      = Column(String)
    tally_master_guid = Column(String)
    created_at      = Column(DateTime, server_default=func.now())

    company         = relationship("Company", back_populates="ledgers")
    ledger_mappings = relationship("LedgerMapping", back_populates="ledger", lazy="select")
    voucher_entries = relationship("VoucherEntry", back_populates="ledger", lazy="select")


class LedgerMapping(Base):
    __tablename__ = "ledger_mappings"

    id                 = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id         = Column(String, ForeignKey("companies.id"), nullable=False)
    narration_pattern  = Column(String, nullable=False)
    ledger_id          = Column(String, ForeignKey("ledgers.id"), nullable=False)
    confidence         = Column(Integer, default=100)
    created_at         = Column(DateTime, server_default=func.now())

    company = relationship("Company", back_populates="ledger_mappings")
    ledger  = relationship("Ledger", back_populates="ledger_mappings")
