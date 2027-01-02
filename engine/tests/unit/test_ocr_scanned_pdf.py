"""Unit tests for the scanned-PDF (OCR) import path.

The pipeline reads digital PDFs directly; an image-only scan has no text layer,
so it is OCR'd when OCR is enabled. These tests cover the wiring and the
graceful-degradation contract (a missing engine must never raise — the upload
just reports that OCR is unavailable).
"""
import os
from pathlib import Path

import pytest

from app.modules.document_parser import pdf_parser
from app.modules.document_parser.pdf_parser import PDFParser, _find_tesseract


def _font():
    for candidate in (
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ):
        if Path(candidate).exists():
            return candidate
    return None


def _make_image_only_pdf(pdf_path, lines):
    """A PDF that contains only a rendered image (no text layer) — a scan."""
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import Image as RLImage, SimpleDocTemplate

    img = Image.new("RGB", (1654, 2339), "white")  # ~200 DPI A4
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(_font(), 40)
    y = 120
    for line in lines:
        draw.text((120, y), line, fill="black", font=font)
        y += 80
    png = pdf_path.with_suffix(".png")
    img.save(png)
    doc = SimpleDocTemplate(str(pdf_path), pagesize=A4)
    # Fit inside the default A4 frame (72pt margins on every side).
    doc.build([RLImage(str(png), width=A4[0] - 160, height=A4[1] - 160)])


# --------------------------------------------------------------- wiring ------

def test_engine_autodetection_honours_env_override(tmp_path, monkeypatch):
    fake = tmp_path / "tesseract.exe"
    fake.write_bytes(b"stub")
    monkeypatch.setenv("TESSERACT_CMD", str(fake))
    assert _find_tesseract() == str(fake)


def test_ocr_returns_empty_when_engine_missing(tmp_path, monkeypatch):
    """No engine → empty string, not an exception."""
    monkeypatch.setattr(pdf_parser, "_find_tesseract", lambda: None)
    source = tmp_path / "x.pdf"
    source.write_bytes(b"%PDF-1.4\n%%EOF")
    assert PDFParser(ocr_enabled=True)._ocr_extract(source) == ""


def test_ocr_not_attempted_when_disabled(tmp_path, monkeypatch):
    """With OCR off, an image-only PDF must not invoke the OCR engine."""
    called = {"n": 0}

    def _boom(source):
        called["n"] += 1
        return ""

    monkeypatch.setattr(pdf_parser.PDFParser, "_ocr_extract", _boom)
    source = tmp_path / "blank.pdf"
    source.write_bytes(b"%PDF-1.4\n%%EOF")

    parser = PDFParser(ocr_enabled=False)
    assert parser.extract_text(source) == ""
    assert called["n"] == 0


# ------------------------------------------------------ text fallback ------

def test_text_parser_keeps_rate_in_narration_not_as_amount():
    """A rate glued inside the narration must stay in the narration.

    HDFC prints inward remittances as e.g. "…USD1069.5@94.72" — the 94.72 is the
    FX rate, not a column. The text fallback used to match *any* two-decimal
    number anywhere on the line, so the rate was taken as the amount (and the
    narration was truncated at it). Only whole stand-alone fields are amounts.
    """
    text = (
        "06/10/26 SOME CREDIT 1,00,000.00 2,90,900.42\n"
        "07/10/26 INW031026I049915970USD1069.5@94.72 1,01,303.04 3,92,203.46\n"
    )
    rows = PDFParser()._parse_text_to_rows(text)
    assert len(rows) == 2
    row = rows[1]
    assert row["debit_amount"] == "0.00"
    assert row["credit_amount"] == "101303.04"
    assert row["balance"] == "392203.46"
    assert "USD1069.5@94.72" in row["narration"]


def test_text_parser_still_reads_plain_debit_and_credit():
    """Ordinary lines (amounts as their own columns) keep working."""
    text = (
        "01/02/26 UPI PAID TO ALPHA 1,200.00 45,000.00\n"
        "02/02/26 SALARY RECEIVED 50,000.00 95,000.00\n"
    )
    rows = PDFParser()._parse_text_to_rows(text)
    assert len(rows) == 2
    assert rows[0]["debit_amount"] == "1200.00"
    assert rows[0]["credit_amount"] == "0.00"
    assert rows[1]["credit_amount"] == "50000.00"
    assert rows[1]["debit_amount"] == "0.00"


# ------------------------------------------------------------ integration ----

@pytest.mark.skipif(_find_tesseract() is None, reason="Tesseract engine not installed")
@pytest.mark.skipif(_font() is None, reason="No TrueType font available")
def test_scanned_pdf_is_read_via_ocr(tmp_path):
    scan = tmp_path / "scan.pdf"
    _make_image_only_pdf(scan, [
        "ACME COOPERATIVE BANK",
        "Account Statement",
        "Date  Narration                 Amount        Balance",
        "01/02/2026  UPI PAID TO ALPHA    1,200.00      45,000.00",
        "02/02/2026  SALARY RECEIVED      50,000.00     95,000.00",
    ])

    # Sanity: it really is image-only (no text layer).
    assert PDFParser(ocr_enabled=False).extract_text(scan).strip() == ""

    parser = PDFParser(ocr_enabled=True)
    text = parser.extract_text(scan)
    assert "ALPHA" in text.upper()

    rows = parser.parse(scan)
    assert len(rows) >= 1
    assert any("ALPHA" in r.get("narration", "").upper() for r in rows)
