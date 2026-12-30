"""
POST   /api/v1/vouchers/generate      – generate vouchers from transactions
POST   /api/v1/vouchers/bulk-approve  – approve multiple vouchers
GET    /api/v1/vouchers               – list vouchers
GET    /api/v1/vouchers/export-csv    – download vouchers as CSV
GET    /api/v1/vouchers/export-json   – download vouchers as JSON
GET    /api/v1/vouchers/export-excel  – download vouchers as XLSX
GET    /api/v1/vouchers/export-pdf    – download vouchers as PDF
PATCH  /api/v1/vouchers/{id}          – edit voucher
DELETE /api/v1/vouchers/{id}          – delete voucher
POST   /api/v1/vouchers/{id}/approve  – approve voucher
POST   /api/v1/vouchers/{id}/reject   – reject voucher
"""
import csv
import io
import json
import uuid
from datetime import datetime
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete

from app.api.dependencies import get_db, require_auth
from app.database.models import Voucher, VoucherEntry, Transaction, ImportLog, Reconciliation
from app.core.exceptions import NotFoundError
from app.modules.voucher_engine.generator import VoucherGenerator

router = APIRouter(tags=["vouchers"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


def _voucher_dict(v: Voucher) -> dict:
    total_dr = sum(e.debit_paise for e in v.entries)
    total_cr = sum(e.credit_paise for e in v.entries)
    return {
        "voucher_id":      v.id,
        "company_id":      v.company_id,
        "file_id":         v.file_id,
        "voucher_type":    v.voucher_type,
        "voucher_date":    v.voucher_date,
        "narration":       v.narration,
        "approval_status": v.approval_status,
        "import_status":   v.import_status,
        "import_batch_id": v.import_batch_id,
        "confidence_score": v.confidence_score,
        "is_balanced":     total_dr == total_cr,
        "total_amount":    f"{total_dr / 100:.2f}",
        "entries": [
            {
                "ledger": e.ledger_name,
                "debit":  f"{e.debit_paise / 100:.2f}",
                "credit": f"{e.credit_paise / 100:.2f}",
            }
            for e in v.entries
        ],
    }


VOUCHER_EXPORT_HEADERS = [
    "Date", "Voucher Type", "Narration", "Total Amount", "Balance", "Approval Status", "Tally Status",
]


def _voucher_export_row(d: dict) -> list:
    return [
        d["voucher_date"],
        d["voucher_type"],
        d["narration"] or "",
        d["total_amount"],
        "Balanced" if d["is_balanced"] else "Unbalanced",
        d["approval_status"],
        d["import_status"],
    ]


async def _load_export_vouchers(company_id: str | None, db: AsyncSession) -> list[dict]:
    stmt = select(Voucher)
    if company_id:
        stmt = stmt.where(Voucher.company_id == company_id)
    stmt = stmt.order_by(Voucher.voucher_date.asc())
    rows = (await db.execute(stmt)).unique().scalars().all()
    return [_voucher_dict(v) for v in rows]


@router.post("/vouchers/generate")
async def generate_vouchers(body: dict, db: AsyncSession = Depends(get_db)):
    company_id      = body["company_id"]
    transaction_ids = body.get("transaction_ids", [])

    if not transaction_ids:
        return _ok({"generated_count": 0, "pending_approval": 0, "skipped_count": 0, "failed_count": 0})

    result = await db.execute(
        select(Transaction).where(Transaction.id.in_(transaction_ids))
    )
    transactions = result.scalars().all()

    generator = VoucherGenerator()
    generated = skipped = failed = 0
    for tx in transactions:
        idem_key = f"vchr|{tx.idempotency_key}"
        existing = (
            await db.execute(select(Voucher.id).where(Voucher.idempotency_key == idem_key))
        ).scalar_one_or_none()
        if existing:
            skipped += 1
            continue
        try:
            async with db.begin_nested():
                voucher = await generator.from_transaction(tx, company_id, db)
                if voucher:
                    generated += 1
                else:
                    skipped += 1
        except Exception:
            failed += 1

    await db.commit()
    return _ok({
        "generated_count": generated,
        "pending_approval": generated,
        "skipped_count": skipped,
        "failed_count": failed,
    })


@router.post("/vouchers/bulk-approve")
async def bulk_approve_vouchers(body: dict, db: AsyncSession = Depends(get_db)):
    ids = body.get("voucher_ids", [])
    if ids:
        await db.execute(
            update(Voucher)
            .where(Voucher.id.in_(ids))
            .values(approval_status="APPROVED")
        )
        await db.commit()
    return _ok({"updated": len(ids), "approval_status": "APPROVED"})


@router.get("/vouchers")
async def list_vouchers(
    company_id: str | None = None,
    file_id: str | None = None,
    approval_status: str | None = None,
    import_status: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Voucher)
    if company_id:
        stmt = stmt.where(Voucher.company_id == company_id)
    if file_id:
        stmt = stmt.where(Voucher.file_id == file_id)
    if approval_status:
        stmt = stmt.where(Voucher.approval_status == approval_status)
    if import_status:
        stmt = stmt.where(Voucher.import_status == import_status)
    stmt = stmt.order_by(Voucher.voucher_date.desc())
    result = await db.execute(stmt)
    rows = result.unique().scalars().all()
    return _ok([_voucher_dict(v) for v in rows])


@router.get("/vouchers/export-csv")
async def export_vouchers_csv(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    data = await _load_export_vouchers(company_id, db)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(VOUCHER_EXPORT_HEADERS)
    for d in data:
        writer.writerow(_voucher_export_row(d))

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="tallybridge_vouchers.csv"'},
    )


@router.get("/vouchers/export-json")
async def export_vouchers_json(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    data = await _load_export_vouchers(company_id, db)
    content = json.dumps(data, indent=2, default=str)
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="tallybridge_vouchers.json"'},
    )


@router.get("/vouchers/export-excel")
async def export_vouchers_excel(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        return {
            "success": False,
            "data": None,
            "error": {"code": "EXCEL_UNAVAILABLE", "message": "Excel export isn't available right now because a required component is missing on the server. Please use CSV or JSON export instead."},
            "request_id": str(uuid.uuid4()),
        }

    data = await _load_export_vouchers(company_id, db)
    wb = Workbook()
    ws = wb.active
    ws.title = "Vouchers"
    ws.append(VOUCHER_EXPORT_HEADERS)
    header_fill = PatternFill("solid", fgColor="0F766E")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
    for d in data:
        ws.append(_voucher_export_row(d))
    for idx, header in enumerate(VOUCHER_EXPORT_HEADERS, start=1):
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = max(12, len(header) + 2)

    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="tallybridge_vouchers.xlsx"'},
    )


@router.get("/vouchers/export-pdf")
async def export_vouchers_pdf(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        return {
            "success": False,
            "data": None,
            "error": {"code": "PDF_UNAVAILABLE", "message": "PDF export isn't available right now because a required component is missing on the server. Please use CSV or Excel export instead."},
            "request_id": str(uuid.uuid4()),
        }

    data = await _load_export_vouchers(company_id, db)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=28, bottomMargin=28
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("ExportTitle", parent=styles["Title"], fontSize=15, spaceAfter=2)
    meta_style = ParagraphStyle("ExportMeta", parent=styles["Normal"], fontSize=8, textColor=colors.grey)
    head_style = ParagraphStyle(
        "ExportHead", parent=styles["Normal"], fontSize=7.5, leading=9,
        textColor=colors.white, fontName="Helvetica-Bold",
    )
    cell_style = ParagraphStyle("ExportCell", parent=styles["Normal"], fontSize=7, leading=9)

    elements = [
        Paragraph("TallyBridge &mdash; Voucher Export", title_style),
        Paragraph(
            f"Generated {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} &middot; {len(data)} voucher(s)",
            meta_style,
        ),
        Spacer(1, 10),
    ]

    pdf_columns = [(0, "Date"), (1, "Type"), (2, "Narration"), (3, "Amount"), (5, "Approval"), (6, "Tally")]
    table_data = [[Paragraph(label, head_style) for _, label in pdf_columns]]
    for d in data:
        row = _voucher_export_row(d)
        table_data.append([Paragraph(escape(str(row[i] if row[i] is not None else "")), cell_style) for i, _ in pdf_columns])

    table = Table(table_data, repeatRows=1, colWidths=[60, 60, 400, 80, 70, 74])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    elements.append(table)
    doc.build(elements)

    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="tallybridge_vouchers.pdf"'},
    )


@router.patch("/vouchers/{voucher_id}")
async def update_voucher(voucher_id: str, body: dict, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result.unique().scalar_one_or_none()
    if not v:
        raise NotFoundError("Voucher", voucher_id)
    for key in ("voucher_type", "voucher_date", "narration", "approval_status"):
        if key in body:
            setattr(v, key, body[key])
    await db.commit()
    result2 = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result2.unique().scalar_one()
    return _ok(_voucher_dict(v))


@router.delete("/vouchers/{voucher_id}")
async def delete_voucher(voucher_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result.unique().scalar_one_or_none()
    if not v:
        raise NotFoundError("Voucher", voucher_id)
    await db.execute(delete(ImportLog).where(ImportLog.voucher_id == voucher_id))
    await db.execute(update(Reconciliation).where(Reconciliation.matched_voucher_id == voucher_id).values(matched_voucher_id=None, status="UNMATCHED"))
    await db.delete(v)
    await db.commit()
    return _ok({"deleted": voucher_id})


@router.post("/vouchers/{voucher_id}/approve")
async def approve_voucher(voucher_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result.unique().scalar_one_or_none()
    if not v:
        raise NotFoundError("Voucher", voucher_id)
    v.approval_status = "APPROVED"
    await db.commit()
    return _ok({"voucher_id": voucher_id, "approval_status": "APPROVED"})


@router.post("/vouchers/{voucher_id}/reject")
async def reject_voucher(voucher_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.id == voucher_id))
    v = result.unique().scalar_one_or_none()
    if not v:
        raise NotFoundError("Voucher", voucher_id)
    v.approval_status = "REJECTED"
    await db.commit()
    return _ok({"voucher_id": voucher_id, "approval_status": "REJECTED"})
