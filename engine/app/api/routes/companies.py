"""
GET    /api/v1/companies       – list companies
POST   /api/v1/companies       – create company
PATCH  /api/v1/companies/{id}  – update company
DELETE /api/v1/companies/{id}  – delete company
"""
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.dependencies import get_db, require_auth
from app.database.models import Organisation, Company, Ledger
from app.core.exceptions import NotFoundError

router = APIRouter(tags=["companies"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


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

    org = (await db.execute(select(Organisation).limit(1))).scalar_one_or_none()
    if not org:
        org = Organisation(name="Default Organisation")
        db.add(org)
        await db.flush()

    company = Company(
        organisation_id=org.id,
        company_name=name,
        tally_version=tally_version,
    )
    db.add(company)
    await db.flush()

    # Seed essential default ledgers for the new company
    for ledger_name, parent_group in [
        ("Bank Account", "Bank Accounts"),
        ("Cash", "Cash-in-Hand"),
        ("Bank Charges", "Indirect Expenses"),
        ("Office Expenses", "Indirect Expenses"),
        ("Salary Expense", "Indirect Expenses"),
        ("Rent Expense", "Indirect Expenses"),
        ("Sales Account", "Sales Accounts"),
        ("Suspense Account", "Suspense A/c"),
    ]:
        db.add(Ledger(company_id=company.id, ledger_name=ledger_name, parent_group=parent_group))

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
    await db.delete(company)
    await db.commit()
    return _ok({"deleted": company_id})
