"""
CSV parser — handles comma/semicolon/tab/pipe delimiters, BOM and legacy
encodings, and statements whose real table header sits below a block of
account metadata (the common bank net-banking export layout).

Uses the stdlib csv reader rather than pandas: bank exports routinely mix
metadata lines (1 field) with transaction rows (6+ fields), which pandas'
engine rejects outright.
"""
import csv
import logging
from io import StringIO
from pathlib import Path

from app.modules.bank_detection.parsers import KNOWN_COLUMN_LABELS

logger = logging.getLogger(__name__)

_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
_DELIMITERS = (",", ";", "\t", "|")
_HEADER_SCAN_ROWS = 60

csv.field_size_limit(10 * 1024 * 1024)


class CSVParser:

    def parse(self, path: Path) -> list[dict]:
        text = self._read_text(path)
        if not text.strip():
            logger.error("CSV file empty or unreadable: %s", path.name)
            return []

        sep = self._guess_delimiter(text)
        try:
            grid = [
                row for row in csv.reader(StringIO(text), delimiter=sep)
                if any(cell.strip() for cell in row)
            ]
        except Exception as exc:
            logger.error("CSV parse failed for %s (sep=%r): %s", path.name, sep, exc)
            return []

        if not grid or max(len(r) for r in grid) < 2:
            logger.error("CSV %s has a single column — not a statement table", path.name)
            return []

        header_idx, columns = self._find_header_row(grid)
        if header_idx is None:
            # No recognisable header anywhere — assume the first row is it.
            header_idx = 0
            columns = [self._norm(c) or f"col_{i}" for i, c in enumerate(grid[0])]

        records: list[dict] = []
        for row in grid[header_idx + 1:]:
            record = {}
            for i, name in enumerate(columns):
                value = row[i].strip() if i < len(row) else ""
                if value:
                    record[name] = value
            if record:
                records.append(record)

        logger.info("CSV %s: header at row %d, %d data rows", path.name, header_idx, len(records))
        return records

    @staticmethod
    def _read_text(path: Path) -> str:
        for encoding in _ENCODINGS:
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return path.read_bytes().decode("latin-1", errors="ignore")

    @staticmethod
    def _guess_delimiter(text: str) -> str:
        sample = "\n".join(text.splitlines()[:30])
        counts = {d: sample.count(d) for d in _DELIMITERS}
        best = max(counts, key=counts.get)
        return best if counts[best] > 0 else ","

    def _find_header_row(self, grid: list[list[str]]) -> tuple[int | None, list[str]]:
        """Locate the real header row by looking for the row that mentions the
        most known statement column labels, skipping account metadata above it."""
        best_idx: int | None = None
        best_cols: list[str] = []
        best_hits = 0
        for idx, row in enumerate(grid[:_HEADER_SCAN_ROWS]):
            cols = [self._norm(c) or f"col_{i}" for i, c in enumerate(row)]
            hits = sum(1 for c in cols if c in KNOWN_COLUMN_LABELS)
            if hits > best_hits:
                best_hits, best_idx, best_cols = hits, idx, cols
        if best_hits >= 2:
            return best_idx, best_cols
        return None, []

    @staticmethod
    def _norm(value) -> str:
        if value is None:
            return ""
        return " ".join(str(value).split()).strip().lower()
