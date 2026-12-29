"""
GET    /api/v1/transactions                    – list transactions
GET    /api/v1/transactions/export-csv         – download transactions as CSV
POST   /api/v1/transactions/auto-classify      – re-run simple narration & ledger classifier
POST   /api/v1/transactions/bulk-review        – approve/reject in bulk
POST   /api/v1/transactions/bulk-assign-ledger – assign a ledger to many transactions
PATCH  /api/v1/transactions/{id}               – edit transaction
DELETE /api/v1/transactions/{id}               – delete transaction
"""
import csv
import io
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete

from app.api.dependencies import get_db, require_auth
from app.database.models import Transaction, UploadedFile, Reconciliation, LedgerMapping, Ledger
from app.core.exceptions import NotFoundError
from app.ai.narration_parser import parse_narration
from app.ai.classifier import NarrationClassifier, get_parent_group
from app.modules.voucher_engine.type_detector import detect_voucher_type
from app.modules.voucher_engine.generator import VoucherGenerator
from app.database.models import Voucher

router = APIRouter(tags=["transactions"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


def _tx_dict(t: Transaction) -> dict:
    parsed = parse_narration(t.narration, debit_paise=t.debit_paise or 0, credit_paise=t.credit_paise or 0)
    return {
        "transaction_id":    t.id,
        "file_id":           t.file_id,
        "source_type":       t.source_type,
        "transaction_date":  t.transaction_date,
        "value_date":        t.value_date,
        "narration":         t.narration,
        "narration_cleaned": t.narration_cleaned or parsed.cleaned,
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
    }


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
    return _ok([_tx_dict(t) for t in rows])


@router.get("/transactions/export-csv")
async def export_transactions_csv(
    company_id: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Transaction)
    if company_id:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        stmt = stmt.where(Transaction.file_id.in_(file_ids_subq))
    stmt = stmt.order_by(Transaction.transaction_date.asc())
    rows = (await db.execute(stmt)).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Date", "Voucher Type", "Payment Mode", "Simple Narration", "Original Narration",
        "Reference No", "Debit", "Credit", "Balance", "Ledger", "Confidence %", "Status",
    ])
    for t in rows:
        d = _tx_dict(t)
        writer.writerow([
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
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="tallybridge_transactions.csv"'},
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
        parsed = parse_narration(tx.narration, debit_paise=tx.debit_paise or 0, credit_paise=tx.credit_paise or 0)
        tx.narration_cleaned = parsed.cleaned

        if overwrite_approved or not tx.approved_ledger:
            ledger, conf = classifier.classify(
                tx.narration,
                debit_paise=tx.debit_paise or 0,
                credit_paise=tx.credit_paise or 0,
                custom_rules=custom_rules,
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
        existing_set = {r[0] for r in existing_rows}
        for name in sorted(suggested_names - existing_set):
            db.add(Ledger(company_id=company_id, ledger_name=name, parent_group=get_parent_group(name)))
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
        ledger = (
            await db.execute(
                select(Ledger).where(Ledger.company_id == company_id, Ledger.ledger_name == ledger_name)
            )
        ).scalar_one_or_none()
        if not ledger:
            ledger = Ledger(company_id=company_id, ledger_name=ledger_name, parent_group=get_parent_group(ledger_name))
            db.add(ledger)
            await db.flush()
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
async def party_summary(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    """Group transactions by simple narration / party for FastInflow-style bulk review & suspense clearing."""
    stmt = select(Transaction)
    if company_id:
        file_ids_subq = select(UploadedFile.id).where(UploadedFile.company_id == company_id)
        stmt = stmt.where(Transaction.file_id.in_(file_ids_subq))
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
