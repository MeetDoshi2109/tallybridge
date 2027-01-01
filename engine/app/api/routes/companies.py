"""
GET    /api/v1/companies       – list companies
POST   /api/v1/companies       – create company
PATCH  /api/v1/companies/{id}  – update company
DELETE /api/v1/companies/{id}  – delete company
"""
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete

from app.api.dependencies import get_db, require_auth
from app.database.models import (
    Organisation, Company, Ledger, LedgerMapping,
    TallyConnection, BankAccount,
    UploadedFile, ProcessingJob, Transaction,
    Voucher, VoucherEntry, ImportLog, Reconciliation,
)
from app.core.exceptions import NotFoundError, ValidationError
from app.database.ledger_utils import get_or_create_ledger

router = APIRouter(tags=["companies"], dependencies=[Depends(require_auth)])

# Essential ledgers seeded for every newly created company.
DEFAULT_LEDGERS = [
    ("Bank Account", "Bank Accounts"),
    ("Cash", "Cash-in-Hand"),
    ("Bank Charges", "Indirect Expenses"),
    ("Office Expenses", "Indirect Expenses"),
    ("Salary Expense", "Indirect Expenses"),
    ("Rent Expense", "Indirect Expenses"),
    ("Sales Account", "Sales Accounts"),
    ("Suspense Account", "Suspense A/c"),
]


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


async def _resolve_org(db: AsyncSession) -> Organisation:
    org = (await db.execute(select(Organisation).limit(1))).scalar_one_or_none()
    if not org:
        org = Organisation(name="Default Organisation")
        db.add(org)
        await db.flush()
    return org


async def ensure_company(db: AsyncSession, name: str, tally_version: str = "PRIME") -> tuple[Company, bool]:
    """Return (company, created). Creates the company (with default ledgers) if it
    does not already exist. Used by the Tally auto-import on successful connect."""
    name = (name or "").strip()
    if not name:
        raise ValidationError("Company name is empty.")
    if tally_version not in ("PRIME", "ERP9"):
        tally_version = "PRIME"

    existing = (
        await db.execute(select(Company).where(func.lower(Company.company_name) == name.lower()))
    ).scalars().first()
    if existing:
        # Keep the stored version in sync with the product we just detected, so a
        # company previously imported as ERP 9 is corrected to PRIME (and vice versa).
        if tally_version and existing.tally_version != tally_version:
            existing.tally_version = tally_version
        return existing, False

    org = await _resolve_org(db)
    company = Company(organisation_id=org.id, company_name=name, tally_version=tally_version)
    db.add(company)
    await db.flush()
    for ledger_name, parent_group in DEFAULT_LEDGERS:
        await get_or_create_ledger(db, company.id, ledger_name, parent_group)
    return company, True


def _company_dict(c: Company) -> dict:
    return {
        "id": c.id,
        "name": c.company_name,
        "company_name": c.company_name,
        "tally_version": c.tally_version or "PRIME",
        "organisation_id": c.organisation_id,
        "created_at": str(c.created_at) if c.created_at else None,
    }


@router.get("/companies")
async def list_companies(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Company).order_by(Company.created_at.asc()))
    rows = result.scalars().all()
    return _ok([_company_dict(c) for c in rows])


@router.post("/companies")
async def create_company(body: dict, db: AsyncSession = Depends(get_db)):
    name = (body.get("name") or body.get("company_name") or "").strip()
    if not name:
        return {"success": False, "data": None, "error": {"code": "INVALID_INPUT", "message": "Company name is required."}, "request_id": str(uuid.uuid4())}

    tally_version = body.get("tally_version", "PRIME")
    if tally_version not in ("PRIME", "ERP9"):
        tally_version = "PRIME"

    org = await _resolve_org(db)

    company = Company(
        organisation_id=org.id,
        company_name=name,
        tally_version=tally_version,
    )
    db.add(company)
    await db.flush()

    # Seed essential default ledgers for the new company
    for ledger_name, parent_group in DEFAULT_LEDGERS:
        await get_or_create_ledger(db, company.id, ledger_name, parent_group)

    await db.commit()
    await db.refresh(company)
    return _ok(_company_dict(company))


@router.patch("/companies/{company_id}")
async def update_company(company_id: str, body: dict, db: AsyncSession = Depends(get_db)):
    company = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()
    if not company:
        raise NotFoundError("Company", company_id)
    if "name" in body or "company_name" in body:
        company.company_name = (body.get("name") or body.get("company_name") or company.company_name).strip()
    if "tally_version" in body and body["tally_version"] in ("PRIME", "ERP9"):
        company.tally_version = body["tally_version"]
    await db.commit()
    await db.refresh(company)
    return _ok(_company_dict(company))


@router.delete("/companies/{company_id}")
async def delete_company(company_id: str, db: AsyncSession = Depends(get_db)):
    company = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()
    if not company:
        raise NotFoundError("Company", company_id)

    # Remove dependent rows first. Their company / foreign keys are NOT NULL, so a
    # plain ORM delete would try to NULL them out and fail. Deletes are ordered so
    # that child rows go before the parents they reference.
    voucher_ids = select(Voucher.id).where(Voucher.company_id == company_id)
    ledger_ids  = select(Ledger.id).where(Ledger.company_id == company_id)
    file_ids    = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
    txn_ids     = select(Transaction.id).where(Transaction.file_id.in_(file_ids))

    await db.execute(delete(Reconciliation).where(Reconciliation.transaction_id.in_(txn_ids)))
    await db.execute(delete(ImportLog).where(ImportLog.voucher_id.in_(voucher_ids)))
    await db.execute(delete(VoucherEntry).where(
        VoucherEntry.voucher_id.in_(voucher_ids) | VoucherEntry.ledger_id.in_(ledger_ids)
    ))
    await db.execute(delete(LedgerMapping).where(LedgerMapping.company_id == company_id))
    await db.execute(delete(Voucher).where(Voucher.company_id == company_id))
    await db.execute(delete(Transaction).where(Transaction.file_id.in_(file_ids)))
    await db.execute(delete(ProcessingJob).where(ProcessingJob.file_id.in_(file_ids)))
    await db.execute(delete(UploadedFile).where(UploadedFile.company_id == company_id))
    await db.execute(delete(Ledger).where(Ledger.company_id == company_id))
    await db.execute(delete(TallyConnection).where(TallyConnection.company_id == company_id))
    await db.execute(delete(BankAccount).where(BankAccount.company_id == company_id))
    await db.execute(delete(Company).where(Company.id == company_id))
    await db.commit()
    return _ok({"deleted": company_id})
