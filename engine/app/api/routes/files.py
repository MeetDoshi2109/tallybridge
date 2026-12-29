"""
POST   /api/v1/files/upload          – upload a document
GET    /api/v1/files                 – list uploaded files
GET    /api/v1/files/sample/{bank}   – load a sample bank statement CSV (hdfc | sbi)
GET    /api/v1/files/{id}            – file details
DELETE /api/v1/files/{id}            – delete file and its transactions
POST   /api/v1/files/{id}/process    – start extraction job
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
from app.core.exceptions import NotFoundError, DuplicateError
from app.workers.document_worker import process_document_job

router = APIRouter(tags=["files"], dependencies=[Depends(require_auth)])

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "sample_bank_statements"


def _ok(data, request_id: str = None):
    return {"success": True, "data": data, "error": None, "request_id": request_id or str(uuid.uuid4())}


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

    record = UploadedFile(
        company_id=company_id,
        filename=file.filename,
        file_type=file_type,
        source_type=source_type,
        file_hash=file_hash,
        file_path=str(dest),
        status="UPLOADED",
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    return _ok({"file_id": record.id, "status": record.status, "message": "File uploaded successfully."})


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
        out.append({
            "file_id": f.id,
            "company_id": f.company_id,
            "filename": f.filename,
            "file_type": f.file_type,
            "source_type": f.source_type,
            "status": f.status,
            "bank_name": f.bank_name,
            "account_number": f.account_number,
            "transaction_count": tx_count,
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
    return _ok({
        "file_id": record.id,
        "filename": record.filename,
        "file_type": record.file_type,
        "source_type": record.source_type,
        "status": record.status,
        "bank_name": record.bank_name,
        "account_number": record.account_number,
        "transaction_count": tx_count,
        "created_at": str(record.created_at),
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

    record.status = "PROCESSING"
    job = ProcessingJob(file_id=file_id, job_type="EXTRACT", status="QUEUED")
    db.add(job)
    await db.commit()
    await db.refresh(job)

    opts = body or {}
    background_tasks.add_task(process_document_job, job.id, opts)

    return _ok({"job_id": job.id, "status": job.status})


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProcessingJob).where(ProcessingJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise NotFoundError("Job", job_id)
    return _ok({"job_id": job.id, "status": job.status, "error_message": job.error_message})
