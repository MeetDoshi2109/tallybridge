import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.config import settings
from app.api.dependencies import get_db
from app.core.build_info import load_build_info
from app.core.updater import check_for_update
from app.database.models import UploadedFile, Transaction, Voucher, Ledger, LedgerMapping

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    files_stmt = select(func.count(UploadedFile.id))
    tx_stmt = select(func.count(Transaction.id))
    tx_debit_stmt = select(func.coalesce(func.sum(Transaction.debit_paise), 0))
    tx_credit_stmt = select(func.coalesce(func.sum(Transaction.credit_paise), 0))
    tx_pending_stmt = select(func.count(Transaction.id)).where(Transaction.approval_status == "PENDING")
    tx_approved_stmt = select(func.count(Transaction.id)).where(Transaction.approval_status == "APPROVED")
    tx_rejected_stmt = select(func.count(Transaction.id)).where(Transaction.approval_status == "REJECTED")

    v_pending_stmt = select(func.count(Voucher.id)).where(Voucher.approval_status == "PENDING")
    v_approved_stmt = select(func.count(Voucher.id)).where(Voucher.approval_status == "APPROVED")
    v_imported_stmt = select(func.count(Voucher.id)).where(Voucher.import_status == "IMPORTED")
    ledgers_stmt = select(func.count(Ledger.id))
    rules_stmt = select(func.count(LedgerMapping.id))

    if company_id:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        files_stmt = files_stmt.where(UploadedFile.company_id == company_id)
        tx_stmt = tx_stmt.where(Transaction.file_id.in_(file_ids_subq))
        tx_debit_stmt = tx_debit_stmt.where(Transaction.file_id.in_(file_ids_subq))
        tx_credit_stmt = tx_credit_stmt.where(Transaction.file_id.in_(file_ids_subq))
        tx_pending_stmt = tx_pending_stmt.where(Transaction.file_id.in_(file_ids_subq))
        tx_approved_stmt = tx_approved_stmt.where(Transaction.file_id.in_(file_ids_subq))
        tx_rejected_stmt = tx_rejected_stmt.where(Transaction.file_id.in_(file_ids_subq))
        v_pending_stmt = v_pending_stmt.where(Voucher.company_id == company_id)
        v_approved_stmt = v_approved_stmt.where(Voucher.company_id == company_id)
        v_imported_stmt = v_imported_stmt.where(Voucher.company_id == company_id)
        ledgers_stmt = ledgers_stmt.where(Ledger.company_id == company_id)
        rules_stmt = rules_stmt.where(LedgerMapping.company_id == company_id)

    stats = {
        "total_files": (await db.execute(files_stmt)).scalar() or 0,
        "total_transactions": (await db.execute(tx_stmt)).scalar() or 0,
        "pending_transactions": (await db.execute(tx_pending_stmt)).scalar() or 0,
        "approved_transactions": (await db.execute(tx_approved_stmt)).scalar() or 0,
        "rejected_transactions": (await db.execute(tx_rejected_stmt)).scalar() or 0,
        "total_debit_paise": int((await db.execute(tx_debit_stmt)).scalar() or 0),
        "total_credit_paise": int((await db.execute(tx_credit_stmt)).scalar() or 0),
        "pending_vouchers": (await db.execute(v_pending_stmt)).scalar() or 0,
        "approved_vouchers": (await db.execute(v_approved_stmt)).scalar() or 0,
        "imported_vouchers": (await db.execute(v_imported_stmt)).scalar() or 0,
        "total_ledgers": (await db.execute(ledgers_stmt)).scalar() or 0,
        "total_rules": (await db.execute(rules_stmt)).scalar() or 0,
    }

    build = load_build_info()

    return {
        "success": True,
        "data": {
            "status": "ok",
            "version": build["version"],
            "build": build,
            "port": settings.engine_port,
            "stats": stats,
        },
        "error": None,
        "request_id": str(uuid.uuid4()),
    }


@router.get("/updates/check")
async def updates_check():
    """Compare the installed build with the latest commit on GitHub."""
    return {
        "success": True,
        "data": await check_for_update(),
        "error": None,
        "request_id": str(uuid.uuid4()),
    }
