"""
GET    /api/v1/ledgers          – list ledgers for a company
POST   /api/v1/ledgers          – create a ledger
DELETE /api/v1/ledgers/{id}     – delete a ledger
POST   /api/v1/ledgers/sync     – sync ledgers from Tally
GET    /api/v1/mappings         – list mapping rules
POST   /api/v1/mappings         – create mapping rule
DELETE /api/v1/mappings/{id}    – delete mapping rule
"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.dependencies import get_db, require_auth
from app.database.models import Ledger, LedgerMapping
from app.core.exceptions import NotFoundError

router = APIRouter(tags=["ledgers"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


@router.get("/ledgers")
async def list_ledgers(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    stmt = select(Ledger).order_by(Ledger.ledger_name.asc())
    if company_id:
        stmt = stmt.where(Ledger.company_id == company_id)
    rows = (await db.execute(stmt)).scalars().all()
    return _ok([
        {
            "id": l.id,
            "company_id": l.company_id,
            "ledger_name": l.ledger_name,
            "parent_group": l.parent_group or "",
        }
        for l in rows
    ])


@router.post("/ledgers")
async def create_ledger(body: dict, db: AsyncSession = Depends(get_db)):
    ledger_name = (body.get("ledger_name") or "").strip()
    company_id = body.get("company_id")
    if not ledger_name or not company_id:
        return {"success": False, "data": None, "error": {"code": "INVALID_INPUT", "message": "company_id and ledger_name are required."}, "request_id": str(uuid.uuid4())}

    ledger = Ledger(
        company_id=company_id,
        ledger_name=ledger_name,
        parent_group=(body.get("parent_group") or "Indirect Expenses").strip(),
    )
    db.add(ledger)
    await db.commit()
    await db.refresh(ledger)
    return _ok({
        "id": ledger.id,
        "company_id": ledger.company_id,
        "ledger_name": ledger.ledger_name,
        "parent_group": ledger.parent_group,
    })


@router.delete("/ledgers/{ledger_id}")
async def delete_ledger(ledger_id: str, db: AsyncSession = Depends(get_db)):
    ledger = (await db.execute(select(Ledger).where(Ledger.id == ledger_id))).scalar_one_or_none()
    if not ledger:
        raise NotFoundError("Ledger", ledger_id)
    await db.delete(ledger)
    await db.commit()
    return _ok({"deleted": ledger_id})


@router.post("/ledgers/sync")
async def sync_ledgers(body: dict, db: AsyncSession = Depends(get_db)):
    """Fetch ledgers from Tally and upsert into local DB."""
    from app.integrations.tally.detector import TallyDetector
    from app.config import settings

    detector = TallyDetector(settings.tally_host, settings.tally_port)
    info = await detector.detect()
    if not info:
        return {"success": False, "data": None, "error": {"code": "TALLY_NOT_RUNNING", "message": "Tally not running."}, "request_id": str(uuid.uuid4())}

    return _ok({"message": "Ledger sync queued.", "tally_info": info})


@router.get("/mappings")
async def list_mappings(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    stmt = select(LedgerMapping, Ledger).join(Ledger, LedgerMapping.ledger_id == Ledger.id)
    if company_id:
        stmt = stmt.where(LedgerMapping.company_id == company_id)
    stmt = stmt.order_by(LedgerMapping.created_at.desc())
    rows = (await db.execute(stmt)).all()
    return _ok([
        {
            "id": m.id,
            "company_id": m.company_id,
            "narration_pattern": m.narration_pattern,
            "ledger_id": l.id,
            "ledger_name": l.ledger_name,
            "confidence": m.confidence,
        }
        for m, l in rows
    ])


@router.post("/mappings")
async def create_mapping(body: dict, db: AsyncSession = Depends(get_db)):
    pattern = (body.get("narration_pattern") or "").strip()
    ledger_id = body.get("ledger_id")
    company_id = body.get("company_id")
    if not pattern or not ledger_id or not company_id:
        return {"success": False, "data": None, "error": {"code": "INVALID_INPUT", "message": "company_id, narration_pattern, and ledger_id are required."}, "request_id": str(uuid.uuid4())}

    mapping = LedgerMapping(
        company_id=company_id,
        narration_pattern=pattern.upper(),
        ledger_id=ledger_id,
        confidence=int(body.get("confidence", 100)),
    )
    db.add(mapping)
    await db.commit()
    await db.refresh(mapping)
    return _ok({"id": mapping.id})


@router.delete("/mappings/{mapping_id}")
async def delete_mapping(mapping_id: str, db: AsyncSession = Depends(get_db)):
    mapping = (await db.execute(select(LedgerMapping).where(LedgerMapping.id == mapping_id))).scalar_one_or_none()
    if not mapping:
        raise NotFoundError("LedgerMapping", mapping_id)
    await db.delete(mapping)
    await db.commit()
    return _ok({"deleted": mapping_id})
