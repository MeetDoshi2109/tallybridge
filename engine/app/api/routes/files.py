"""
POST   /api/v1/files/upload          – upload a document
GET    /api/v1/files                 – list uploaded files
GET    /api/v1/files/sample/{bank}   – load a sample bank statement CSV (hdfc | sbi)
GET    /api/v1/files/{id}            – file details
DELETE /api/v1/files/{id}            – delete file and its transactions
POST   /api/v1/files/{id}/process    – start extraction job (optionally with a password)
GET    /api/v1/jobs/{id}             – job status
"""
import hashlib
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete

from app.api.dependencies import get_db, require_auth
from app.config import settings
from app.database.models import UploadedFile, ProcessingJob, Transaction, Reconciliation
from app.core.exceptions import (
    NotFoundError,
    DuplicateError,
    InvalidPasswordError,
    PasswordRequiredError,
    TallyBridgeError,
)
from app.modules.document_parser.encryption import (
    PROTECTABLE_TYPES,
    decrypt_to_bytes,
    is_encrypted,
)
from app.modules.document_parser.parser import validate_source
from app.workers.document_worker import process_document_job

router = APIRouter(tags=["files"], dependencies=[Depends(require_auth)])

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "sample_bank_statements"

# File status used while a password-protected file is waiting to be unlocked.
PASSWORD_REQUIRED = "PASSWORD_REQUIRED"


def _ok(data, request_id: str = None):
    return {"success": True, "data": data, "error": None, "request_id": request_id or str(uuid.uuid4())}


def _latest_job(db: AsyncSession, file_id: str):
    """Most recent processing job for a file (used for progress reporting)."""
    return (
        select(ProcessingJob)
        .where(ProcessingJob.file_id == file_id)
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
    )


@router.get("/files/sample/{bank}")
async def download_sample_file(bank: str):
    key = bank.lower().strip()
    mapping = {
        "hdfc": SAMPLES_DIR / "hdfc_sample.csv",
        "sbi": SAMPLES_DIR / "sbi_sample.csv",
    }
    path = mapping.get(key)
    if not path or not path.exists():
        raise NotFoundError("SampleFile", bank)
    return FileResponse(path=str(path), filename=path.name, media_type="text/csv")


@router.post("/files/upload")
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    company_id: str = Form(...),
    source_type: str = Form(...),
    bank_ledger: str | None = Form(None),
    account_number: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    file_hash = hashlib.sha256(content).hexdigest()

    # Duplicate file check
    existing = await db.execute(
        select(UploadedFile).where(
            UploadedFile.company_id == company_id,
            UploadedFile.file_hash == file_hash,
        )
    )
    if existing.scalar_one_or_none():
        raise DuplicateError("This file has already been uploaded for this company.")

    # Save to disk
    ext = Path(file.filename).suffix.lower()
    file_type = {".pdf": "PDF", ".xlsx": "XLSX", ".xls": "XLS", ".csv": "CSV"}.get(ext, ext.upper())
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    dest = settings.upload_dir / f"{uuid.uuid4()}{ext}"
    dest.write_bytes(content)

    # Automatic password-protected-file detection, run as part of loading so the
    # UI knows to prompt before any processing is attempted. A damaged file is
    # rejected here too, with a clear message, instead of failing later.
    password_required = False
    if file_type in PROTECTABLE_TYPES:
        try:
            password_required = is_encrypted(dest, file_type)
        except TallyBridgeError:
            dest.unlink(missing_ok=True)
            raise

    record = UploadedFile(
        company_id=company_id,
        filename=file.filename,
        file_type=file_type,
        source_type=source_type,
        file_hash=file_hash,
        file_path=str(dest),
        status=PASSWORD_REQUIRED if password_required else "UPLOADED",
        bank_ledger=(bank_ledger or "").strip() or None,
        account_number=(account_number or "").strip() or None,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    return _ok({
        "file_id": record.id,
        "status": record.status,
        "password_required": password_required,
        "message": (
            "This file is password-protected — enter its password to continue."
            if password_required
            else "File uploaded successfully."
        ),
    })


@router.get("/files")
async def list_files(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    stmt = select(UploadedFile).order_by(UploadedFile.created_at.desc())
    if company_id:
        stmt = stmt.where(UploadedFile.company_id == company_id)
    files = (await db.execute(stmt)).scalars().all()

    out = []
    for f in files:
        tx_count = (
            await db.execute(select(func.count(Transaction.id)).where(Transaction.file_id == f.id))
        ).scalar() or 0
        job = (await db.execute(_latest_job(db, f.id))).scalar_one_or_none()
        out.append({
            "file_id": f.id,
            "company_id": f.company_id,
            "filename": f.filename,
            "file_type": f.file_type,
            "source_type": f.source_type,
            "status": f.status,
            "bank_name": f.bank_name,
            "account_number": f.account_number,
            "bank_ledger": f.bank_ledger,
            "transaction_count": tx_count,
            "progress": job.progress if job else 0,
            "stage": job.current_stage if job else None,
            "error_message": job.error_message if job else None,
            "created_at": str(f.created_at),
        })
    return _ok(out)


@router.get("/files/{file_id}")
async def get_file(file_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(UploadedFile).where(UploadedFile.id == file_id))
    record = result.scalar_one_or_none()
    if not record:
        raise NotFoundError("File", file_id)
    tx_count = (
        await db.execute(select(func.count(Transaction.id)).where(Transaction.file_id == record.id))
    ).scalar() or 0
    job = (await db.execute(_latest_job(db, record.id))).scalar_one_or_none()
    return _ok({
        "file_id": record.id,
        "filename": record.filename,
        "file_type": record.file_type,
        "source_type": record.source_type,
        "status": record.status,
        "bank_name": record.bank_name,
        "account_number": record.account_number,
        "bank_ledger": record.bank_ledger,
        "transaction_count": tx_count,
        "progress": job.progress if job else 0,
        "stage": job.current_stage if job else None,
        "error_message": job.error_message if job else None,
        "created_at": str(record.created_at),
    })


@router.patch("/files/{file_id}/bank")
async def set_file_bank(file_id: str, body: dict, db: AsyncSession = Depends(get_db)):
    """Set the Tally bank ledger (and optional account number) for a statement.

    One bank account applies to a whole uploaded statement, so the choice is
    stored on the file and used whenever that file's vouchers are generated —
    overriding the automatically detected bank.
    """
    result = await db.execute(select(UploadedFile).where(UploadedFile.id == file_id))
    record = result.scalar_one_or_none()
    if not record:
        raise NotFoundError("File", file_id)

    if "bank_ledger" in body:
        record.bank_ledger = (body.get("bank_ledger") or "").strip() or None
    if "account_number" in body:
        record.account_number = (body.get("account_number") or "").strip() or None

    await db.commit()
    await db.refresh(record)
    return _ok({
        "file_id": record.id,
        "bank_name": record.bank_name,
        "account_number": record.account_number,
        "bank_ledger": record.bank_ledger,
    })


@router.delete("/files/{file_id}")
async def delete_file(file_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(UploadedFile).where(UploadedFile.id == file_id))
    record = result.scalar_one_or_none()
    if not record:
        raise NotFoundError("File", file_id)

    tx_ids = [
        row[0]
        for row in (await db.execute(select(Transaction.id).where(Transaction.file_id == file_id))).all()
    ]
    if tx_ids:
        await db.execute(delete(Reconciliation).where(Reconciliation.transaction_id.in_(tx_ids)))
        await db.execute(delete(Transaction).where(Transaction.file_id == file_id))
    await db.execute(delete(ProcessingJob).where(ProcessingJob.file_id == file_id))
    await db.delete(record)
    await db.commit()

    try:
        Path(record.file_path).unlink(missing_ok=True)
    except Exception:
        pass

    return _ok({"deleted": file_id})


@router.post("/files/{file_id}/process")
async def process_file(
    file_id: str,
    background_tasks: BackgroundTasks,
    body: dict | None = None,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(UploadedFile).where(UploadedFile.id == file_id))
    record = result.scalar_one_or_none()
    if not record:
        raise NotFoundError("File", file_id)

    opts = dict(body or {})
    # Never persist or log the password — it is used in-memory below only.
    password = opts.pop("password", None)

    # Pre-import format validation — gives the user immediate, actionable feedback
    # instead of a background job that silently finishes with zero rows.
    validate_source(record.file_path, record.file_type)

    # Password-protected files: verify the password synchronously so the modal can
    # show success/failure right away. On success we keep only the decrypted
    # in-memory buffer and discard the password itself.
    decrypted: bytes | None = None
    if record.file_type.upper() in PROTECTABLE_TYPES and is_encrypted(record.file_path, record.file_type):
        if not password:
            record.status = PASSWORD_REQUIRED
            await db.commit()
            raise PasswordRequiredError()
        try:
            decrypted = decrypt_to_bytes(record.file_path, record.file_type, password)
        except InvalidPasswordError:
            # Roll the file back to "awaiting password" so the user can retry
            # without re-uploading the statement.
            record.status = PASSWORD_REQUIRED
            await db.commit()
            raise
    password = None  # noqa: F841 — drop the reference
    if decrypted is not None:
        opts["decrypted_bytes"] = decrypted

    # If a job for this file is already queued or running, return it instead of
    # starting a second one. Two overlapping jobs race on the same rows and can
    # trip the unique index on transactions.idempotency_key.
    active_job = (
        await db.execute(
            select(ProcessingJob)
            .where(
                ProcessingJob.file_id == file_id,
                ProcessingJob.status.in_(("QUEUED", "RUNNING")),
            )
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if active_job:
        return _ok({"job_id": active_job.id, "status": active_job.status})

    record.status = "PROCESSING"
    job = ProcessingJob(file_id=file_id, job_type="EXTRACT", status="QUEUED", progress=0, current_stage="Queued")
    db.add(job)
    await db.commit()
    await db.refresh(job)

    background_tasks.add_task(process_document_job, job.id, opts)

    return _ok({"job_id": job.id, "status": job.status})


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProcessingJob).where(ProcessingJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise NotFoundError("Job", job_id)
    return _ok({
        "job_id": job.id,
        "status": job.status,
        "progress": job.progress,
        "stage": job.current_stage,
        "error_message": job.error_message,
    })
