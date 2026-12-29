"""
POST   /api/v1/vouchers/generate      – generate vouchers from transactions
POST   /api/v1/vouchers/bulk-approve  – approve multiple vouchers
GET    /api/v1/vouchers               – list vouchers
PATCH  /api/v1/vouchers/{id}          – edit voucher
DELETE /api/v1/vouchers/{id}          – delete voucher
POST   /api/v1/vouchers/{id}/approve  – approve voucher
POST   /api/v1/vouchers/{id}/reject   – reject voucher
"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete

from app.api.dependencies import get_db, require_auth
from app.database.models import Voucher, VoucherEntry, Transaction, ImportLog, Reconciliation
from app.core.exceptions import NotFoundError
from app.modules.voucher_engine.generator import VoucherGenerator

router = APIRouter(tags=["vouchers"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


def _voucher_dict(v: Voucher) -> dict:
    total_dr = sum(e.debit_paise for e in v.entries)
    total_cr = sum(e.credit_paise for e in v.entries)
    return {
        "voucher_id":      v.id,
        "company_id":      v.company_id,
        "voucher_type":    v.voucher_type,
        "voucher_date":    v.voucher_date,
        "narration":       v.narration,
        "approval_status": v.approval_status,
        "import_status":   v.import_status,
        "import_batch_id": v.import_batch_id,
        "confidence_score": v.confidence_score,
        "is_balanced":     total_dr == total_cr,
        "total_amount":    f"{total_dr / 100:.2f}",
        "entries": [
            {
                "ledger": e.ledger_name,
                "debit":  f"{e.debit_paise / 100:.2f}",
                "credit": f"{e.credit_paise / 100:.2f}",
            }
            for e in v.entries
        ],
    }


@router.post("/vouchers/generate")
async def generate_vouchers(body: dict, db: AsyncSession = Depends(get_db)):
    company_id      = body["company_id"]
    transaction_ids = body.get("transaction_ids", [])

    if not transaction_ids:
        return _ok({"generated_count": 0, "pending_approval": 0, "skipped_count": 0, "failed_count": 0})

    result = await db.execute(
        select(Transaction).where(Transaction.id.in_(transaction_ids))
    )
    transactions = result.scalars().all()

    generator = VoucherGenerator()
    generated = skipped = failed = 0
    for tx in transactions:
        idem_key = f"vchr|{tx.idempotency_key}"
        existing = (
            await db.execute(select(Voucher.id).where(Voucher.idempotency_key == idem_key))
        ).scalar_one_or_none()
        if existing:
            skipped += 1
            continue
        try:
            async with db.begin_nested():
                voucher = await generator.from_transaction(tx, company_id, db)
                if voucher:
                    generated += 1
                else:
                    skipped += 1
        except Exception:
            failed += 1

    await db.commit()
    return _ok({
        "generated_count": generated,
        "pending_approval": generated,
        "skipped_count": skipped,
        "failed_count": failed,
    })


@router.post("/vouchers/bulk-approve")
async def bulk_approve_vouchers(body: dict, db: AsyncSession = Depends(get_db)):
    ids = body.get("voucher_ids", [])
    if ids:
        await db.execute(
            update(Voucher)
            .where(Voucher.id.in_(ids))
            .values(approval_status="APPROVED")
        )
        await db.commit()
    return _ok({"updated": len(ids), "approval_status": "APPROVED"})


@router.get("/vouchers")
async def list_vouchers(
    company_id: str | None = None,
    approval_status: str | None = None,
    import_status: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Voucher)
    if company_id:
        stmt = stmt.where(Voucher.company_id == company_id)
    if approval_status:
        stmt = stmt.where(Voucher.approval_status == approval_status)
    if import_status:
        stmt = stmt.where(Voucher.import_status == import_status)
    stmt = stmt.order_by(Voucher.voucher_date.desc())
    result = await db.execute(stmt)
    rows = result.unique().scalars().all()
    return _ok([_voucher_dict(v) for v in rows])


@router.patch("/vouchers/{voucher_id}")
async def update_voucher(voucher_id: str, body: dict, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result.unique().scalar_one_or_none()
    if not v:
        raise NotFoundError("Voucher", voucher_id)
    for key in ("voucher_type", "voucher_date", "narration", "approval_status"):
        if key in body:
            setattr(v, key, body[key])
    await db.commit()
    result2 = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result2.unique().scalar_one()
    return _ok(_voucher_dict(v))


@router.delete("/vouchers/{voucher_id}")
async def delete_voucher(voucher_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result.unique().scalar_one_or_none()
    if not v:
        raise NotFoundError("Voucher", voucher_id)
    await db.execute(delete(ImportLog).where(ImportLog.voucher_id == voucher_id))
    await db.execute(update(Reconciliation).where(Reconciliation.matched_voucher_id == voucher_id).values(matched_voucher_id=None, status="UNMATCHED"))
    await db.delete(v)
    await db.commit()
    return _ok({"deleted": voucher_id})


@router.post("/vouchers/{voucher_id}/approve")
async def approve_voucher(voucher_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result.unique().scalar_one_or_none()
    if not v:
        raise NotFoundError("Voucher", voucher_id)
    v.approval_status = "APPROVED"
    await db.commit()
    return _ok({"voucher_id": voucher_id, "approval_status": "APPROVED"})


@router.post("/vouchers/{voucher_id}/reject")
async def reject_voucher(voucher_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result.unique().scalar_one_or_none()
    if not v:
        raise NotFoundError("Voucher", voucher_id)
    v.approval_status = "REJECTED"
    await db.commit()
    return _ok({"voucher_id": voucher_id, "approval_status": "REJECTED"})
