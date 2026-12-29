"""Device registration for multi-device support."""
from fastapi import APIRouter, Header
import uuid

router = APIRouter(tags=["devices"])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


@router.post("/devices/register")
async def register_device(body: dict, x_api_key: str = Header(...)):
    device_id   = body.get("device_id", str(uuid.uuid4()))
    device_name = body.get("device_name", "Unknown")
    return _ok({"device_id": device_id, "device_name": device_name, "registered": True})


@router.get("/devices")
async def list_devices(x_api_key: str = Header(...)):
    # Stub — return registered devices from DB in production
    return _ok([])
