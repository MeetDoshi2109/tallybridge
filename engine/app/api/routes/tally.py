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
from sqlalchemy import select, func

from app.api.dependencies import get_db, require_auth
from app.api.routes.companies import ensure_company
from app.config import settings
from app.database.models import Voucher, ImportLog, Ledger, Company, UploadedFile, Transaction
from app.integrations.tally.detector import TallyDetector
from app.integrations.tally.connection import TallyConnection
from app.integrations.tally import duplicates
from app.core.exceptions import TallyConnectionError, NotFoundError
from app.core.error_log import record_error

router = APIRouter(tags=["tally"], dependencies=[Depends(require_auth)])


def _ok(data):
    return {"success": True, "data": data, "error": None, "request_id": str(uuid.uuid4())}


def _tally_error_hint(errors: list[str]) -> str | None:
    """Turn Tally's terse LINEERROR text into an actionable hint for the user."""
    joined = " ".join(errors).lower()
    if "date" in joined and ("missing" in joined or "out of" in joined or "range" in joined):
        return (
            "Tally reported a voucher-date problem. This usually means the date is outside the "
            "company's active period / financial year. In Tally press Alt+F2 (Change Period) and "
            "set it to include your voucher dates, then retry. Note: the educational/student "
            "version of Tally only allows the 1st, 2nd and last day of each month."
        )
    if "ledger" in joined and ("does not exist" in joined or "not found" in joined):
        return (
            "Tally reported a missing ledger. Re-run the push — missing ledger masters are now "
            "created automatically — or create the ledger manually in Tally first."
        )
    if "unnamed object" in joined:
        return (
            "Tally can only delete a voucher that has a voucher number, and this one has none. "
            "Vouchers pushed before numbering was added cannot be removed over XML — delete them "
            "by hand in Tally (open the voucher, then press Alt+D), or re-push so they are numbered "
            "and Revert will work. Note: on TallyPrime Edit Log builds Tally refuses all XML deletes."
        )
    return None


def _filter_missing_ledgers(ledgers: list, existing_tally_ledgers: list[dict]) -> list:
    """Return only ledgers that do not already exist in Tally and have a group.

    Tally treats <LEDGER ACTION="Create"> as create-or-overwrite for masters,
    so sending an existing ledger (such as a Bank Account) can silently change
    its parent group in Tally. Only genuinely missing ledgers with an explicit
    parent_group should ever be sent to create_ledgers().
    """
    existing_names = {
        (item.get("ledger_name") or "").strip().lower()
        for item in existing_tally_ledgers
        if (item.get("ledger_name") or "").strip()
    }
    missing = []
    seen: set[str] = set()
    for l in ledgers:
        name = (getattr(l, "ledger_name", None) or "").strip()
        group = (getattr(l, "parent_group", None) or "").strip()
        key = name.lower()
        if not name or not group or key in existing_names or key in seen:
            continue
        seen.add(key)
        missing.append(l)
    return missing


def _make_voucher_number(v) -> str:
    """A stable, unique voucher number for a voucher about to be pushed.

    Tally's XML delete addresses a voucher by name, so an unnamed voucher is
    refused ("Cannot delete unnamed object: VOUCHER!"). Bank-statement vouchers
    have no natural number, so derive one from the voucher id: deterministic, so
    a re-push reuses the same number instead of colliding with it.
    """
    return f"TB-{str(v.id).replace('-', '')[:10].upper()}"


@router.post("/tally/detect")
async def detect_tally(body: dict | None = None):
    host = (body or {}).get("host") or settings.tally_host
    port = int((body or {}).get("port") or settings.tally_port)
    detector = TallyDetector(host, port)
    info = await detector.detect()
    if not info:
        raise TallyConnectionError(
            f"Tally did not respond at {host}:{port}. Make sure Tally is running with a company "
            "open, and that the XML/HTTP port is enabled (F1 → Settings → Advanced Configuration)."
        )
    return _ok(info)


@router.post("/tally/connect")
async def connect_tally(body: dict | None = None, db: AsyncSession = Depends(get_db)):
    host = (body or {}).get("host") or settings.tally_host
    port = int((body or {}).get("port") or settings.tally_port)
    conn = TallyConnection(host, port)
    result = await conn.test()
    if not result:
        await record_error(
            source="tally.connect",
            message=f"Tally not reachable at {host}:{port}",
            detail="Ensure Tally is running with a company loaded and the XML/HTTP interface enabled.",
            level="WARNING",
        )
        raise TallyConnectionError(
            f"Tally did not respond at {host}:{port}. Make sure Tally is running with a company "
            "open, and that the XML/HTTP port is enabled (F1 → Settings → Advanced Configuration)."
        )

    # On a successful connection, pull the company list from Tally and auto-import
    # any companies we don't already track, so the user doesn't have to add them by hand.
    detected = await TallyDetector(host, port).detect()
    tally_version = (detected or {}).get("adapter", "PRIME")

    tally_companies = await conn.get_companies()
    if not tally_companies:
        raw = (conn.last_raw_response or "").strip()
        await record_error(
            source="tally.connect",
            message="Connected to Tally but the company list came back empty",
            detail=(
                "Tally accepted the request but returned no company names, so nothing could be "
                "auto-imported. Usual cause: no company is open in Tally, or the XML-port reply "
                f"uses an unrecognised format. Raw Tally response (first 800 chars): {raw[:800]!r}"
            ),
            level="WARNING",
        )
    imported, existing = [], []
    for c in tally_companies:
        name = (c.get("name") or "").strip()
        if not name:
            continue
        _, created = await ensure_company(db, name, tally_version)
        (imported if created else existing).append(name)
    await db.commit()

    # Report what we already hold locally so the user can see their past uploads
    # survived reconnecting. Nothing here is deleted on connect — companies,
    # uploads, transactions and vouchers are all preserved.
    companies = (await db.execute(select(Company))).scalars().all()
    data_summary = []
    for c in companies:
        file_count = (
            await db.execute(select(func.count(UploadedFile.id)).where(UploadedFile.company_id == c.id))
        ).scalar() or 0
        tx_count = (
            await db.execute(
                select(func.count(Transaction.id)).where(
                    Transaction.file_id.in_(select(UploadedFile.id).where(UploadedFile.company_id == c.id))
                )
            )
        ).scalar() or 0
        voucher_count = (
            await db.execute(select(func.count(Voucher.id)).where(Voucher.company_id == c.id))
        ).scalar() or 0
        data_summary.append({
            "company_id": c.id,
            "company_name": c.company_name,
            "tally_version": c.tally_version or "PRIME",
            "files": file_count,
            "transactions": tx_count,
            "vouchers": voucher_count,
        })

    return _ok({
        "connected": True,
        "host": host,
        "port": port,
        "product": (detected or {}).get("product"),
        "version": (detected or {}).get("version"),
        "companies": [c.get("name") for c in tally_companies if c.get("name")],
        "imported": imported,
        "existing": existing,
        "data_summary": data_summary,
    })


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

    company_name = None
    target_company_id = company_id or (vouchers[0].company_id if vouchers else None)
    if target_company_id:
        company = (await db.execute(select(Company).where(Company.id == target_company_id))).scalar_one_or_none()
        company_name = company.company_name if company else None

    ledgers = None
    if include_masters and vouchers:
        used_names = {e.ledger_name for v in vouchers for e in v.entries}
        l_stmt = select(Ledger).where(
            Ledger.ledger_name.in_(used_names),
            Ledger.parent_group.isnot(None),
            Ledger.parent_group != "",
        )
        if target_company_id:
            l_stmt = l_stmt.where(Ledger.company_id == target_company_id)
        ledgers = (await db.execute(l_stmt)).scalars().all()

    if tally_version == "ERP9":
        from app.integrations.tally.erp9 import templates
        xml_content = templates.voucher_import_xml(vouchers, company_name=company_name)
    else:
        from app.integrations.tally.prime import templates
        xml_content = templates.voucher_import_xml(vouchers, ledgers=ledgers, company_name=company_name)

    return Response(
        content=xml_content,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="tallybridge_{tally_version.lower()}_vouchers.xml"'},
    )


@router.post("/tally/import")
async def import_vouchers(body: dict, db: AsyncSession = Depends(get_db)):
    tally_version = body.get("tally_version", "PRIME")
    voucher_ids   = body.get("voucher_ids", [])
    company_id    = body.get("company_id")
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
    elif company_id:
        stmt = stmt.where(Voucher.company_id == company_id)
    result = await db.execute(stmt)
    matched = result.unique().scalars().all()

    # Skip anything already accepted by Tally so a retried / resumed push can
    # never post the same voucher twice. This is what makes a restart after
    # navigating away safe: only not-yet-imported vouchers are re-sent.
    vouchers = [v for v in matched if v.import_status != "IMPORTED"]
    skipped_count = len(matched) - len(vouchers)

    # Resolve the target company name so the import hits the right company in Tally
    # (sends <SVCURRENTCOMPANY>, and spans the batch dates via <SVFROMDATE>/<SVTODATE>).
    company_name = None
    target_company_id = company_id or (vouchers[0].company_id if vouchers else None)
    if target_company_id:
        company = (await db.execute(select(Company).where(Company.id == target_company_id))).scalar_one_or_none()
        company_name = company.company_name if company else None

    # A company can only be targeted if it is loaded/open in Tally. If it is not,
    # Tally ignores <SVCURRENTCOMPANY> and posts into whichever company is open, so
    # warn the user rather than mis-posting silently.
    company_warning = None
    if company_name and not dry_run and vouchers:
        try:
            open_names = {(c.get("name") or "").strip().lower() for c in await adapter.get_companies()}
        except Exception:
            open_names = set()
        if open_names and company_name.strip().lower() not in open_names:
            company_warning = (
                f"'{company_name}' is not currently open in Tally. Tally can only post into a company "
                "that is loaded — open that exact company in Tally, then retry. Until then the vouchers "
                "may be posted into whichever company is open."
            )

    batch_id = str(uuid.uuid4())
    errors: list[str] = []
    # Per-voucher outcome, so a client pushing several vouchers in one request can
    # still mark each row's status exactly (not just an aggregate count).
    results: list[dict] = []

    if not dry_run and vouchers:
        # Collect the ledgers referenced by the batch so any genuinely missing
        # ledger masters can be created in Tally before the vouchers are pushed.
        # IMPORTANT: never send ACTION="Create" for ledgers that already exist
        # in Tally — Tally treats it as an overwrite and can change an existing
        # bank account's group (e.g. to Indirect Expenses).
        used_names = {e.ledger_name for v in vouchers for e in v.entries}
        ledgers = []
        if used_names:
            l_stmt = select(Ledger).where(Ledger.ledger_name.in_(used_names))
            if target_company_id:
                l_stmt = l_stmt.where(Ledger.company_id == target_company_id)
            ledgers = (await db.execute(l_stmt)).scalars().all()

        if ledgers and company_name:
            try:
                existing_tally_ledgers = await adapter.get_ledgers(company_name)
            except Exception:
                existing_tally_ledgers = []
            # Only create masters when Tally returned its existing ledger list;
            # if the lookup failed or came back empty, skip master creation so
            # we never overwrite existing Tally ledger groups.
            missing_ledgers = (
                _filter_missing_ledgers(ledgers, existing_tally_ledgers)
                if existing_tally_ledgers
                else []
            )
            if missing_ledgers:
                try:
                    await adapter.create_ledgers(missing_ledgers, company_name=company_name)
                except Exception:
                    # Non-fatal: if a ledger is genuinely missing, the voucher
                    # that needs it will report the problem below.
                    pass

        # Push one voucher at a time so each voucher's status reflects its own
        # Tally result. Pushing the whole batch at once only yields aggregate
        # counts, which would mark every voucher FAILED as soon as one fails.
        imported = 0
        failed   = 0
        for v in vouchers:
            # Name the voucher before pushing so Tally stores a voucher number.
            # Without one Tally refuses any later XML delete ("Cannot delete
            # unnamed object: VOUCHER!") and the Revert action can never work.
            if not v.voucher_number:
                v.voucher_number = _make_voucher_number(v)
            try:
                response = await adapter.import_vouchers([v], company_name=company_name)
            except Exception as exc:
                reason = (
                    f"Tally at {host}:{port} did not respond. Make sure Tally is running with a company "
                    "open and the XML/HTTP port is enabled (F1 → Settings → Advanced Configuration), then retry."
                )
                # Tally is unreachable — the vouchers not yet pushed cannot succeed
                # either. Vouchers already imported in this batch keep their status.
                for pending in vouchers:
                    if pending.import_batch_id == batch_id:
                        continue
                    pending.import_status   = "FAILED"
                    pending.import_batch_id = batch_id
                    db.add(ImportLog(voucher_id=pending.id, tally_response=reason, import_status="FAILED"))
                    failed += 1
                await db.commit()
                await record_error(
                    source="tally.import",
                    message="Push to Tally failed: Tally did not respond",
                    detail=f"{reason}\nTechnical detail: {type(exc).__name__}: {exc}\nBatch {batch_id} · {len(vouchers)} voucher(s)",
                    level="ERROR",
                )
                raise TallyConnectionError(reason)

            voucher_errors = response.get("errors") or []
            if response.get("success"):
                v.import_status = "IMPORTED"
                imported += 1
            else:
                v.import_status = "FAILED"
                failed += 1
                hint = _tally_error_hint(voucher_errors)
                detail = "; ".join(voucher_errors) or "Tally rejected this voucher."
                if hint:
                    detail = f"{hint} {detail}"
                label = v.voucher_number or v.narration or v.id
                errors.append(f"{label}: {detail}")
            v.import_batch_id = batch_id
            results.append({"voucher_id": v.id, "status": v.import_status})
            db.add(ImportLog(voucher_id=v.id, tally_response=str(response), import_status=v.import_status))

        if company_warning:
            errors = [company_warning, *errors]

        if failed > 0:
            await record_error(
                source="tally.import",
                message=f"Tally rejected {failed} of {len(vouchers)} voucher(s)",
                detail="\n".join(errors),
                level="ERROR",
            )
        elif company_warning:
            await record_error(
                source="tally.import",
                message="Vouchers may have posted into the wrong Tally company",
                detail=company_warning,
                level="WARNING",
            )
        await db.commit()
    else:
        imported, failed = len(vouchers), 0

    return _ok({
        "import_batch_id": batch_id,
        "status": "DRY_RUN_COMPLETE" if dry_run else "COMPLETE",
        "submitted_count": len(vouchers),
        "skipped_count": skipped_count,
        "imported_count": imported,
        "failed_count": failed,
        "errors": errors,
        "results": results,
    })


@router.post("/tally/check-duplicates")
async def check_duplicates(body: dict, db: AsyncSession = Depends(get_db)):
    """Check whether any voucher about to be pushed already exists in Tally.

    An entry counts as a duplicate when Tally already holds a voucher with the
    same date, the same party ledger and the exact same amount. The check is
    best-effort: if Tally is unreachable or the export fails, `checked` is False
    and the push proceeds unchanged.
    """
    tally_version = body.get("tally_version", "PRIME")
    voucher_ids   = body.get("voucher_ids", [])
    company_id    = body.get("company_id")
    host          = body.get("host") or settings.tally_host
    port          = int(body.get("port") or settings.tally_port)

    if tally_version == "PRIME":
        from app.integrations.tally.prime.xml_adapter import TallyPrimeXMLAdapter
        adapter = TallyPrimeXMLAdapter(host, port)
    else:
        from app.integrations.tally.erp9.xml_adapter import TallyERP9XMLAdapter
        adapter = TallyERP9XMLAdapter(host, port)

    stmt = select(Voucher).where(Voucher.approval_status == "APPROVED")
    if voucher_ids:
        stmt = stmt.where(Voucher.id.in_(voucher_ids))
    elif company_id:
        stmt = stmt.where(Voucher.company_id == company_id)
    vouchers = [
        v for v in (await db.execute(stmt)).unique().scalars().all()
        if v.import_status != "IMPORTED"
    ]

    if not vouchers:
        return _ok({"duplicate_ids": [], "details": {}, "count": 0, "checked": False})

    company_name = None
    target_company_id = company_id or vouchers[0].company_id
    if target_company_id:
        company = (await db.execute(select(Company).where(Company.id == target_company_id))).scalar_one_or_none()
        company_name = company.company_name if company else None

    dates = sorted(d for d in (duplicates.normalise_date(v.voucher_date) for v in vouchers) if len(d) == 8)
    if not dates:
        return _ok({"duplicate_ids": [], "details": {}, "count": 0, "checked": False})

    try:
        raw = await adapter.export_vouchers(company_name, dates[0], dates[-1])
        existing = duplicates.parse_existing_vouchers(raw)
    except Exception as exc:
        await record_error(
            source="tally.duplicates",
            message="Duplicate check skipped: could not read existing vouchers from Tally",
            detail=f"{type(exc).__name__}: {exc}",
            level="WARNING",
        )
        return _ok({"duplicate_ids": [], "details": {}, "count": 0, "checked": False})

    duplicate_ids, details = duplicates.find_duplicates(vouchers, existing)
    return _ok({
        "duplicate_ids": duplicate_ids,
        "details":       details,
        "count":         len(duplicate_ids),
        "checked":       True,
    })


@router.post("/tally/revert")
async def revert_vouchers(body: dict, db: AsyncSession = Depends(get_db)):
    """Undo a push: ask Tally to remove the given vouchers and reset their local
    status back to PENDING so they can be reviewed or corrected and re-pushed.

    Vouchers are pushed with a stable <REMOTEID> (our voucher id), so Tally can
    locate the exact entry to remove — leaving no stray entry that a later push
    would then duplicate.
    """
    tally_version = body.get("tally_version", "PRIME")
    voucher_ids   = body.get("voucher_ids", [])
    company_id    = body.get("company_id")
    host          = body.get("host") or settings.tally_host
    port          = int(body.get("port") or settings.tally_port)

    if tally_version == "PRIME":
        from app.integrations.tally.prime.xml_adapter import TallyPrimeXMLAdapter
        adapter = TallyPrimeXMLAdapter(host, port)
    else:
        from app.integrations.tally.erp9.xml_adapter import TallyERP9XMLAdapter
        adapter = TallyERP9XMLAdapter(host, port)

    stmt = select(Voucher)
    if voucher_ids:
        stmt = stmt.where(Voucher.id.in_(voucher_ids))
    elif company_id:
        stmt = stmt.where(Voucher.company_id == company_id, Voucher.import_status == "IMPORTED")
    else:
        stmt = stmt.where(Voucher.import_status == "IMPORTED")
    result = await db.execute(stmt)
    vouchers = result.unique().scalars().all()

    company_name = None
    target_company_id = company_id or (vouchers[0].company_id if vouchers else None)
    if target_company_id:
        company = (await db.execute(select(Company).where(Company.id == target_company_id))).scalar_one_or_none()
        company_name = company.company_name if company else None

    reverted = 0
    failed   = 0
    errors: list[str] = []
    tally_down = False

    for v in vouchers:
        ok = False
        if not tally_down:
            try:
                response = await adapter.delete_vouchers([v], company_name=company_name)
                ok = bool(response.get("success"))
                if not ok:
                    voucher_errors = response.get("errors") or []
                    hint = _tally_error_hint(voucher_errors)
                    detail = "; ".join(voucher_errors) or "Tally did not confirm the deletion."
                    if hint:
                        detail = f"{hint} {detail}"
                    label = v.voucher_number or v.narration or v.id
                    errors.append(f"{label}: {detail}")
            except Exception as exc:
                tally_down = True
                errors.append(
                    "Could not reach Tally to remove the entries. Make sure Tally is running with "
                    "the company open and the XML/HTTP port enabled, then try again."
                )
                await record_error(
                    source="tally.revert",
                    message="Revert failed: Tally did not respond",
                    detail=f"Technical detail: {type(exc).__name__}: {exc}\nVoucher {v.id}",
                    level="ERROR",
                )

        # Release the local "imported" marker so the voucher can be corrected
        # and re-pushed — re-pushes are idempotent via <REMOTEID>. The batch id
        # is kept so the original import stays visible in the History page.
        v.import_status = "PENDING"
        db.add(ImportLog(voucher_id=v.id, tally_response='{"action": "REVERT"}', import_status="REVERTED"))
        if ok:
            reverted += 1
        else:
            failed += 1

    await db.commit()

    # Revert failures are a normal 200 response, so they are not caught by the
    # global handler — record them explicitly so they show on the Logs page.
    if failed > 0:
        await record_error(
            source="tally.revert",
            message=f"Revert: {failed} of {len(vouchers)} voucher(s) could not be removed from Tally",
            detail="\n".join(errors) or "Tally rejected the delete request.",
            level="ERROR",
        )

    return _ok({
        "reverted_count":  reverted,
        "failed_count":    failed,
        "submitted_count": len(vouchers),
        "errors":          errors,
    })


@router.get("/tally/imports")
async def list_imports(company_id: str | None = None, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(ImportLog, Voucher)
        .join(Voucher, ImportLog.voucher_id == Voucher.id)
        .where(ImportLog.import_status != "REVERTED")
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
