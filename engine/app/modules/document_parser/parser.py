"""
Document parser dispatcher.
Routes each file type to the appropriate extraction strategy.
"""
import logging
from pathlib import Path
from app.modules.document_parser.pdf_parser import PDFParser
from app.modules.document_parser.excel_parser import ExcelParser
from app.modules.document_parser.csv_parser import CSVParser

logger = logging.getLogger(__name__)


class DocumentParser:
    """
    Entry point for document extraction.
    Returns a list of raw row dicts regardless of source format.
    """

    def parse(self, file_path: str, file_type: str, ocr_enabled: bool = False) -> list[dict]:
        path = Path(file_path)
        ft   = file_type.upper()

        if ft == "PDF":
            return PDFParser(ocr_enabled=ocr_enabled).parse(path)
        elif ft in ("XLSX", "XLS"):
            return ExcelParser().parse(path)
        elif ft == "CSV":
            return CSVParser().parse(path)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    def extract_text(self, file_path: str, file_type: str, ocr_enabled: bool = False) -> str:
        """Return the document's full text (headers included), used to detect the
        bank name and account number. Best-effort — never raises."""
        path = Path(file_path)
        ft   = file_type.upper()
        try:
            if ft == "PDF":
                return PDFParser(ocr_enabled=ocr_enabled)._extract_text(path)
            if ft in ("XLSX", "XLS"):
                import pandas as pd
                values: list[str] = []
                for sheet in pd.read_excel(str(path), sheet_name=None, header=None).values():
                    for value in sheet.values.ravel():
                        if pd.notna(value):
                            values.append(str(value))
                return "\n".join(values)
            return path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            logger.warning("extract_text failed for %s", path.name, exc_info=True)
            return ""
