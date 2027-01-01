"""
Transaction normalisation engine.
Converts raw parsed rows into clean, validated Transaction-ready dicts.
Amounts stored as integer paise to avoid floating-point errors.
"""
import hashlib
import logging
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

logger = logging.getLogger(__name__)

DATE_FORMATS = [
    "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y",
    "%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y",
    "%d %b %Y", "%d %B %Y", "%d %b %y", "%d %B %y",
    "%d-%b-%Y", "%d-%B-%Y", "%d-%b-%y", "%d-%B-%y",
    "%d.%m.%Y", "%d.%m.%y", "%b %d, %Y", "%d %b, %Y",
    "%Y%m%d", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S",
]


class TransactionNormaliser:

    def normalise(self, row: dict, file_id: str, source_type: str) -> dict | None:
        try:
            date_str = self._parse_date(row.get("transaction_date") or row.get("date", ""))
            if not date_str:
                return None

            raw_narration  = str(row.get("narration") or row.get("description") or row.get("particulars") or "")
            narration      = re.sub(r"\s+", " ", raw_narration).strip()
            reference      = str(row.get("reference_number") or "").strip()
            if reference.lower() == "nan":
                reference = ""
            debit_paise    = self._to_paise(row.get("debit_amount") or row.get("debit") or "0")
            credit_paise   = self._to_paise(row.get("credit_amount") or row.get("credit") or "0")
            balance_paise  = self._to_paise(row.get("balance", "0"))

            if debit_paise == 0 and credit_paise == 0:
                return None   # Skip empty rows

            idempotency_key = self._make_key(file_id, date_str, narration, debit_paise, credit_paise)

            return {
                "file_id":          file_id,
                "source_type":      source_type,
                "transaction_date": date_str,
                "value_date":       date_str,
                "narration":        narration,
                "narration_cleaned": narration,
                "reference_number": reference,
                "debit_paise":      debit_paise,
                "credit_paise":     credit_paise,
                "balance_paise":    balance_paise,
                "approval_status":  "PENDING",
                "idempotency_key":  idempotency_key,
            }
        except Exception as exc:
            logger.warning("Row normalisation failed: %s — %s", row, exc)
            return None

    def _parse_date(self, raw) -> str | None:
        if raw is None:
            return None
        if isinstance(raw, datetime):
            return raw.strftime("%Y-%m-%d")
        raw_str = str(raw).strip()
        if not raw_str or raw_str.lower() in ("nan", "nat", "none"):
            return None
        # Handle ISO datetime strings like "2026-04-01 00:00:00"
        if " " in raw_str and re.match(r"^\d{4}-\d{2}-\d{2}\s", raw_str):
            raw_str = raw_str.split(" ")[0]
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(raw_str, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        return None

    def _to_paise(self, raw) -> int:
        """Convert amount string/float to integer paise."""
        try:
            cleaned = re.sub(r"[^\d.]", "", str(raw))
            if not cleaned:
                return 0
            return int(Decimal(cleaned) * 100)
        except (InvalidOperation, ValueError):
            return 0

    def _clean_narration(self, text: str) -> str:
        text = re.sub(r"\s+", " ", text).strip()
        # Remove common noise tokens
        noise = re.compile(r"\b(neft|imps|upi|rtgs|ref|no|cr|dr)\b", re.IGNORECASE)
        return noise.sub("", text).strip()

    def _make_key(self, file_id: str, date: str, narration: str, debit: int, credit: int) -> str:
        raw = f"{file_id}|{date}|{narration[:60]}|{debit}|{credit}"
        return hashlib.sha256(raw.encode()).hexdigest()[:32]
