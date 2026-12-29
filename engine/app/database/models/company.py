from sqlalchemy import Column, String, DateTime, ForeignKey, func
from sqlalchemy.orm import relationship
from app.database.connection import Base
import uuid


class Company(Base):
    __tablename__ = "companies"

    id              = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    organisation_id = Column(String, ForeignKey("organisations.id"), nullable=False)
    company_name    = Column(String, nullable=False)
    tally_version   = Column(String, default="PRIME")  # PRIME | ERP9
    created_at      = Column(DateTime, server_default=func.now())

    organisation     = relationship("Organisation", back_populates="companies")
    tally_connections = relationship("TallyConnection", back_populates="company", lazy="select")
    bank_accounts    = relationship("BankAccount", back_populates="company", lazy="select")
    uploaded_files   = relationship("UploadedFile", back_populates="company", lazy="select")
    ledgers          = relationship("Ledger", back_populates="company", lazy="select")
    ledger_mappings  = relationship("LedgerMapping", back_populates="company", lazy="select")
    vouchers         = relationship("Voucher", back_populates="company", lazy="select")


class TallyConnection(Base):
    __tablename__ = "tally_connections"

    id           = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id   = Column(String, ForeignKey("companies.id"), nullable=False)
    endpoint     = Column(String, nullable=False)
    adapter_type = Column(String, default="XML")   # XML | JSON
    status       = Column(String, default="DISCONNECTED")
    created_at   = Column(DateTime, server_default=func.now())

    company = relationship("Company", back_populates="tally_connections")


class BankAccount(Base):
    __tablename__ = "bank_accounts"

    id            = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id    = Column(String, ForeignKey("companies.id"), nullable=False)
    bank_name     = Column(String, nullable=False)
    account_alias = Column(String)
    created_at    = Column(DateTime, server_default=func.now())

    company = relationship("Company", back_populates="bank_accounts")
