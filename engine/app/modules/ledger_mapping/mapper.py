"""
Hybrid ledger mapper.
Pipeline:
  1. Exact match from approved historical mappings
  2. Rule-based pattern matching
  3. Fuzzy text matching
  4. AI classifier (if confidence still low)

Confidence thresholds per spec:
  95-100 → strong suggestion (approval still required)
  75-94  → suggest for review
  <75    → manual selection
  no match → UNMAPPED
"""
import logging
import re
from difflib import SequenceMatcher
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database.models import LedgerMapping, Ledger

logger = logging.getLogger(__name__)

THRESHOLD_STRONG  = 95
THRESHOLD_SUGGEST = 75


class LedgerMapper:

    async def suggest(
        self,
        narration: str,
        company_id: str,
        db: AsyncSession,
    ) -> tuple[str | None, int]:
        """
        Returns (ledger_name, confidence_score).
        """
        clean = narration.strip().lower()

        # 1. Exact match from previous approvals
        result = await db.execute(
            select(LedgerMapping, Ledger)
            .join(Ledger, LedgerMapping.ledger_id == Ledger.id)
            .where(LedgerMapping.company_id == company_id)
        )
        rows = result.all()

        # Exact string match
        for mapping, ledger in rows:
            if mapping.narration_pattern.lower() == clean:
                return ledger.ledger_name, 100

        # 2. Rule-based: narration_pattern as regex/substring
        for mapping, ledger in rows:
            pattern = mapping.narration_pattern.lower()
            try:
                if re.search(pattern, clean):
                    return ledger.ledger_name, mapping.confidence
            except re.error:
                if pattern in clean:
                    return ledger.ledger_name, mapping.confidence

        # 3. Fuzzy matching
        best_score   = 0
        best_ledger  = None
        for mapping, ledger in rows:
            score = int(
                SequenceMatcher(None, mapping.narration_pattern.lower(), clean).ratio() * 100
            )
            if score > best_score:
                best_score  = score
                best_ledger = ledger.ledger_name

        if best_score >= THRESHOLD_SUGGEST:
            return best_ledger, best_score

        # 4. No match
        return None, 0
