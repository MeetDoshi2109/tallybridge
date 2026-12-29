"""
Excel parser — supports multi-sheet XLSX/XLS workbooks and both layout formats:
  Format A: Date | Narration/Description/Particulars | Debit | Credit | Balance  (bank statement)
  Format B: Date | Voucher Type | Ledger | Debit | Credit | Narration            (accounting voucher)

Automatically scans all sheets to find the actual transaction table (skipping
summary/cover/insights sheets like "Insights").
"""
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# Canonical column keyword sets (lowercase, stripped)
DATE_COLUMNS = {
    "date", "txn date", "tran. date", "tran date", "transaction date",
    "value date", "value dt", "posting date",
}
NARRATION_COLUMNS = {
    "narration", "description", "particulars", "transaction remarks",
    "remarks", "details", "party name",
}
AMOUNT_COLUMNS = {
    "debit", "credit", "debit amount", "credit amount",
    "withdrawal", "deposit", "withdrawal amt.", "deposit amt.",
    "withdrawal amount (inr )", "deposit amount (inr )",
    "amount", "dr", "cr", "balance", "closing balance", "balance (inr )",
}
VOUCHER_COLUMNS = {"voucher type", "vouchertype", "ledger"}


class ExcelParser:

    def parse(self, path: Path) -> list[dict]:
        try:
            all_sheets = pd.read_excel(str(path), sheet_name=None, header=None)
        except Exception as exc:
            logger.error("Excel read failed: %s", exc)
            return []

        best_df: pd.DataFrame | None = None
        best_score = -1
        best_sheet = ""

        for sheet_name, df in all_sheets.items():
            if df is None or df.empty:
                continue

            header_row, cols = self._find_header_row(df)
            if header_row is None:
                continue

            col_set = set(cols)
            layout = self._detect_layout(col_set)
            if not layout:
                continue

            data_df = df.iloc[header_row + 1:].copy()
            data_df.columns = cols
            data_df = data_df.dropna(how="all")

            # Score sheet so we prefer real transaction sheets over summary sheets
            score = len(data_df)
            if col_set & DATE_COLUMNS:
                score += 500
            if col_set & NARRATION_COLUMNS:
                score += 300
            if {"debit", "credit"} <= col_set or {"withdrawal amt.", "deposit amt."} <= col_set:
                score += 200
            lower_name = str(sheet_name).strip().lower()
            if lower_name in {"data", "transactions", "statement", "bank statement"}:
                score += 250
            elif "insight" in lower_name or "summary" in lower_name:
                score -= 400
            elif "raw" in lower_name:
                score += 100

            logger.info(
                "Excel sheet '%s': header=row %d, layout=%s, rows=%d, score=%d",
                sheet_name, header_row, layout, len(data_df), score,
            )

            if score > best_score:
                best_score = score
                best_df = data_df
                best_sheet = str(sheet_name)

        if best_df is None or best_df.empty:
            logger.warning("Could not detect transaction sheet in %s", path.name)
            return []

        logger.info("Selected Excel sheet '%s' (%d rows) from %s", best_sheet, len(best_df), path.name)
        return best_df.to_dict(orient="records")

    def _find_header_row(self, df: pd.DataFrame) -> tuple[int | None, list[str]]:
        best_idx: int | None = None
        best_cols: list[str] = []
        best_matches = 0

        # Scan up to first 60 rows for the richest header row
        for idx, (_, row) in enumerate(df.head(60).iterrows()):
            cols = [str(v).strip().lower() if pd.notna(v) else f"col_{i}" for i, v in enumerate(row)]
            col_set = set(cols)

            has_date = bool(col_set & DATE_COLUMNS)
            has_amount = bool(col_set & AMOUNT_COLUMNS)
            has_narration = bool(col_set & NARRATION_COLUMNS)
            has_voucher = bool(col_set & VOUCHER_COLUMNS)

            matches = (
                (2 if has_date else 0)
                + (2 if has_amount else 0)
                + (1 if has_narration else 0)
                + (2 if has_voucher else 0)
            )
            if (has_date and has_amount) or (has_voucher and has_amount):
                if matches > best_matches:
                    best_matches = matches
                    best_idx = idx
                    best_cols = cols

        return best_idx, best_cols

    def _detect_layout(self, columns: set) -> str | None:
        if (columns & DATE_COLUMNS) and (columns & AMOUNT_COLUMNS):
            if columns & VOUCHER_COLUMNS:
                return "VOUCHER"
            return "BANK"
        if (columns & {"voucher type", "vouchertype"}) and (columns & {"ledger"}):
            return "VOUCHER"
        if columns & {"debit", "credit"}:
            return "BANK"
        return None
