"""
GET    /api/v1/transactions                    – list transactions
GET    /api/v1/transactions/export-csv         – download transactions as CSV
GET    /api/v1/transactions/export-json        – download transactions as JSON
GET    /api/v1/transactions/export-excel       – download transactions as XLSX
GET    /api/v1/transactions/export-pdf         – download transactions as PDF
POST   /api/v1/transactions/auto-classify      – re-run simple narration & ledger classifier
POST   /api/v1/transactions/bulk-review        – approve/reject in bulk
POST   /api/v1/transactions/bulk-assign-ledger – assign a ledger to many transactions
PATCH  /api/v1/transactions/{id}               – edit transaction
DELETE /api/v1/transactions/{id}               – delete transaction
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
from app.database.models import Transaction, UploadedFile, Reconciliation, LedgerMapping, Ledger
from app.database.ledger_utils import get_or_create_ledger
from app.core.exceptions import NotFoundError
from app.ai.narration_parser import parse_narration
from app.ai.classifier import NarrationClassifier, get_parent_group
from app.modules.voucher_engine.type_detector import detect_voucher_type
from app.modules.voucher_engine.generator import VoucherGenerator
from app.database.models import Voucher

router = APIRouter(tags=["transactions"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


def _tx_dict(t: Transaction, bank_map: dict | None = None) -> dict:
    parsed = parse_narration(
        t.narration,
        debit_paise=t.debit_paise or 0,
        credit_paise=t.credit_paise or 0,
        reference_number=t.reference_number,
    )
    bank = (bank_map or {}).get(t.file_id, {})
    return {
        "transaction_id":    t.id,
        "file_id":           t.file_id,
        "source_type":       t.source_type,
        "transaction_date":  t.transaction_date,
        "value_date":        t.value_date,
        "narration":         t.narration,
        # Always surface the label the current parser produces. A stored value
        # from an older import could show a truncated creditor name or a stale
        # group key, so recomputing here keeps the transactions view and the
        # "Group by Party" summary in step with the algorithm on every read.
        "narration_cleaned": parsed.cleaned,
        "payment_mode":      parsed.payment_mode,
        "voucher_type":      detect_voucher_type(t),
        "reference_number":  t.reference_number,
        "debit_amount":      f"{t.debit_paise / 100:.2f}",
        "credit_amount":     f"{t.credit_paise / 100:.2f}",
        "balance":           f"{t.balance_paise / 100:.2f}",
        "suggested_ledger":  t.suggested_ledger,
        "approved_ledger":   t.approved_ledger,
        "confidence_score":  t.confidence_score,
        "approval_status":   t.approval_status,
        "bank_name":         bank.get("bank_name"),
        "account_number":    bank.get("account_number"),
        "bank_ledger":       bank.get("bank_ledger"),
    }


async def _bank_info_map(file_ids, db: AsyncSession) -> dict:
    """Map file_id → {bank_name, account_number, bank_ledger} for the source files."""
    ids = {fid for fid in file_ids if fid}
    if not ids:
        return {}
    result = await db.execute(
        select(
            UploadedFile.id,
            UploadedFile.bank_name,
            UploadedFile.account_number,
            UploadedFile.bank_ledger,
        ).where(UploadedFile.id.in_(ids))
    )
    return {
        row[0]: {"bank_name": row[1], "account_number": row[2], "bank_ledger": row[3]}
        for row in result.all()
    }


EXPORT_HEADERS = [
    "Date", "Voucher Type", "Payment Mode", "Simple Narration", "Original Narration",
    "Reference No", "Debit", "Credit", "Balance", "Ledger", "Confidence %", "Status",
]


def _export_row(d: dict) -> list:
    return [
        d["transaction_date"],
        d["voucher_type"],
        d["payment_mode"],
        d["narration_cleaned"],
        d["narration"],
        d["reference_number"] or "",
        d["debit_amount"],
        d["credit_amount"],
        d["balance"],
        d["approved_ledger"] or d["suggested_ledger"] or "",
        d["confidence_score"] if d["confidence_score"] is not None else "",
        d["approval_status"],
    ]


async def _load_export_rows(company_id: str | None, db: AsyncSession) -> list[dict]:
    stmt = select(Transaction)
    if company_id:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        stmt = stmt.where(Transaction.file_id.in_(file_ids_subq))
    stmt = stmt.order_by(Transaction.transaction_date.asc())
    rows = (await db.execute(stmt)).scalars().all()
    bank_map = await _bank_info_map((t.file_id for t in rows), db)
    return [_tx_dict(t, bank_map) for t in rows]


@router.get("/transactions")
async def list_transactions(
    company_id: str | None = None,
    file_id: str | None = None,
    approval_status: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Transaction)
    if company_id:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        stmt = stmt.where(Transaction.file_id.in_(file_ids_subq))
    if file_id:
        stmt = stmt.where(Transaction.file_id == file_id)
    if approval_status:
        stmt = stmt.where(Transaction.approval_status == approval_status)
    stmt = stmt.order_by(Transaction.transaction_date.desc())
    result = await db.execute(stmt)
    rows = result.scalars().all()
    bank_map = await _bank_info_map((t.file_id for t in rows), db)
    return _ok([_tx_dict(t, bank_map) for t in rows])


@router.get("/transactions/export-csv")
async def export_transactions_csv(
    company_id: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    data = await _load_export_rows(company_id, db)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(EXPORT_HEADERS)
    for d in data:
        writer.writerow(_export_row(d))

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="tallybridge_transactions.csv"'},
    )


@router.get("/transactions/export-json")
async def export_transactions_json(
    company_id: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    data = await _load_export_rows(company_id, db)
    content = json.dumps(data, indent=2, default=str)
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="tallybridge_transactions.json"'},
    )


@router.get("/transactions/export-excel")
async def export_transactions_excel(
    company_id: str | None = None,
    db: AsyncSession = Depends(get_db),
):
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

    data = await _load_export_rows(company_id, db)
    wb = Workbook()
    ws = wb.active
    ws.title = "Transactions"
    ws.append(EXPORT_HEADERS)
    header_fill = PatternFill("solid", fgColor="0F766E")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
    for d in data:
        ws.append(_export_row(d))
    for idx, header in enumerate(EXPORT_HEADERS, start=1):
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = max(12, len(header) + 2)

    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="tallybridge_transactions.xlsx"'},
    )


@router.get("/transactions/export-pdf")
async def export_transactions_pdf(
    company_id: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        raise HTTPException(status_code=503, detail="PDF export isn't available right now because a required component is missing on the server. Please use CSV or Excel export instead.")

    data = await _load_export_rows(company_id, db)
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
        Paragraph("TallyBridge &mdash; Transaction Export", title_style),
        Paragraph(
            f"Generated {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} &middot; {len(data)} transaction(s)",
            meta_style,
        ),
        Spacer(1, 10),
    ]

    pdf_columns = [(0, "Date"), (1, "Type"), (3, "Narration"), (6, "Debit"), (7, "Credit"), (9, "Ledger"), (11, "Status")]
    table_data = [[Paragraph(label, head_style) for _, label in pdf_columns]]
    for d in data:
        row = _export_row(d)
        table_data.append([Paragraph(escape(str(row[i] if row[i] is not None else "")), cell_style) for i, _ in pdf_columns])

    table = Table(table_data, repeatRows=1, colWidths=[55, 55, 330, 55, 55, 120, 55])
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
        headers={"Content-Disposition": 'attachment; filename="tallybridge_transactions.pdf"'},
    )


@router.post("/transactions/auto-classify")
async def auto_classify_transactions(body: dict | None = None, db: AsyncSession = Depends(get_db)):
    """Re-run automated simple narration and smart ledger classification on existing transactions."""
    company_id = (body or {}).get("company_id")
    overwrite_approved = bool((body or {}).get("overwrite_approved", False))

    rules_stmt = select(LedgerMapping.narration_pattern, Ledger.ledger_name, LedgerMapping.confidence).join(
        Ledger, LedgerMapping.ledger_id == Ledger.id
    )
    if company_id:
        rules_stmt = rules_stmt.where(LedgerMapping.company_id == company_id)
    custom_rules = [(r[0], r[1], r[2] or 100) for r in (await db.execute(rules_stmt)).all()]

    tx_stmt = select(Transaction)
    if company_id:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        tx_stmt = tx_stmt.where(Transaction.file_id.in_(file_ids_subq))
    txs = (await db.execute(tx_stmt)).scalars().all()

    classifier = NarrationClassifier()
    updated = 0
    suggested_names: set[str] = set()
    for tx in txs:
        parsed = parse_narration(
            tx.narration,
            debit_paise=tx.debit_paise or 0,
            credit_paise=tx.credit_paise or 0,
            reference_number=tx.reference_number,
        )
        tx.narration_cleaned = parsed.cleaned

        if overwrite_approved or not tx.approved_ledger:
            ledger, conf = classifier.classify(
                tx.narration,
                debit_paise=tx.debit_paise or 0,
                credit_paise=tx.credit_paise or 0,
                custom_rules=custom_rules,
                cleaned=parsed.cleaned,
            )
            tx.suggested_ledger = ledger
            tx.confidence_score = conf
            if ledger:
                suggested_names.add(ledger)
        updated += 1

    # Ensure every auto-selected ledger exists in the company's Tally Ledgers list
    created_ledgers = 0
    if company_id and suggested_names:
        existing_rows = (
            await db.execute(select(Ledger.ledger_name).where(Ledger.company_id == company_id))
        ).all()
        existing_set = {(r[0] or "").strip().lower() for r in existing_rows}
        for name in sorted(suggested_names):
            if name.lower() in existing_set:
                continue
            await get_or_create_ledger(db, company_id, name, get_parent_group(name))
            existing_set.add(name.lower())
            created_ledgers += 1

    await db.commit()
    return _ok({"updated": updated, "rules_applied": len(custom_rules), "ledgers_synced": created_ledgers})


@router.post("/transactions/bulk-assign-ledger")
async def bulk_assign_ledger(body: dict, db: AsyncSession = Depends(get_db)):
    ids = body.get("transaction_ids", [])
    ledger_name = (body.get("ledger_name") or "").strip()
    company_id = body.get("company_id")
    remember_rule = bool(body.get("remember_rule", False))
    rule_pattern = (body.get("rule_pattern") or "").strip()

    if not ids or not ledger_name:
        return {"success": False, "data": None, "error": {"code": "INVALID_INPUT", "message": "transaction_ids and ledger_name are required."}, "request_id": str(uuid.uuid4())}

    await db.execute(
        update(Transaction)
        .where(Transaction.id.in_(ids))
        .values(approved_ledger=ledger_name, suggested_ledger=ledger_name)
    )

    rule_created = False
    if remember_rule and company_id and rule_pattern:
        # The shared helper returns the existing ledger (or creates it once),
        # so a duplicate ledger name can never raise MultipleResultsFound --
        # which surfaced as "Something went wrong…".
        ledger = await get_or_create_ledger(db, company_id, ledger_name, get_parent_group(ledger_name))
        db.add(LedgerMapping(
            company_id=company_id,
            narration_pattern=rule_pattern.upper(),
            ledger_id=ledger.id,
            confidence=100,
        ))
        rule_created = True

    await db.commit()
    return _ok({"updated": len(ids), "ledger_name": ledger_name, "rule_created": rule_created})


@router.get("/transactions/party-summary")
async def party_summary(
    company_id: str | None = None,
    file_id: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Group transactions by simple narration / party for FastInflow-style bulk review & suspense clearing."""
    stmt = select(Transaction)
    if company_id:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        stmt = stmt.where(Transaction.file_id.in_(file_ids_subq))
    if file_id:
        stmt = stmt.where(Transaction.file_id == file_id)
    rows = (await db.execute(stmt)).scalars().all()

    groups: dict[str, dict] = {}
    for t in rows:
        d = _tx_dict(t)
        key = d["narration_cleaned"] or "Other"
        if key not in groups:
            groups[key] = {
                "group_name": key,
                "count": 0,
                "debit_paise": 0,
                "credit_paise": 0,
                "suggested_ledger": d["approved_ledger"] or d["suggested_ledger"] or "Suspense Account",
                "voucher_type": d["voucher_type"],
                "payment_mode": d["payment_mode"],
                "transaction_ids": [],
            }
        g = groups[key]
        g["count"] += 1
        g["debit_paise"] += t.debit_paise or 0
        g["credit_paise"] += t.credit_paise or 0
        g["transaction_ids"].append(t.id)

    summary = sorted(groups.values(), key=lambda x: x["count"], reverse=True)
    for g in summary:
        g["total_debit"] = f"{g['debit_paise'] / 100:.2f}"
        g["total_credit"] = f"{g['credit_paise'] / 100:.2f}"
    return _ok(summary)


@router.post("/transactions/approve-and-generate")
async def approve_and_generate(body: dict, db: AsyncSession = Depends(get_db)):
    """One-click FastInflow pipeline: approve selected/pending transactions & generate balanced Tally vouchers."""
    company_id = body.get("company_id")
    tx_ids = body.get("transaction_ids") or []
    if not company_id:
        return {"success": False, "data": None, "error": {"code": "INVALID_INPUT", "message": "company_id is required."}, "request_id": str(uuid.uuid4())}

    stmt = select(Transaction)
    if tx_ids:
        stmt = stmt.where(Transaction.id.in_(tx_ids))
    else:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        stmt = stmt.where(Transaction.file_id.in_(file_ids_subq))

    txs = (await db.execute(stmt)).scalars().all()
    now = datetime.utcnow()
    for t in txs:
        if t.approval_status != "REJECTED":
            t.approval_status = "APPROVED"
            t.approval_timestamp = now
            if not t.approved_ledger:
                t.approved_ledger = t.suggested_ledger or "Suspense Account"
    await db.flush()

    generator = VoucherGenerator()
    generated = skipped = failed = 0
    for t in txs:
        if t.approval_status != "APPROVED":
            continue
        idem_key = f"vchr|{t.idempotency_key}"
        exists = (await db.execute(select(Voucher.id).where(Voucher.idempotency_key == idem_key))).scalar_one_or_none()
        if exists:
            skipped += 1
            continue
        try:
            async with db.begin_nested():
                v = await generator.from_transaction(t, company_id, db)
                if v:
                    generated += 1
                else:
                    skipped += 1
        except Exception:
            failed += 1

    await db.commit()
    return _ok({
        "approved_count": sum(1 for t in txs if t.approval_status == "APPROVED"),
        "generated_count": generated,
        "skipped_count": skipped,
        "failed_count": failed,
    })


@router.patch("/transactions/{transaction_id}")
async def update_transaction(
    transaction_id: str,
    body: dict,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Transaction).where(Transaction.id == transaction_id))
    tx = result.scalar_one_or_none()
    if not tx:
        raise NotFoundError("Transaction", transaction_id)

    allowed = {"approved_ledger", "suggested_ledger", "approval_status", "narration_cleaned"}
    for key, val in body.items():
        if key in allowed:
            setattr(tx, key, val)
    if body.get("approval_status") == "APPROVED":
        tx.approval_timestamp = datetime.utcnow()
        if not tx.approved_ledger and tx.suggested_ledger:
            tx.approved_ledger = tx.suggested_ledger

    await db.commit()
    await db.refresh(tx)
    return _ok(_tx_dict(tx))


@router.delete("/transactions/{transaction_id}")
async def delete_transaction(transaction_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Transaction).where(Transaction.id == transaction_id))
    tx = result.scalar_one_or_none()
    if not tx:
        raise NotFoundError("Transaction", transaction_id)
    await db.execute(delete(Reconciliation).where(Reconciliation.transaction_id == transaction_id))
    await db.delete(tx)
    await db.commit()
    return _ok({"deleted": transaction_id})


@router.post("/transactions/bulk-review")
async def bulk_review(body: dict, db: AsyncSession = Depends(get_db)):
    ids = body.get("transaction_ids", [])
    action = body.get("action", "APPROVE")
    status = "APPROVED" if action == "APPROVE" else "REJECTED"

    if ids:
        await db.execute(
            update(Transaction)
            .where(Transaction.id.in_(ids))
            .values(approval_status=status, approval_timestamp=datetime.utcnow())
        )
        await db.commit()
    return _ok({"updated": len(ids), "status": status})
