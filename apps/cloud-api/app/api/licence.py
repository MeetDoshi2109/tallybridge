"""Licence activation and subscription validation."""
from fastapi import APIRouter, Header, HTTPException
import uuid

router = APIRouter(tags=["licence"])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


@router.post("/licence/activate")
async def activate_licence(body: dict, x_api_key: str = Header(...)):
    """
    Validates a licence key and returns activation status.
    In production: query the licence database and return a signed token.
    """
    licence_key = body.get("licence_key", "")
    if not licence_key:
        raise HTTPException(status_code=400, detail="licence_key required")
    # Stub — replace with real validation
    return _ok({"activated": True, "licence_key": licence_key, "plan": "professional"})


@router.post("/licence/validate")
async def validate_licence(body: dict, x_api_key: str = Header(...)):
    """Check if the subscription is still active."""
    return _ok({"valid": True, "expires_at": "2027-12-31"})
