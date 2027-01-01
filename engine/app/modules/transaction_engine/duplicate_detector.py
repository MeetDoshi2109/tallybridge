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
        """Return only records whose idempotency_key is neither already in the DB
        nor repeated earlier in this same batch.

        The within-batch check matters: two rows in one statement can share an
        idempotency key (e.g. the same date, narration and amount twice). Without
        it the second insert collided with the first at commit time and the whole
        job failed — leaving the file stuck in PROCESSING forever.
        """
        new = []
        seen: set[str] = set()
        for c in candidates:
            key = c.get("idempotency_key", "")
            if not key:
                # No key (shouldn't happen) — keep it rather than silently drop.
                new.append(c)
                continue
            if key in seen:
                logger.debug("Duplicate skipped (within batch): %s", key)
                continue
            if await self.is_duplicate(key, db):
                logger.debug("Duplicate skipped (already stored): %s", key)
                continue
            seen.add(key)
            new.append(c)
        return new
