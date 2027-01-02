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

from app.modules.bank_detection.parsers import (
    KNOWN_COLUMN_LABELS_NORM,
    generic_column_aliases,
    normalise_label,
)

logger = logging.getLogger(__name__)

# The generic column map (bank_detection.parsers) is the single source of truth
# for bank header wording; pull its synonyms in so any bank format it knows is
# also recognised by the Excel layout detector — not just the ones hard-coded
# below.
_GENERIC = generic_column_aliases(
    "transaction_date", "value_date", "narration",
    "debit_amount", "credit_amount", "balance",
)

# Canonical column keyword sets — stored in punctuation-insensitive form so a
# header cell is matched via normalise_label() regardless of how the bank
# punctuated it ("Txn. Date", "Withdrawal Amt", "Deposit Amount (INR)" ...).
def _canon(variants) -> set[str]:
    return {normalise_label(v) for v in variants if normalise_label(v)}


DATE_COLUMNS = _canon({
    "date", "txn date", "tran. date", "tran date", "trn date", "txn. date",
    "transaction date", "value date", "value dt", "value dt.", "posting date",
    "post date", "booking date", "date of transaction", "date of txn",
}) | _canon(_GENERIC["transaction_date"]) | _canon(_GENERIC["value_date"])
NARRATION_COLUMNS = _canon({
    "narration", "narrative", "description", "particulars",
    "transaction remarks", "transaction details", "transaction description",
    "remarks", "details", "party name",
}) | _canon(_GENERIC["narration"])
AMOUNT_COLUMNS = _canon({
    "debit", "credit", "debit amount", "credit amount", "debit amt", "credit amt",
    "withdrawal", "deposit", "withdrawal amt.", "deposit amt.",
    "withdrawal amount", "deposit amount",
    "withdrawal amount (inr )", "deposit amount (inr )",
    "withdrawal amt", "deposit amt", "amount", "dr", "cr",
    "balance", "closing balance", "closing bal", "running balance",
    "available balance", "balance (inr )", "balance amount",
}) | _canon(_GENERIC["debit_amount"]) | _canon(_GENERIC["credit_amount"]) | _canon(_GENERIC["balance"])
VOUCHER_COLUMNS = _canon({"voucher type", "vouchertype", "ledger"})


def _source_name(source) -> str:
    """Display name for logging — works for both Path and in-memory buffers."""
    return getattr(source, "name", None) or "statement"


class ExcelParser:

    def parse(self, source) -> list[dict]:
        # `source` is either a pathlib.Path or an io.BytesIO (decrypted buffer).
        try:
            all_sheets = pd.read_excel(source, sheet_name=None, header=None)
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

            col_set = {normalise_label(c) for c in cols}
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
            if {"debit", "credit"} <= col_set or {"withdrawal amt", "deposit amt"} <= col_set:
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
            logger.warning("Could not detect transaction sheet in %s", _source_name(source))
            return []

        logger.info("Selected Excel sheet '%s' (%d rows) from %s", best_sheet, len(best_df), _source_name(source))
        return best_df.to_dict(orient="records")

    def _find_header_row(self, df: pd.DataFrame) -> tuple[int | None, list[str]]:
        best_idx: int | None = None
        best_cols: list[str] = []
        best_matches = 0
        # Secondary signal: a row that mentions several known statement labels
        # even if it doesn't satisfy the strict date+amount rule (e.g. an
        # "Amount" column that our canonical sets treat as ambiguous).
        fb_idx: int | None = None
        fb_cols: list[str] = []
        fb_hits = 0

        # Scan up to first 60 rows for the richest header row
        for idx, (_, row) in enumerate(df.head(60).iterrows()):
            cols = [str(v).strip().lower() if pd.notna(v) else f"col_{i}" for i, v in enumerate(row)]
            norm = {normalise_label(c) for c in cols}

            has_date = bool(norm & DATE_COLUMNS)
            has_amount = bool(norm & AMOUNT_COLUMNS)
            has_narration = bool(norm & NARRATION_COLUMNS)
            has_voucher = bool(norm & VOUCHER_COLUMNS)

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
            else:
                hits = len(norm & KNOWN_COLUMN_LABELS_NORM)
                if hits > fb_hits:
                    fb_hits, fb_idx, fb_cols = hits, idx, cols

        if best_idx is not None:
            return best_idx, best_cols
        if fb_hits >= 2:
            return fb_idx, fb_cols
        return None, []

    def _detect_layout(self, columns: set) -> str | None:
        """`columns` is a set of normalise_label()-ed header keys."""
        if (columns & DATE_COLUMNS) and (columns & AMOUNT_COLUMNS):
            if columns & VOUCHER_COLUMNS:
                return "VOUCHER"
            return "BANK"
        if (columns & {"voucher type", "vouchertype"}) and (columns & {"ledger"}):
            return "VOUCHER"
        if columns & {"debit", "credit"}:
            return "BANK"
        return None
