"""
PDF parser — text-based extraction with OCR fallback for scanned documents.
"""
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


class PDFParser:
    def __init__(self, ocr_enabled: bool = False):
        self.ocr_enabled = ocr_enabled

    def parse(self, path: Path) -> list[dict]:
        text = self._extract_text(path)
        if not text.strip() and self.ocr_enabled:
            text = self._ocr_extract(path)
        return self._parse_text_to_rows(text)

    def _extract_text(self, path: Path) -> str:
        try:
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                pages = [page.extract_text() or "" for page in pdf.pages]
            return "\n".join(pages)
        except ImportError:
            logger.warning("pdfplumber not installed — falling back to pypdf2")
            return self._pypdf2_extract(path)

    def _pypdf2_extract(self, path: Path) -> str:
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(str(path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:
            logger.error("PDF text extraction failed: %s", exc)
            return ""

    def _ocr_extract(self, path: Path) -> str:
        """OCR for scanned PDFs using pytesseract + pdf2image."""
        try:
            from pdf2image import convert_from_path
            import pytesseract
            images = convert_from_path(str(path))
            return "\n".join(pytesseract.image_to_string(img) for img in images)
        except Exception as exc:
            logger.error("OCR extraction failed: %s", exc)
            return ""

    def _parse_text_to_rows(self, text: str) -> list[dict]:
        """
        Heuristic row parser — looks for lines containing a date pattern
        followed by numeric amounts.  Bank-specific parsers in bank_detection/
        override this with more precise logic.
        """
        rows = []
        date_re   = re.compile(r"\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}")
        amount_re = re.compile(r"[\d,]+\.\d{2}")

        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if date_re.search(line) and len(amount_re.findall(line)) >= 1:
                rows.append({"raw_line": line})
        return rows
