"""
POST /api/v1/reconciliation/run – run reconciliation for a company
GET  /api/v1/reconciliation     – fetch reconciliation results
POST /api/v1/backup             – create backup
"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.dependencies import get_db, require_auth
from app.database.models import Reconciliation, Transaction, Voucher, UploadedFile
from app.modules.reconciliation.engine import ReconciliationEngine

router = APIRouter(tags=["reconciliation"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


@router.post("/reconciliation/run")
async def run_reconciliation(body: dict | None = None, db: AsyncSession = Depends(get_db)):
    company_id = (body or {}).get("company_id")
    engine = ReconciliationEngine(db)
    summary = await engine.run(company_id)
    return _ok(summary)


@router.get("/reconciliation")
async def get_reconciliation(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Reconciliation, Transaction, Voucher)
        .join(Transaction, Reconciliation.transaction_id == Transaction.id)
        .outerjoin(Voucher, Reconciliation.matched_voucher_id == Voucher.id)
        .order_by(Reconciliation.created_at.desc())
        .limit(500)
    )
    if company_id:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        stmt = stmt.where(Transaction.file_id.in_(file_ids_subq))

    rows = (await db.execute(stmt)).unique().all()
    return _ok([
        {
            "id": r.id,
            "transaction_id": r.transaction_id,
            "transaction_date": tx.transaction_date,
            "narration": tx.narration,
            "amount": f"{(tx.debit_paise or tx.credit_paise) / 100:.2f}",
            "direction": "DR" if tx.debit_paise > 0 else "CR",
            "matched_voucher_id": r.matched_voucher_id,
            "voucher_type": v.voucher_type if v else None,
            "voucher_date": v.voucher_date if v else None,
            "status": r.status,
            "created_at": str(r.created_at),
        }
        for r, tx, v in rows
    ])


@router.post("/backup")
async def create_backup():
    import shutil, datetime
    from app.config import settings
    ts = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    db_path = settings.database_url.replace("sqlite:///./", "").replace("sqlite+aiosqlite:///./", "")
    backup_path = f"{db_path}.backup_{ts}"
    try:
        shutil.copy2(db_path, backup_path)
        return _ok({"backup_path": backup_path, "timestamp": ts})
    except Exception as e:
        return {"success": False, "data": None, "error": {"code": "BACKUP_FAILED", "message": str(e)}, "request_id": str(uuid.uuid4())}
