"""
Document parser dispatcher.

Routes each file type to the appropriate extraction strategy and provides a
light-weight, pre-import format validation step so a bad upload is rejected with
a clear message instead of quietly producing zero rows.

Both ``parse`` and ``extract_text`` accept an optional in-memory ``data`` buffer.
This is used for password-protected statements: the file is decrypted in memory
and handed to the parsers as a buffer so the decrypted plaintext is never
written back to disk.
"""
import io
import logging
from pathlib import Path

from app.core.exceptions import (
    CorruptedFileError,
    FileAccessError,
    ValidationError,
)
from app.modules.document_parser.pdf_parser import PDFParser
from app.modules.document_parser.excel_parser import ExcelParser
from app.modules.document_parser.csv_parser import CSVParser

logger = logging.getLogger(__name__)

# Every file type the import pipeline understands.
SUPPORTED_TYPES = frozenset({"PDF", "XLS", "XLSX", "CSV"})

_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _as_source(file_path: str | Path, data: bytes | None):
    """Return a parser-friendly source: an in-memory buffer when decrypted bytes
    were supplied, otherwise the on-disk path."""
    if data is not None:
        return io.BytesIO(data)
    return Path(file_path)


def _file_type(file_type: str) -> str:
    ft = (file_type or "").upper().strip()
    if ft not in SUPPORTED_TYPES:
        raise ValidationError(
            f"'{file_type}' files aren't supported. Please upload a PDF, XLS, XLSX or CSV statement."
        )
    return ft


def validate_source(file_path: str | Path, file_type: str, data: bytes | None = None) -> None:
    """Pre-import validation. Raises a user-friendly domain error when the file
    is missing, unreadable, empty, the wrong type, or clearly corrupted.

    This never *parses* the file — it is a cheap gate that runs before we spend
    time on extraction so the user gets immediate, actionable feedback.
    """
    ft = _file_type(file_type)

    if data is None:
        path = Path(file_path)
        if not path.exists():
            raise FileAccessError()
        if path.is_dir():
            raise ValidationError("That path is a folder, not a file.")
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise FileAccessError() from exc
        if size == 0:
            raise CorruptedFileError(
                "That file is empty (0 bytes), so there is nothing to import. "
                "Please re-export it from your bank and upload it again."
            )
        try:
            head = path.open("rb").read(4096)
        except PermissionError as exc:
            raise FileAccessError() from exc
        except OSError as exc:
            raise CorruptedFileError() from exc
    else:
        if not data:
            raise CorruptedFileError(
                "That file is empty, so there is nothing to import."
            )
        head = data[:4096]

    # Type-specific sanity checks. These are deliberately lenient: banks export
    # ".xls" files that are really XML/HTML tables, so we only reject content
    # that could not possibly be the declared format.
    if ft == "PDF":
        if b"%PDF" not in head[:1024]:
            raise ValidationError(
                "This file is named as a PDF but its contents don't look like a PDF. "
                "Please check the file and upload the correct statement."
            )
    elif ft in ("XLSX", "XLS"):
        is_zip = head[:2] == b"PK"
        is_ole = head[:8] == _OLE_SIGNATURE
        is_text = b"\x00" not in head[:512] and head[:512].strip() != b""
        if not (is_zip or is_ole or is_text):
            raise ValidationError(
                "This file is named as a spreadsheet but its contents don't look like "
                "Excel. Please export the statement as PDF, XLS or XLSX and try again."
            )
    elif ft == "CSV":
        if b"\x00" in head[:1024]:
            raise ValidationError(
                "This file is named as a CSV but appears to be a binary file. "
                "Please upload the original statement export."
            )


class DocumentParser:
    """
    Entry point for document extraction.
    Returns a list of raw row dicts regardless of source format.
    """

    def __init__(self):
        # One PDFParser per OCR setting, reused across parse() and extract_text()
        # so an expensive OCR pass is only ever run once per file.
        self._pdf_parsers: dict[bool, PDFParser] = {}

    def _pdf(self, ocr_enabled: bool) -> PDFParser:
        parser = self._pdf_parsers.get(ocr_enabled)
        if parser is None:
            parser = PDFParser(ocr_enabled=ocr_enabled)
            self._pdf_parsers[ocr_enabled] = parser
        return parser

    def parse(
        self,
        file_path: str,
        file_type: str,
        ocr_enabled: bool = False,
        data: bytes | None = None,
    ) -> list[dict]:
        ft = _file_type(file_type)
        source = _as_source(file_path, data)

        if ft == "PDF":
            return self._pdf(ocr_enabled).parse(source)
        if ft in ("XLSX", "XLS"):
            return ExcelParser().parse(source)
        return CSVParser().parse(source)

    def extract_text(
        self,
        file_path: str,
        file_type: str,
        ocr_enabled: bool = False,
        data: bytes | None = None,
    ) -> str:
        """Return the document's full text (headers included), used to detect the
        bank name and account number. Best-effort — never raises."""
        ft = (file_type or "").upper()
        source = _as_source(file_path, data)
        try:
            if ft == "PDF":
                return self._pdf(ocr_enabled).extract_text(source)
            if ft in ("XLSX", "XLS"):
                import pandas as pd
                values: list[str] = []
                for sheet in pd.read_excel(source, sheet_name=None, header=None).values():
                    for value in sheet.values.ravel():
                        if pd.notna(value):
                            values.append(str(value))
                return "\n".join(values)
            return CSVParser.read_text(source)
        except Exception:
            logger.warning("extract_text failed for %s", file_path, exc_info=True)
            return ""
