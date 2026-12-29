"""Encrypted backup upload and restore."""
from fastapi import APIRouter, Header, UploadFile, File
import uuid

router = APIRouter(tags=["backup"])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


@router.post("/backup/upload")
async def upload_backup(
    file: UploadFile = File(...),
    x_api_key: str = Header(...),
):
    """Accept an encrypted backup archive from the desktop app."""
    content = await file.read()
    backup_id = str(uuid.uuid4())
    # In production: store to S3/GCS with server-side encryption
    return _ok({"backup_id": backup_id, "size_bytes": len(content), "status": "stored"})


@router.get("/backup/list")
async def list_backups(x_api_key: str = Header(...)):
    return _ok([])


@router.get("/backup/{backup_id}/download")
async def download_backup(backup_id: str, x_api_key: str = Header(...)):
    # In production: return a signed download URL
    return _ok({"backup_id": backup_id, "download_url": None})
