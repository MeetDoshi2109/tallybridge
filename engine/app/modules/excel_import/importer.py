"""
Excel accounting importer.
Handles both Format A (bank statement) and Format B (accounting voucher).
Supports user-defined column-mapping templates.
"""
import logging
from pathlib import Path
from app.modules.document_parser.excel_parser import ExcelParser

logger = logging.getLogger(__name__)


class ExcelImporter:

    def __init__(self, column_template: dict | None = None):
        """
        column_template: optional user-saved mapping of raw col → canonical col.
        """
        self.template = column_template or {}

    def import_file(self, path: Path) -> list[dict]:
        parser = ExcelParser()
        rows   = parser.parse(path)
        return [self._apply_template(row) for row in rows]

    def _apply_template(self, row: dict) -> dict:
        if not self.template:
            return row
        mapped: dict = {}
        for raw_col, value in row.items():
            canonical = self.template.get(str(raw_col).strip().lower(), raw_col)
            mapped[canonical] = value
        return mapped

    def detect_format(self, columns: list[str]) -> str:
        """Returns 'BANK' or 'VOUCHER' based on column names."""
        cols = {c.lower().strip() for c in columns}
        if "voucher type" in cols or "vouchertype" in cols:
            return "VOUCHER"
        if "balance" in cols or "withdrawal" in cols:
            return "BANK"
        return "BANK"
