"""
Persist application errors — with their reason — so they can be reviewed in the
Logs page. Logging is always best-effort and must never break the request.
"""
import logging

from app.database.connection import AsyncSessionLocal
from app.database.models.voucher import ErrorLog

logger = logging.getLogger("tallybridge.errors")

_MAX_MESSAGE = 1000
_MAX_DETAIL = 8000


async def record_error(
    source: str,
    message: str,
    detail: str | None = None,
    level: str = "ERROR",
) -> None:
    """Record an error (or warning) with a human-readable reason."""
    text = str(message) or "Unknown error"
    logger.log(logging.WARNING if level == "WARNING" else logging.ERROR, "[%s] %s — %s", source, text, detail or "")
    try:
        async with AsyncSessionLocal() as session:
            session.add(
                ErrorLog(
                    level=(level or "ERROR").upper(),
                    source=(source or "")[:200],
                    message=text[:_MAX_MESSAGE],
                    detail=str(detail)[:_MAX_DETAIL] if detail else None,
                )
            )
            await session.commit()
    except Exception as exc:  # never let logging fail the caller
        logger.warning("Could not persist error log: %s", exc)
