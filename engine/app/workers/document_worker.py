"""
Background worker that processes an uploaded document end-to-end:
  0. Pre-import validation + password-protected-file handling
  1. Parse document → raw rows
  2. Detect bank (if bank statement)
  3. Normalise rows → Transaction dicts
  4. Deduplicate (against the DB *and* within the batch)
  5. Apply AI ledger suggestion
  6. Persist to database

Failure handling: every failure path rolls the session back and finalises BOTH
the job and the file record, so a file can never be left stuck in PROCESSING
(which previously looked like an infinite spinner in the UI).
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.database.connection import AsyncSessionLocal
from app.database.models import UploadedFile, ProcessingJob, Transaction, Ledger, LedgerMapping
from app.database.ledger_utils import get_or_create_ledger
from app.modules.document_parser.parser import DocumentParser, validate_source
from app.modules.document_parser.encryption import (
    PROTECTABLE_TYPES,
    decrypt_to_bytes,
    is_encrypted,
)
from app.modules.bank_detection.detector import BankDetector, find_account_number
from app.modules.bank_detection.parsers import normalise_row
from app.modules.transaction_engine.normaliser import TransactionNormaliser
from app.modules.transaction_engine.duplicate_detector import DuplicateDetector
from app.ai.classifier import NarrationClassifier, get_parent_group
from app.ai.narration_parser import parse_narration
from app.core.exceptions import (
    InvalidPasswordError,
    PasswordRequiredError,
    ValidationError,
)

logger = logging.getLogger(__name__)

# Statuses a file can be left in when a job fails.
_FAILED_STATUS = "FAILED"
_REQUIRES_PASSWORD_STATUS = "PASSWORD_REQUIRED"


async def process_document_job(job_id: str, opts: dict) -> None:
    """Entry point called by BackgroundTasks.

    `opts` may carry an in-memory ``decrypted_bytes`` buffer (from the unlock
    step) or a transient ``password``. Neither is ever written to the database,
    the disk, or the logs — they live only for the duration of this call.
    """
    async with AsyncSessionLocal() as db:
        try:
            await _run(job_id, opts, db)
        except Exception as exc:
            logger.error("Job %s failed: %s", job_id, exc, exc_info=True)
            await _fail_job(db, job_id, exc)


async def _run(job_id: str, opts: dict, db: AsyncSession) -> None:
    await _set_job_status(db, job_id, "RUNNING", progress=3, stage="Starting")

    # Load job + file
    job_result = await db.execute(select(ProcessingJob).where(ProcessingJob.id == job_id))
    job = job_result.scalar_one_or_none()
    if not job:
        logger.warning("Job %s disappeared before it started", job_id)
        return

    file_result = await db.execute(select(UploadedFile).where(UploadedFile.id == job.file_id))
    file_record = file_result.scalar_one_or_none()
    if not file_record:
        raise ValidationError("The uploaded file record could not be found. Please upload it again.")

    file_path = file_record.file_path
    file_type = file_record.file_type

    # 0a. Pull the transient secret material. Never persisted or logged.
    decrypted: bytes | None = opts.pop("decrypted_bytes", None)
    password: str | None = opts.pop("password", None)

    await _set_job_status(db, job_id, "RUNNING", progress=8, stage="Validating file")

    # 0b. Pre-import format validation (exists, non-empty, right family).
    validate_source(file_path, file_type, data=decrypted)

    # 0c. Password-protected file handling.
    if file_type.upper() in PROTECTABLE_TYPES and decrypted is None:
        if is_encrypted(file_path, file_type):
            if not password:
                raise PasswordRequiredError()
            await _set_job_status(db, job_id, "RUNNING", progress=12, stage="Decrypting")
            # Decrypted plaintext stays in memory only; never written to disk.
            decrypted = decrypt_to_bytes(file_path, file_type, password)
        password = None  # drop the reference as soon as we no longer need it

    # 1. Parse document
    parser = DocumentParser()
    ocr_flag = bool(opts.get("ocr_enabled", False))
    await _set_job_status(db, job_id, "RUNNING", progress=20, stage="Reading document")
    raw_rows = parser.parse(file_path, file_type, ocr_enabled=ocr_flag, data=decrypted)
    logger.info("Job %s: parsed %d raw rows from %s", job_id, len(raw_rows), file_record.filename)

    if not raw_rows:
        raise ValidationError(
            "No transactions could be read from this file. It may be a scanned image "
            "(try enabling OCR), password-protected, or not a bank statement. "
            "Please check the file and upload a supported PDF, XLS or XLSX export."
        )

    # 2. Bank detection (only for bank statements)
    bank_code = "GENERIC"
    if file_record.source_type == "BANK_STATEMENT":
        await _set_job_status(db, job_id, "RUNNING", progress=32, stage="Detecting bank")
        raw_text = parser.extract_text(
            file_path, file_type, ocr_enabled=ocr_flag, data=decrypted
        )
        row_text = " ".join(str(r) for r in raw_rows[:5])
        detector = BankDetector()
        bank_code = detector.detect(raw_text, filename=file_record.filename) if raw_text else "GENERIC"
        if bank_code == "GENERIC":
            bank_code = detector.detect(row_text, filename=file_record.filename)
        raw_rows = [normalise_row(r, bank_code) for r in raw_rows]
        # Persist a friendly bank label + best-effort account number for display & ledgers.
        file_record.bank_name = detector.display_name(bank_code)
        file_record.account_number = find_account_number(raw_text) or find_account_number(
            " ".join(str(r) for r in raw_rows)
        )

    # 3. Load user-defined mapping rules for this company (highest priority)
    rules_res = await db.execute(
        select(LedgerMapping.narration_pattern, Ledger.ledger_name, LedgerMapping.confidence)
        .join(Ledger, LedgerMapping.ledger_id == Ledger.id)
        .where(LedgerMapping.company_id == file_record.company_id)
    )
    custom_rules = [(r[0], r[1], r[2] or 100) for r in rules_res.all()]

    # 4. Normalise rows & generate simple automated narration + ledger suggestion
    await _set_job_status(db, job_id, "RUNNING", progress=48, stage="Normalising transactions")
    normaliser = TransactionNormaliser()
    classifier = NarrationClassifier()
    candidates = []

    for row in raw_rows:
        normalised = normaliser.normalise(row, file_record.id, file_record.source_type)
        if not normalised:
            continue

        parsed = parse_narration(
            normalised["narration"],
            debit_paise=normalised["debit_paise"],
            credit_paise=normalised["credit_paise"],
            reference_number=normalised.get("reference_number"),
        )
        ledger, confidence = classifier.classify(
            normalised["narration"],
            debit_paise=normalised["debit_paise"],
            credit_paise=normalised["credit_paise"],
            custom_rules=custom_rules,
            cleaned=parsed.cleaned,
        )
        normalised["suggested_ledger"] = ledger
        normalised["confidence_score"] = confidence
        normalised["narration_cleaned"] = parsed.cleaned

        candidates.append(normalised)

    if not candidates:
        raise ValidationError(
            "The file was read but no valid transactions could be understood from it. "
            "Check that the statement has date, description and amount columns."
        )

    # 5. Deduplicate (against the DB and within this batch)
    await _set_job_status(db, job_id, "RUNNING", progress=68, stage="Checking duplicates")
    dedup = DuplicateDetector()
    new_rows = await dedup.filter_new(candidates, db)
    logger.info(
        "Job %s: %d new transactions after dedup (skipped %d)",
        job_id, len(new_rows), len(candidates) - len(new_rows),
    )

    # 6. Persist transactions & ensure auto-selected ledgers exist for this company
    await _set_job_status(db, job_id, "RUNNING", progress=85, stage="Saving transactions")
    existing_ledgers = {
        (r[0] or "").strip().lower()
        for r in (await db.execute(select(Ledger.ledger_name).where(Ledger.company_id == file_record.company_id))).all()
    }
    saved = 0
    for data in new_rows:
        # Insert idempotently: a row that slipped past dedup (for example a
        # previous job for the same file that committed a moment ago) is simply
        # skipped here instead of aborting the whole import with a UNIQUE
        # constraint error on transactions.idempotency_key.
        result = await db.execute(
            sqlite_insert(Transaction)
            .values(**data)
            .on_conflict_do_nothing(index_elements=["idempotency_key"])
        )
        saved += result.rowcount or 0
        led = (data.get("suggested_ledger") or "").strip()
        if led and led.lower() not in existing_ledgers:
            # Go through the shared helper so a name that a concurrent import
            # just inserted is reused instead of raising a UNIQUE violation.
            await get_or_create_ledger(db, file_record.company_id, led, get_parent_group(led))
            existing_ledgers.add(led.lower())

    file_record.status = "PROCESSED"
    await db.commit()
    await _set_job_status(db, job_id, "DONE", progress=100, stage="Complete")
    logger.info("Job %s complete — %d transactions saved", job_id, saved)


async def _set_job_status(
    db: AsyncSession,
    job_id: str,
    status: str,
    error: str | None = None,
    progress: int | None = None,
    stage: str | None = None,
) -> None:
    """Persist job progress. Rolls back on failure so the session stays usable."""
    try:
        result = await db.execute(select(ProcessingJob).where(ProcessingJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            return
        job.status = status
        if error is not None:
            job.error_message = error
        if progress is not None:
            job.progress = progress
        if stage is not None:
            job.current_stage = stage
        if status == "FAILED":
            file_res = await db.execute(select(UploadedFile).where(UploadedFile.id == job.file_id))
            file_rec = file_res.scalar_one_or_none()
            if file_rec:
                file_rec.status = _FAILED_STATUS
        await db.commit()
    except Exception:
        logger.error("Could not persist status %s for job %s", status, job_id, exc_info=True)
        await _safe_rollback(db)


async def _fail_job(db: AsyncSession, job_id: str, exc: Exception) -> None:
    """Finalise a failed job: roll back pending work, then record a clear,
    user-facing reason and move the file out of PROCESSING."""
    await _safe_rollback(db)

    # A missing/incorrect password is not a hard failure — the file stays put so
    # the user can retry with the right password without re-uploading it.
    if isinstance(exc, (PasswordRequiredError, InvalidPasswordError)):
        file_status = _REQUIRES_PASSWORD_STATUS
    else:
        file_status = _FAILED_STATUS

    message = getattr(exc, "message", None) or str(exc) or "The import could not be completed."

    try:
        job_res = await db.execute(select(ProcessingJob).where(ProcessingJob.id == job_id))
        job = job_res.scalar_one_or_none()
        if job:
            job.status = "FAILED"
            job.error_message = message
            job.current_stage = "Failed"
            file_res = await db.execute(select(UploadedFile).where(UploadedFile.id == job.file_id))
            file_rec = file_res.scalar_one_or_none()
            if file_rec:
                file_rec.status = file_status
        await db.commit()
    except Exception:
        logger.error("Could not record failure for job %s", job_id, exc_info=True)
        await _safe_rollback(db)


async def _safe_rollback(db: AsyncSession) -> None:
    try:
        await db.rollback()
    except Exception:
        logger.error("Rollback failed", exc_info=True)
