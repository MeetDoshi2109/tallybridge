"""
GET    /api/v1/logs  – list recent error/warning logs (with reasons)
DELETE /api/v1/logs  – clear all error logs
"""
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db, require_auth
from app.database.models.voucher import ErrorLog

router = APIRouter(tags=["logs"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


@router.get("/logs")
async def list_logs(
    level: str | None = None,
    source: str | None = None,
    limit: int = Query(200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ErrorLog).order_by(ErrorLog.created_at.desc()).limit(limit)
    if level:
        stmt = stmt.where(ErrorLog.level == level.upper())
    if source:
        stmt = stmt.where(ErrorLog.source.like(f"%{source}%"))

    rows = (await db.execute(stmt)).scalars().all()
    return _ok([
        {
            "id": r.id,
            "level": r.level,
            "source": r.source,
            "message": r.message,
            "detail": r.detail,
            "created_at": str(r.created_at),
        }
        for r in rows
    ])


@router.delete("/logs")
async def clear_logs(db: AsyncSession = Depends(get_db)):
    await db.execute(delete(ErrorLog))
    await db.commit()
    return _ok({"cleared": True})
