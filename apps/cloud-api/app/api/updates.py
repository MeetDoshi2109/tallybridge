"""Software update notifications."""
from fastapi import APIRouter
import uuid

router = APIRouter(tags=["updates"])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


@router.get("/updates/check")
async def check_updates(current_version: str = "1.0.0"):
    """Return latest available version and download URL."""
    return _ok({
        "current_version":  current_version,
        "latest_version":   "1.0.0",
        "update_available": False,
        "release_notes":    "",
        "download_url":     None,
    })
