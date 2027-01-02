"""Unit tests — a statement from a bank whose format we have never seen must
still import correctly end-to-end (parse → column mapping → normalisation).

Regression locked in here: each tabular parser used to keep its *own*, narrower
copy of the header-synonym list, so wording the generic column map already knew
(e.g. "Entry Date", "Paid In", "Paid Out", "Closing Bal") could still be missed
by one parser — an entire Excel sheet silently yielded zero rows. The generic
map is now the single source of truth and every parser merges it in.
"""
import pytest

from app.modules.bank_detection.detector import BankDetector
from app.modules.bank_detection.parsers import (
    generic_column_aliases,
    normalise_label,
    normalise_row,
)
from app.modules.transaction_engine.normaliser import TransactionNormaliser

# A fictional bank. The headers are ordinary wording a real bank might print but
# that are deliberately absent from the hand-written per-parser lists.
LETTERHEAD = "Chetak Urban Cooperative Bank Ltd\nAccount Statement\nA/C: 5566778899"
HEADERS = ["Entry Date", "Narration", "Instrument No", "Paid Out", "Paid In", "Closing Bal"]
ROWS = [
    ["15/12/2026", "UPI/AMAZON/UTR123", "1234", "1200.00", "", "45000.00"],
    ["16/12/2026", "NEFT SALARY CREDIT", "", "", "50000.00", "95000.00"],
]


def _normalise(rows):
    """Map + normalise raw parser rows as the worker does for a GENERIC bank."""
    n = TransactionNormaliser()
    out = []
    for row in rows:
        tx = n.normalise(normalise_row(row, "GENERIC"), "f1", "BANK_STATEMENT")
        if tx:
            out.append(tx)
    return out


def test_unseen_bank_is_detected_as_generic():
    bank = BankDetector().detect(LETTERHEAD + "\n" + " ".join(HEADERS), filename="chetak.xlsx")
    assert bank == "GENERIC"


def test_unseen_bank_csv_imports(tmp_path):
    from app.modules.document_parser.csv_parser import CSVParser

    content = "\n".join(
        [LETTERHEAD, ",".join(HEADERS)] + [",".join(r) for r in ROWS]
    )
    path = tmp_path / "chetak.csv"
    path.write_text(content, encoding="utf-8")

    txs = _normalise(CSVParser().parse(path))
    assert len(txs) == 2
    assert txs[0]["debit_paise"] == 120000
    assert txs[1]["credit_paise"] == 5000000


def test_unseen_bank_xlsx_imports(tmp_path):
    pd = pytest.importorskip("pandas")
    from app.modules.document_parser.excel_parser import ExcelParser

    # Pad every row to the same width so pandas builds a rectangular grid.
    width = len(HEADERS)
    grid = [[LETTERHEAD] + [""] * (width - 1), HEADERS, *ROWS]
    path = tmp_path / "chetak.xlsx"
    pd.DataFrame(grid).to_excel(path, index=False, header=False)

    txs = _normalise(ExcelParser().parse(path))
    assert len(txs) == 2
    assert txs[0]["debit_paise"] == 120000
    assert txs[1]["credit_paise"] == 5000000


def test_unseen_bank_pdf_imports(tmp_path):
    pytest.importorskip("reportlab")
    pytest.importorskip("pdfplumber")
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

    from app.modules.document_parser.pdf_parser import PDFParser

    path = tmp_path / "chetak.pdf"
    table = Table([HEADERS] + ROWS)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, (0, 0, 0)),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    story = [
        Paragraph(LETTERHEAD.replace("\n", "<br/>"), getSampleStyleSheet()["Normal"]),
        table,
    ]
    SimpleDocTemplate(str(path), pagesize=A4).build(story)

    # The PDF table path returns canonical column names directly.
    txs = _normalise(PDFParser().parse(path))
    assert len(txs) == 2
    assert txs[0]["debit_paise"] == 120000
    assert txs[1]["credit_paise"] == 5000000


def test_generic_map_is_the_single_source_of_truth():
    """Every synonym the generic map knows must be recognised by the Excel and
    PDF detectors too — otherwise a new bank format works in one parser but is
    silently dropped by another (the original bug)."""
    from app.modules.document_parser import excel_parser, pdf_parser

    generic = generic_column_aliases(
        "transaction_date", "value_date", "narration", "reference_number",
        "debit_amount", "credit_amount", "balance",
    )
    date_ish = generic["transaction_date"] + generic["value_date"]
    amount_ish = generic["debit_amount"] + generic["credit_amount"] + generic["balance"]
    narration_ish = generic["narration"]

    assert {normalise_label(v) for v in date_ish} <= excel_parser.DATE_COLUMNS
    assert {normalise_label(v) for v in amount_ish} <= excel_parser.AMOUNT_COLUMNS
    assert {normalise_label(v) for v in narration_ish} <= excel_parser.NARRATION_COLUMNS

    pdf_aliases = pdf_parser.HEADER_ALIASES
    for label in date_ish:
        assert label in pdf_aliases
    for label in amount_ish:
        assert label in pdf_aliases
    for label in generic["reference_number"] + narration_ish:
        assert label in pdf_aliases
