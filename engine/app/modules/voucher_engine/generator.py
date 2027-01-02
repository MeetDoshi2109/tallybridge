"""
Voucher generation engine.
Converts a normalised Transaction into a balanced double-entry Voucher.
A voucher MUST balance: total debit == total credit before export.
"""
import uuid
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database.models import Voucher, VoucherEntry, Ledger, Transaction, UploadedFile
from app.database.ledger_utils import get_or_create_ledger
from app.modules.voucher_engine.type_detector import detect_voucher_type
from app.modules.bank_detection.detector import format_bank_ledger

logger = logging.getLogger(__name__)


class VoucherGenerator:

    async def from_transaction(
        self,
        tx: Transaction,
        company_id: str,
        db: AsyncSession,
    ) -> Voucher | None:
        """
        Build a double-entry voucher from a single transaction.
        Uses the transaction's approved_ledger (or suggested_ledger as fallback).
        """
        ledger_name = tx.approved_ledger or tx.suggested_ledger or "Suspense Account"

        # Resolve the bank/cash ledger for this voucher. Prefer the bank name +
        # account number detected from the source statement; otherwise fall back
        # to the company's existing bank ledger, then to a generic name.
        bank_ledger = await self._resolve_bank_ledger(tx, company_id, db)
        if not bank_ledger:
            bank_ledger = "Bank Account"   # fallback name

        amount_paise = tx.debit_paise if tx.debit_paise > 0 else tx.credit_paise
        voucher_type = detect_voucher_type(tx)

        # Build idempotency key
        idem_key = f"vchr|{tx.idempotency_key}"

        voucher = Voucher(
            company_id       = company_id,
            file_id          = tx.file_id,
            voucher_type     = voucher_type,
            voucher_date     = tx.transaction_date,
            narration        = tx.narration_cleaned or tx.narration,
            source_type      = tx.source_type,
            voucher_reference= tx.reference_number,
            approval_status  = "PENDING",
            import_status    = "PENDING",
            idempotency_key  = idem_key,
            confidence_score = tx.confidence_score,
        )
        db.add(voucher)
        await db.flush()   # get voucher.id before adding entries

        # Debit entry
        debit_ledger  = ledger_name  if tx.debit_paise  > 0 else bank_ledger
        credit_ledger = bank_ledger  if tx.debit_paise  > 0 else ledger_name

        entry_dr = VoucherEntry(
            voucher_id   = voucher.id,
            ledger_id    = await self._get_or_create_ledger_id(
                debit_ledger, company_id, db,
                default_group=None if tx.debit_paise > 0 else "Bank Accounts",
            ),
            ledger_name  = debit_ledger,
            debit_paise  = amount_paise,
            credit_paise = 0,
        )
        entry_cr = VoucherEntry(
            voucher_id   = voucher.id,
            ledger_id    = await self._get_or_create_ledger_id(
                credit_ledger, company_id, db,
                default_group="Bank Accounts" if tx.debit_paise > 0 else None,
            ),
            ledger_name  = credit_ledger,
            debit_paise  = 0,
            credit_paise = amount_paise,
        )
        db.add(entry_dr)
        db.add(entry_cr)

        # Validate balance before returning
        if not self._is_balanced(entry_dr, entry_cr):
            logger.error("Voucher %s is unbalanced — discarding", voucher.id)
            return None

        return voucher

    def _is_balanced(self, *entries) -> bool:
        total_debit  = sum(e.debit_paise  for e in entries)
        total_credit = sum(e.credit_paise for e in entries)
        return total_debit == total_credit

    async def _resolve_bank_ledger(
        self, tx: Transaction, company_id: str, db: AsyncSession
    ) -> str | None:
        """Bank-side ledger label for the voucher.

        Priority:
          1. The exact Tally bank ledger the user selected for the statement
             (stored on the file as ``bank_ledger``) — used verbatim.
          2. Bank name + account number detected from the source statement
             (e.g. "HDFC Bank A/c 123456").
          3. Any existing bank ledger already defined for the company.
        """
        if tx.file_id:
            file_result = await db.execute(
                select(
                    UploadedFile.bank_name,
                    UploadedFile.account_number,
                    UploadedFile.bank_ledger,
                ).where(UploadedFile.id == tx.file_id)
            )
            row = file_result.one_or_none()
            if row:
                if row[2]:
                    return row[2]
                label = format_bank_ledger(row[0], row[1])
                if label:
                    return label
        return await self._get_bank_ledger(company_id, db)

    async def _get_bank_ledger(self, company_id: str, db: AsyncSession) -> str | None:
        result = await db.execute(
            select(Ledger).where(
                Ledger.company_id == company_id,
                Ledger.parent_group.in_(["Bank Accounts", "Bank OD Account"]),
            ).limit(1)
        )
        ledger = result.scalar_one_or_none()
        return ledger.ledger_name if ledger else None

    async def _get_or_create_ledger_id(
        self,
        ledger_name: str,
        company_id: str,
        db: AsyncSession,
        default_group: str | None = None,
    ) -> str:
        # Route through the shared helper: returns one row even if the company
        # historically held duplicates, and never overwrites an existing
        # ledger's parent_group (e.g. Bank OD Account stays Bank OD Account).
        from app.database.ledger_utils import find_ledger_by_name
        existing = await find_ledger_by_name(db, company_id, ledger_name)
        if existing is not None:
            return existing.id
        ledger = await get_or_create_ledger(db, company_id, ledger_name, parent_group=default_group)
        return ledger.id
