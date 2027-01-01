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


# Plain-English labels so users never see internal model names in error messages.
_ENTITY_LABELS = {
    "Company": "Company",
    "File": "Uploaded file",
    "Job": "Processing job",
    "Ledger": "Ledger",
    "LedgerMapping": "Ledger mapping",
    "Voucher": "Voucher",
    "Transaction": "Transaction",
    "ImportBatch": "Import batch",
    "SampleFile": "Sample file",
}


class NotFoundError(TallyBridgeError):
    def __init__(self, entity: str, entity_id: str):
        label = _ENTITY_LABELS.get(entity, entity)
        super().__init__(
            "NOT_FOUND",
            f"{label} could not be found. It may have already been deleted — please refresh and try again.",
            404,
        )


class DuplicateError(TallyBridgeError):
    def __init__(self, message: str):
        super().__init__("DUPLICATE", message, 409)


class TallyConnectionError(TallyBridgeError):
    def __init__(self, detail: str = ""):
        # Prefer the caller's specific, actionable sentence; fall back to generic guidance.
        message = detail.strip() or (
            "Could not connect to Tally. Make sure Tally is running with a company open, "
            "and that the XML/HTTP port is enabled (F1 → Settings → Advanced Configuration)."
        )
        super().__init__("TALLY_CONNECTION_FAILED", message, 503)


class ValidationError(TallyBridgeError):
    def __init__(self, message: str):
        super().__init__("VALIDATION_ERROR", message, 422)


class PasswordRequiredError(TallyBridgeError):
    """Raised when an encrypted file is processed without a password."""

    def __init__(self, message: str | None = None):
        super().__init__(
            "PASSWORD_REQUIRED",
            message
            or "This file is password-protected. Enter its password to continue.",
            401,
        )


class InvalidPasswordError(TallyBridgeError):
    """Raised when the supplied password does not decrypt the file."""

    def __init__(self, message: str | None = None):
        super().__init__(
            "INVALID_PASSWORD",
            message
            or "That password didn't work. Please check the password and try again — "
               "the file is still loaded, so you can retry without re-uploading it.",
            400,
        )


class CorruptedFileError(TallyBridgeError):
    """Raised when a file is damaged, truncated or otherwise unreadable."""

    def __init__(self, message: str | None = None):
        super().__init__(
            "CORRUPTED_FILE",
            message
            or "This file appears to be damaged or incomplete, so it couldn't be opened. "
               "Please re-export it from your bank and upload it again.",
            422,
        )


class FileAccessError(TallyBridgeError):
    """Raised when the stored file can no longer be read from disk."""

    def __init__(self, message: str | None = None):
        super().__init__(
            "FILE_ACCESS_ERROR",
            message
            or "The uploaded file could not be read from the server. It may have been "
               "moved or deleted — please upload it again.",
            403,
        )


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
