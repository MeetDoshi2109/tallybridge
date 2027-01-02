"""
PDF parser — extracts bank-statement transactions from PDFs.

Strategy (in order):
  1. If the PDF contains ruled tables, read them cell-by-cell with pdfplumber
     so the withdrawal / deposit / balance columns stay aligned. This is by far
     the most reliable path and correctly distinguishes debits from credits.
  2. Otherwise fall back to a line-based parser that pulls the date, narration
     and trailing amounts off each transaction line, using the running balance
     to decide whether a line is a debit or a credit.
  3. If the PDF is a scanned image (no embedded text) and OCR is enabled, OCR
     is attempted as a last resort.

Output rows already use the canonical column names expected by the
TransactionNormaliser (transaction_date, narration, reference_number,
debit_amount, credit_amount, balance).
"""
import logging
import re
from pathlib import Path

from app.modules.bank_detection.parsers import generic_column_aliases

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- columns

# Maps the many header names banks use to our canonical column names.
# Keys are already lower-cased with whitespace/newlines collapsed.
_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "transaction_date": (
        "date", "txn date", "txn. date", "tran date", "tran. date", "trn date",
        "transaction date", "post date", "posting date", "booking date",
        "date of transaction", "date of txn",
    ),
    "value_date": ("value date", "value dt", "value dt."),
    "narration": (
        "narration", "narrative", "description", "particulars",
        "transaction remarks", "transaction details", "transaction description",
        "remarks", "details",
    ),
    "reference_number": (
        "ref", "ref.", "ref no", "ref no.", "reference", "reference no",
        "reference no.", "reference number", "cheque", "cheque no", "cheque no.",
        "chq", "chq no", "chq no.", "chq./ref.no.", "chq / ref number",
        "chq/ref no", "chq / ref no", "cheque / reference no",
        "cheque /reference no", "cheque/reference no", "ref no./cheque no.",
        "instrument no", "instrument number", "utr",
    ),
    "debit_amount": (
        "debit", "debit amount", "debit amt", "debit amt.", "debit(inr)",
        "withdrawal", "withdrawal amt", "withdrawal amt.", "withdrawal amount",
        "withdrawal amount (inr)", "withdrawal amount (inr )", "dr", "paid out",
        "payments", "debits",
    ),
    "credit_amount": (
        "credit", "credit amount", "credit amt", "credit amt.", "credit(inr)",
        "deposit", "deposit amt", "deposit amt.", "deposit amount",
        "deposit amount (inr)", "deposit amount (inr )", "cr", "paid in",
        "receipts", "credits",
    ),
    "balance": (
        "balance", "closing balance", "balance (inr)", "balance (inr )",
        "running balance", "available balance", "balance amount",
    ),
}

# Merge the bank-agnostic synonym map (single source of truth) into the aliases
# above so a statement from a bank we've never seen still resolves its headers
# under the ruled-table strategy instead of only through the text heuristic.
for _canonical, _labels in generic_column_aliases(
    "transaction_date", "value_date", "narration", "reference_number",
    "debit_amount", "credit_amount", "balance",
).items():
    _COLUMN_ALIASES[_canonical] = tuple(
        dict.fromkeys((*_COLUMN_ALIASES.get(_canonical, ()), *_labels))
    )

HEADER_ALIASES: dict[str, str] = {
    alias: canonical
    for canonical, aliases in _COLUMN_ALIASES.items()
    for alias in aliases
}

# A date: 01/04/2026, 01-04-26, 2026-04-01, 01 Apr 2026, 01-Apr-26 …
DATE_RE = re.compile(
    r"("
    r"\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}"
    r"|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}"
    r"|\d{1,2}[\s\-][A-Za-z]{3,9}[\s\-]\d{2,4}"
    r")"
)

# A money amount written as a *stand-alone field*, e.g. "1,23,456.78" or
# "1234.50", optionally with a currency prefix or a trailing CR/DR marker. It
# must occupy a whole whitespace-delimited token: a number glued inside the
# narration text — such as an FX rate in "USD1069.5@94.72" — is not a field of
# its own and must stay part of the narration instead of being read as an amount.
_AMOUNT_TOKEN_RE = re.compile(
    r"[+-]?(?:₹|Rs\.?|INR)?\d{1,3}(?:,\d{2,3})*\.\d{2}(?:[+-]|CR|DR)?"
    r"|[+-]?(?:₹|Rs\.?|INR)?\d+\.\d{2}(?:[+-]|CR|DR)?",
    re.IGNORECASE,
)

_CREDIT_HINTS = (
    " credit", "credit ", " cr ", "/cr", "deposit", "received", "refund",
    "reversal", "inward", "salary", "interest", "by transfer",
)
_DEBIT_HINTS = (
    " debit", "debit ", " dr ", "/dr", "withdrawal", "withdrawn", "wdl", "atm",
    "pos ", "charges", "charges ", "fee", "to transfer", "outward", "purchase",
)


# Default render resolution for OCR — 300 DPI is what Tesseract expects and is
# the sweet spot for scanned bank statements.
_OCR_DPI = 300

# Common install locations for the Tesseract engine (it is a native binary, not
# a pip package, so we have to find it ourselves).
_TESSERACT_HINTS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    "/usr/bin/tesseract",
    "/usr/local/bin/tesseract",
    "/opt/homebrew/bin/tesseract",
)


def _find_tesseract() -> str | None:
    """Locate the Tesseract binary: TESSERACT_CMD env var, then PATH, then the
    usual install dirs. Returns None when the engine isn't installed."""
    import os
    import shutil

    override = os.environ.get("TESSERACT_CMD")
    if override and Path(override).exists():
        return override

    on_path = shutil.which("tesseract")
    if on_path:
        return on_path

    local = os.environ.get("LOCALAPPDATA")
    candidates = list(_TESSERACT_HINTS)
    if local:
        candidates.insert(2, str(Path(local) / "Programs" / "Tesseract-OCR" / "tesseract.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def _normalise_header(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\n", " ")).strip().lower()


def _to_float(value: str) -> float:
    cleaned = re.sub(r"[^\d.]", "", str(value))
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


def _amount_fields(line: str) -> list[tuple[int, int, float]]:
    """Return ``(start, end, value)`` for each amount on a line.

    Only a whole whitespace-delimited token counts as an amount. A number that
    is glued inside the narration — e.g. the FX rate in "…USD1069.5@94.72" — is
    not a stand-alone field, so it is skipped and stays part of the narration
    rather than being mistaken for a debit/credit amount.
    """
    fields: list[tuple[int, int, float]] = []
    for match in re.finditer(r"\S+", line):
        token = match.group(0)
        if _AMOUNT_TOKEN_RE.fullmatch(token):
            fields.append((match.start(), match.end(), _to_float(token)))
    return fields


class PDFParser:
    def __init__(self, ocr_enabled: bool = False):
        self.ocr_enabled = ocr_enabled
        self._last_colmap: dict[int, str] | None = None
        # OCR of a multi-page scan is expensive and the worker asks for both the
        # rows and the text of the same file — remember the extracted text.
        self._text_cache: dict = {}

    def parse(self, source) -> list[dict]:
        # `source` is either a pathlib.Path (on-disk file) or an io.BytesIO
        # holding decrypted, in-memory content for a password-protected file.
        # 1. Best effort: real table extraction (digital PDFs).
        rows = self._parse_tables(source)
        if rows:
            return rows

        # 2. Otherwise fall back to text heuristics. An image-only scan has no
        #    text layer, so extract_text() OCRs it when OCR is enabled.
        return self._parse_text_to_rows(self.extract_text(source))

    def extract_text(self, source) -> str:
        """Return the document's full text (letterhead included). A PDF with no
        text layer — i.e. a scan — is OCR'd when OCR is enabled."""
        key = self._cache_key(source)
        if key is not None and key in self._text_cache:
            return self._text_cache[key]
        text = self._extract_text(source)
        if not text.strip() and self.ocr_enabled:
            text = self._ocr_extract(source)
        if key is not None:
            self._text_cache[key] = text
        return text

    @staticmethod
    def _cache_key(source):
        """Stable cache key for on-disk files (size + mtime); None disables
        caching for in-memory buffers, whose identity isn't reliable."""
        if isinstance(source, Path):
            try:
                st = source.stat()
                return (str(source), st.st_size, int(st.st_mtime))
            except OSError:
                return None
        return None

    # ------------------------------------------------------------------ tables

    def _parse_tables(self, source) -> list[dict]:
        try:
            import pdfplumber
        except ImportError:
            return []

        rows: list[dict] = []
        last_colmap: dict[int, str] | None = None
        try:
            with pdfplumber.open(source) as pdf:
                for page in pdf.pages:
                    page_rows: list[dict] = []
                    # Try the default (ruled) strategy first, then the text-based
                    # strategy for statements that have no ruling lines.
                    for settings in (None, {"vertical_strategy": "text", "horizontal_strategy": "text"}):
                        try:
                            tables = (
                                page.extract_tables()
                                if settings is None
                                else page.extract_tables(table_settings=settings)
                            )
                        except Exception:
                            tables = []
                        collected: list[dict] = []
                        for table in tables:
                            collected.extend(self._rows_from_table(table, last_colmap))
                        if collected:
                            page_rows = collected
                            break
                    if page_rows:
                        rows.extend(page_rows)
                        # Remember the column layout for header-less continuation pages.
                        last_colmap = self._last_colmap or last_colmap
        except Exception as exc:
            logger.warning("PDF table extraction failed: %s", exc)
            return []
        return rows

    def _rows_from_table(self, table, fallback_colmap: dict[int, str] | None) -> list[dict]:
        if not table:
            return []

        colmap: dict[int, str] | None = None
        start = 0
        for i, row in enumerate(table[:6]):
            mapping = self._header_mapping(row)
            if mapping:
                colmap = mapping
                start = i + 1
                self._last_colmap = mapping
                break

        if colmap is None:
            colmap = fallback_colmap
            start = 0
        if not colmap:
            return []

        out: list[dict] = []
        for row in table[start:]:
            if not row:
                continue
            record: dict = {}
            for idx, canonical in colmap.items():
                if idx < len(row) and row[idx] is not None:
                    value = str(row[idx]).strip()
                    if value:
                        record[canonical] = value

            date_val = record.get("transaction_date", "")
            if not date_val or not DATE_RE.search(date_val):
                continue
            if not (record.get("debit_amount") or record.get("credit_amount")):
                continue
            out.append(record)
        return out

    def _header_mapping(self, row) -> dict[int, str] | None:
        mapping: dict[int, str] = {}
        used: set[str] = set()
        for idx, cell in enumerate(row):
            if cell is None:
                continue
            canonical = HEADER_ALIASES.get(_normalise_header(str(cell)))
            if not canonical:
                continue
            if canonical in used:
                # A second date column is the value date, not the txn date.
                if canonical == "transaction_date":
                    canonical = "value_date"
                else:
                    continue
            mapping[idx] = canonical
            used.add(canonical)

        if "transaction_date" not in used:
            return None
        if not (used & {"debit_amount", "credit_amount", "balance"}):
            return None
        return mapping

    # ------------------------------------------------------------------ text

    def _extract_text(self, source) -> str:
        try:
            import pdfplumber
            with pdfplumber.open(source) as pdf:
                pages = [page.extract_text() or "" for page in pdf.pages]
            return "\n".join(pages)
        except ImportError:
            logger.warning("pdfplumber not installed — falling back to pypdf2")
            return self._pypdf2_extract(source)
        except Exception as exc:
            logger.warning("PDF text extraction failed: %s", exc)
            return self._pypdf2_extract(source)

    def _pypdf2_extract(self, source) -> str:
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(source)
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:
            logger.error("PDF text extraction failed: %s", exc)
            return ""

    def _ocr_extract(self, source) -> str:
        """OCR an image-only PDF.

        Each page is rendered to a bitmap with pdfplumber (which uses its
        bundled pypdfium2 renderer, so no external Poppler/Ghostscript is
        needed) and read with Tesseract. Returns "" when OCR isn't available,
        so a scanned upload degrades to the normal "enable OCR" message rather
        than crashing the worker.
        """
        try:
            import pdfplumber
            import pytesseract
        except ImportError:
            logger.warning("OCR skipped: pytesseract/pdfplumber not installed")
            return ""

        engine = _find_tesseract()
        if not engine:
            logger.warning(
                "OCR skipped: Tesseract engine not found "
                "(install it or set TESSERACT_CMD)"
            )
            return ""
        pytesseract.pytesseract.tesseract_cmd = engine

        try:
            with pdfplumber.open(source) as pdf:
                pages = []
                for page in pdf.pages:
                    image = page.to_image(resolution=_OCR_DPI).original
                    pages.append(pytesseract.image_to_string(image, config="--psm 6"))
            return "\n".join(pages)
        except Exception as exc:
            logger.error("OCR extraction failed: %s", exc)
            return ""

    def _parse_text_to_rows(self, text: str) -> list[dict]:
        """
        Heuristic fallback for PDFs that expose no table structure. Each line
        with a date and at least one amount becomes a transaction; the running
        balance is used to tell debits from credits.
        """
        rows: list[dict] = []
        prev_balance: float | None = None

        for raw_line in text.splitlines():
            line = re.sub(r"\s+", " ", raw_line).strip()
            if not line:
                continue

            date_match = DATE_RE.search(line)
            if not date_match:
                continue
            fields = _amount_fields(line)
            if not fields:
                continue

            after_date = date_match.end()
            first_amount = next((f for f in fields if f[0] >= after_date), fields[0])
            narration = line[after_date:first_amount[0]]
            narration = re.sub(r"\s+", " ", narration).strip(" -/|")

            nums = [f[2] for f in fields]
            debit, credit, balance = self._split_amounts(nums, narration, prev_balance)
            if balance is not None:
                prev_balance = balance

            if debit == 0 and credit == 0:
                continue

            rows.append({
                "transaction_date": date_match.group(1),
                "narration": narration,
                "debit_amount": f"{debit:.2f}",
                "credit_amount": f"{credit:.2f}",
                "balance": f"{balance:.2f}" if balance is not None else "",
            })
        return rows

    @staticmethod
    def _split_amounts(nums: list[float], narration: str, prev_balance: float | None):
        """Return (debit, credit, balance) for one transaction line."""
        balance = nums[-1] if len(nums) >= 2 else None
        if len(nums) >= 3:
            return nums[-3], nums[-2], nums[-1]
        if len(nums) == 2:
            amount = nums[0]
            if prev_balance is not None:
                delta = balance - prev_balance  # type: ignore[operator]
                if delta > 0:
                    return 0.0, amount, balance
                if delta < 0:
                    return amount, 0.0, balance
            return (0.0, amount, balance) if _looks_credit(narration) else (amount, 0.0, balance)
        # Single amount, no balance column.
        amount = nums[0]
        return (0.0, amount, None) if _looks_credit(narration) else (amount, 0.0, None)


def _looks_credit(narration: str) -> bool:
    text = f" {narration.lower()} "
    if any(hint in text for hint in _CREDIT_HINTS):
        return True
    if any(hint in text for hint in _DEBIT_HINTS):
        return False
    return False
