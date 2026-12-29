"""
Background worker that processes an uploaded document end-to-end:
  1. Parse document → raw rows
  2. Detect bank (if bank statement)
  3. Normalise rows → Transaction dicts
  4. Deduplicate
  5. Apply AI ledger suggestion
  6. Persist to database
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.connection import AsyncSessionLocal
from app.database.models import UploadedFile, ProcessingJob, Transaction
from app.modules.document_parser.parser import DocumentParser
from app.modules.bank_detection.detector import BankDetector, find_account_number
from app.modules.bank_detection.parsers import normalise_row
from app.modules.transaction_engine.normaliser import TransactionNormaliser
from app.modules.transaction_engine.duplicate_detector import DuplicateDetector
from app.ai.classifier import NarrationClassifier, get_parent_group
from app.ai.narration_parser import parse_narration
from sqlalchemy import select

logger = logging.getLogger(__name__)


async def process_document_job(job_id: str, opts: dict) -> None:
    """Entry point called by BackgroundTasks."""
    async with AsyncSessionLocal() as db:
        try:
            await _run(job_id, opts, db)
        except Exception as exc:
            logger.error("Job %s failed: %s", job_id, exc, exc_info=True)
            await _set_job_status(db, job_id, "FAILED", str(exc))


async def _run(job_id: str, opts: dict, db: AsyncSession) -> None:
    await _set_job_status(db, job_id, "RUNNING")

    # Load job + file
    job_result = await db.execute(select(ProcessingJob).where(ProcessingJob.id == job_id))
    job        = job_result.scalar_one_or_none()
    if not job:
        return

    file_result = await db.execute(select(UploadedFile).where(UploadedFile.id == job.file_id))
    file_record = file_result.scalar_one_or_none()
    if not file_record:
        await _set_job_status(db, job_id, "FAILED", "File record not found")
        return

    # 1. Parse document
    parser   = DocumentParser()
    ocr_flag = opts.get("ocr_enabled", False)
    raw_rows = parser.parse(file_record.file_path, file_record.file_type, ocr_enabled=ocr_flag)
    logger.info("Job %s: parsed %d raw rows from %s", job_id, len(raw_rows), file_record.filename)

    # 2. Bank detection (only for bank statements)
    bank_code = "GENERIC"
    if file_record.source_type == "BANK_STATEMENT":
        raw_text  = parser.extract_text(file_record.file_path, file_record.file_type, ocr_enabled=ocr_flag)
        row_text  = " ".join(str(r) for r in raw_rows[:5])
        bank_code = BankDetector().detect(raw_text) if raw_text else "GENERIC"
        if bank_code == "GENERIC":
            bank_code = BankDetector().detect(row_text)
        raw_rows  = [normalise_row(r, bank_code) for r in raw_rows]
        # Persist a friendly bank label + best-effort account number for display & ledgers.
        file_record.bank_name      = BankDetector().display_name(bank_code)
        file_record.account_number = find_account_number(raw_text) or find_account_number(
            " ".join(str(r) for r in raw_rows)
        )

    # 3. Load user-defined mapping rules for this company (highest priority)
    from app.database.models import LedgerMapping, Ledger
    rules_res = await db.execute(
        select(LedgerMapping.narration_pattern, Ledger.ledger_name, LedgerMapping.confidence)
        .join(Ledger, LedgerMapping.ledger_id == Ledger.id)
        .where(LedgerMapping.company_id == file_record.company_id)
    )
    custom_rules = [(r[0], r[1], r[2] or 100) for r in rules_res.all()]

    # 4. Normalise rows & generate simple automated narration + ledger suggestion
    normaliser  = TransactionNormaliser()
    classifier  = NarrationClassifier()
    candidates  = []

    for row in raw_rows:
        normalised = normaliser.normalise(row, file_record.id, file_record.source_type)
        if not normalised:
            continue

        parsed = parse_narration(
            normalised["narration"],
            debit_paise=normalised["debit_paise"],
            credit_paise=normalised["credit_paise"],
        )
        ledger, confidence = classifier.classify(
            normalised["narration"],
            debit_paise=normalised["debit_paise"],
            credit_paise=normalised["credit_paise"],
            custom_rules=custom_rules,
        )
        normalised["suggested_ledger"] = ledger
        normalised["confidence_score"] = confidence
        normalised["narration_cleaned"] = parsed.cleaned

        candidates.append(normalised)

    # 5. Deduplicate
    dedup      = DuplicateDetector()
    new_rows   = await dedup.filter_new(candidates, db)
    logger.info("Job %s: %d new transactions after dedup (skipped %d)", job_id, len(new_rows), len(candidates) - len(new_rows))

    # 6. Persist transactions & ensure auto-selected ledgers exist for this company
    existing_ledgers = {
        r[0]
        for r in (await db.execute(select(Ledger.ledger_name).where(Ledger.company_id == file_record.company_id))).all()
    }
    for data in new_rows:
        tx = Transaction(**data)
        db.add(tx)
        led = data.get("suggested_ledger")
        if led and led not in existing_ledgers:
            db.add(Ledger(company_id=file_record.company_id, ledger_name=led, parent_group=get_parent_group(led)))
            existing_ledgers.add(led)

    file_record.status = "PROCESSED"
    await db.commit()
    await _set_job_status(db, job_id, "DONE")
    logger.info("Job %s complete — %d transactions saved", job_id, len(new_rows))


async def _set_job_status(db: AsyncSession, job_id: str, status: str, error: str | None = None) -> None:
    result = await db.execute(select(ProcessingJob).where(ProcessingJob.id == job_id))
    job    = result.scalar_one_or_none()
    if job:
        job.status        = status
        job.error_message = error
        if status == "FAILED":
            file_res = await db.execute(select(UploadedFile).where(UploadedFile.id == job.file_id))
            file_rec = file_res.scalar_one_or_none()
            if file_rec:
                file_rec.status = "FAILED"
        await db.commit()
