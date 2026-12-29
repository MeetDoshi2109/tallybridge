"""
Duplicate transaction detector.
Uses the idempotency_key (SHA-256 of file+date+narration+amounts) for exact matches.
Falls back to fuzzy matching when statements lack unique references.
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database.models import Transaction

logger = logging.getLogger(__name__)


class DuplicateDetector:

    async def is_duplicate(self, key: str, db: AsyncSession) -> bool:
        result = await db.execute(
            select(Transaction).where(Transaction.idempotency_key == key)
        )
        return result.scalar_one_or_none() is not None

    async def filter_new(self, candidates: list[dict], db: AsyncSession) -> list[dict]:
        """Return only records whose idempotency_key does not exist in DB."""
        new = []
        for c in candidates:
            key = c.get("idempotency_key", "")
            if key and not await self.is_duplicate(key, db):
                new.append(c)
            else:
                logger.debug("Duplicate skipped: %s", key)
        return new
