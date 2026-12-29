"""
Domain exceptions and FastAPI exception handlers.
"""
from fastapi import Request
from fastapi.responses import JSONResponse


class TallyBridgeError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class NotFoundError(TallyBridgeError):
    def __init__(self, entity: str, entity_id: str):
        super().__init__("NOT_FOUND", f"{entity} '{entity_id}' not found.", 404)


class DuplicateError(TallyBridgeError):
    def __init__(self, message: str):
        super().__init__("DUPLICATE", message, 409)


class TallyConnectionError(TallyBridgeError):
    def __init__(self, detail: str = ""):
        super().__init__("TALLY_CONNECTION_FAILED", f"Unable to connect to Tally. {detail}", 503)


class ValidationError(TallyBridgeError):
    def __init__(self, message: str):
        super().__init__("VALIDATION_ERROR", message, 422)


async def tallybridge_exception_handler(request: Request, exc: TallyBridgeError):
    import uuid
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "data": None,
            "error": {"code": exc.code, "message": exc.message},
            "request_id": str(uuid.uuid4()),
        },
    )
