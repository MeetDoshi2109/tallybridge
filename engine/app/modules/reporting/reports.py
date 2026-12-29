"""
Reporting engine — generates summary reports for the UI.
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database.models import Transaction, Voucher, ImportLog, Reconciliation, UploadedFile

logger = logging.getLogger(__name__)


class ReportingEngine:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def import_summary(self, company_id: str) -> dict:
        total_files = await self.db.scalar(
            select(func.count(UploadedFile.id)).where(UploadedFile.company_id == company_id)
        )
        total_tx = await self.db.scalar(
            select(func.count(Transaction.id))
        )
        pending_vouchers = await self.db.scalar(
            select(func.count(Voucher.id)).where(
                Voucher.company_id == company_id,
                Voucher.approval_status == "PENDING"
            )
        )
        imported_vouchers = await self.db.scalar(
            select(func.count(Voucher.id)).where(
                Voucher.company_id == company_id,
                Voucher.import_status == "IMPORTED"
            )
        )
        return {
            "total_files":       total_files or 0,
            "total_transactions": total_tx or 0,
            "pending_vouchers":  pending_vouchers or 0,
            "imported_vouchers": imported_vouchers or 0,
        }

    async def failed_imports(self, company_id: str) -> list[dict]:
        result = await self.db.execute(
            select(Voucher, ImportLog)
            .join(ImportLog, ImportLog.voucher_id == Voucher.id)
            .where(Voucher.company_id == company_id, Voucher.import_status == "FAILED")
        )
        return [
            {"voucher_id": v.id, "voucher_date": v.voucher_date,
             "tally_response": il.tally_response}
            for v, il in result.all()
        ]

    async def unmapped_transactions(self) -> list[dict]:
        result = await self.db.execute(
            select(Transaction).where(
                Transaction.suggested_ledger.is_(None),
                Transaction.approval_status == "PENDING"
            )
        )
        rows = result.scalars().all()
        return [{"transaction_id": t.id, "narration": t.narration,
                 "transaction_date": t.transaction_date} for t in rows]
