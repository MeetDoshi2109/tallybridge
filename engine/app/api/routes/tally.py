"""
POST /api/v1/tally/detect       – detect Tally instance
POST /api/v1/tally/connect      – connect to Tally
GET  /api/v1/tally/companies    – list Tally companies
POST /api/v1/tally/import       – import approved vouchers
POST /api/v1/tally/export-xml   – generate downloadable Tally XML envelope
GET  /api/v1/tally/imports      – list import log history
GET  /api/v1/tally/imports/{id} – import batch result
"""
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.dependencies import get_db, require_auth
from app.config import settings
from app.database.models import Voucher, ImportLog, Ledger
from app.integrations.tally.detector import TallyDetector
from app.integrations.tally.connection import TallyConnection
from app.core.exceptions import TallyConnectionError, NotFoundError

router = APIRouter(tags=["tally"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


@router.post("/tally/detect")
async def detect_tally(body: dict | None = None):
    host = (body or {}).get("host") or settings.tally_host
    port = int((body or {}).get("port") or settings.tally_port)
    detector = TallyDetector(host, port)
    info = await detector.detect()
    if not info:
        raise TallyConnectionError("No response from Tally.")
    return _ok(info)


@router.post("/tally/connect")
async def connect_tally(body: dict | None = None):
    host = (body or {}).get("host") or settings.tally_host
    port = int((body or {}).get("port") or settings.tally_port)
    conn = TallyConnection(host, port)
    result = await conn.test()
    if not result:
        raise TallyConnectionError()
    return _ok({"connected": True, "host": host, "port": port})


@router.get("/tally/companies")
async def get_tally_companies():
    conn = TallyConnection(settings.tally_host, settings.tally_port)
    companies = await conn.get_companies()
    return _ok(companies)


@router.post("/tally/export-xml")
async def export_vouchers_xml(body: dict, db: AsyncSession = Depends(get_db)):
    """Generate a valid TallyPrime / Tally.ERP 9 XML file (optionally with missing Ledger masters)."""
    tally_version = body.get("tally_version", "PRIME")
    voucher_ids = body.get("voucher_ids") or []
    company_id = body.get("company_id")
    include_masters = bool(body.get("include_masters", True))

    stmt = select(Voucher)
    if voucher_ids:
        stmt = stmt.where(Voucher.id.in_(voucher_ids))
    elif company_id:
        stmt = stmt.where(Voucher.company_id == company_id, Voucher.approval_status == "APPROVED")
    else:
        stmt = stmt.where(Voucher.approval_status == "APPROVED")

    result = await db.execute(stmt.order_by(Voucher.voucher_date.asc()))
    vouchers = result.unique().scalars().all()

    ledgers = None
    if include_masters and vouchers:
        used_names = {e.ledger_name for v in vouchers for e in v.entries}
        l_stmt = select(Ledger).where(Ledger.ledger_name.in_(used_names))
        if company_id:
            l_stmt = l_stmt.where(Ledger.company_id == company_id)
        ledgers = (await db.execute(l_stmt)).scalars().all()

    if tally_version == "ERP9":
        from app.integrations.tally.erp9 import templates
        xml_content = templates.voucher_import_xml(vouchers)
    else:
        from app.integrations.tally.prime import templates
        xml_content = templates.voucher_import_xml(vouchers, ledgers=ledgers)

    return Response(
        content=xml_content,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="tallybridge_{tally_version.lower()}_vouchers.xml"'},
    )


@router.post("/tally/import")
async def import_vouchers(body: dict, db: AsyncSession = Depends(get_db)):
    tally_version = body.get("tally_version", "PRIME")
    voucher_ids   = body.get("voucher_ids", [])
    dry_run       = body.get("dry_run", False)
    host          = body.get("host") or settings.tally_host
    port          = int(body.get("port") or settings.tally_port)

    # Load adapter based on version
    if tally_version == "PRIME":
        from app.integrations.tally.prime.xml_adapter import TallyPrimeXMLAdapter
        adapter = TallyPrimeXMLAdapter(host, port)
    else:
        from app.integrations.tally.erp9.xml_adapter import TallyERP9XMLAdapter
        adapter = TallyERP9XMLAdapter(host, port)

    stmt = select(Voucher).where(Voucher.approval_status == "APPROVED")
    if voucher_ids:
        stmt = stmt.where(Voucher.id.in_(voucher_ids))
    result = await db.execute(stmt)
    vouchers = result.unique().scalars().all()

    batch_id = str(uuid.uuid4())
    if not dry_run and vouchers:
        response = await adapter.import_vouchers(vouchers)
        imported = response.get("imported_count", 0)
        failed   = response.get("failed_count", 0)

        for v in vouchers:
            v.import_status   = "IMPORTED" if response.get("success") else "FAILED"
            v.import_batch_id = batch_id
            log = ImportLog(
                voucher_id=v.id,
                tally_response=str(response),
                import_status=v.import_status,
            )
            db.add(log)
        await db.commit()
    else:
        imported, failed = len(vouchers), 0

    return _ok({
        "import_batch_id": batch_id,
        "status": "DRY_RUN_COMPLETE" if dry_run else "COMPLETE",
        "submitted_count": len(vouchers),
        "imported_count": imported,
        "failed_count": failed,
    })


@router.get("/tally/imports")
async def list_imports(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(ImportLog, Voucher)
        .join(Voucher, ImportLog.voucher_id == Voucher.id)
        .order_by(ImportLog.created_at.desc())
        .limit(200)
    )
    if company_id:
        stmt = stmt.where(Voucher.company_id == company_id)

    rows = (await db.execute(stmt)).unique().all()

    # Group by batch_id for summary + include individual log rows
    batches: dict[str, dict] = {}
    for log, v in rows:
        bid = v.import_batch_id or log.id
        if bid not in batches:
            batches[bid] = {
                "batch_id": bid,
                "created_at": str(log.created_at),
                "submitted": 0,
                "imported": 0,
                "failed": 0,
                "status": "IMPORTED",
                "last_response": log.tally_response or "",
            }
        b = batches[bid]
        b["submitted"] += 1
        if log.import_status == "IMPORTED":
            b["imported"] += 1
        else:
            b["failed"] += 1
        b["status"] = (
            "IMPORTED" if b["failed"] == 0
            else "FAILED" if b["imported"] == 0
            else "PARTIAL"
        )

    return _ok(list(batches.values()))


@router.get("/tally/imports/{batch_id}")
async def get_import_result(batch_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Voucher).where(Voucher.import_batch_id == batch_id))
    vouchers = result.unique().scalars().all()
    if not vouchers:
        raise NotFoundError("ImportBatch", batch_id)
    return _ok({
        "batch_id": batch_id,
        "total":    len(vouchers),
        "imported": sum(1 for v in vouchers if v.import_status == "IMPORTED"),
        "failed":   sum(1 for v in vouchers if v.import_status == "FAILED"),
    })
