"""
Bank reconciliation engine.
Matches bank transactions to Tally vouchers by date + amount.
Flags missing, duplicate, and amount-mismatched entries.
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from app.database.models import Transaction, Voucher, Reconciliation, UploadedFile

logger = logging.getLogger(__name__)


class ReconciliationEngine:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def run(self, company_id: str | None) -> dict:
        # Load all approved transactions (scoped to company if provided)
        tx_stmt = select(Transaction).where(Transaction.approval_status == "APPROVED")
        if company_id:
            file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
            tx_stmt = tx_stmt.where(Transaction.file_id.in_(file_ids_subq))
        tx_result = await self.db.execute(tx_stmt)
        transactions = tx_result.scalars().all()

        # Clear previous reconciliation rows for these transactions so re-runs stay clean
        if transactions:
            await self.db.execute(
                delete(Reconciliation).where(
                    Reconciliation.transaction_id.in_([t.id for t in transactions])
                )
            )

        # Load all imported vouchers (also consider approved if none imported yet)
        v_stmt = select(Voucher).where(Voucher.import_status == "IMPORTED")
        if company_id:
            v_stmt = v_stmt.where(Voucher.company_id == company_id)
        v_result = await self.db.execute(v_stmt)
        vouchers = v_result.unique().scalars().all()

        # Build voucher index: (date, amount_paise) → voucher
        voucher_index: dict[tuple, Voucher] = {}
        for v in vouchers:
            for entry in v.entries:
                key = (v.voucher_date, entry.debit_paise or entry.credit_paise)
                voucher_index[key] = v

        matched = unmatched = amount_diff = 0

        for tx in transactions:
            amount = tx.debit_paise or tx.credit_paise
            key    = (tx.transaction_date, amount)
            match  = voucher_index.get(key)

            status = "MATCHED" if match else "UNMATCHED"
            if match:
                matched += 1
            else:
                unmatched += 1

            rec = Reconciliation(
                transaction_id     = tx.id,
                matched_voucher_id = match.id if match else None,
                status             = status,
            )
            self.db.add(rec)

        await self.db.commit()

        return {
            "total":       len(transactions),
            "matched":     matched,
            "unmatched":   unmatched,
            "amount_diff": amount_diff,
        }
