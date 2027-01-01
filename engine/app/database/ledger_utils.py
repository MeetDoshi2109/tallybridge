"""Ledger de-duplication and safe upsert helpers.

A ledger must be unique per company by name (case-insensitive). Nothing used to
enforce that, so a repeated Tally sync inserted a second row for every ledger.
That made each ledger -- and every bank account -- show up twice in the UI, and
made "assign ledger" fail with ``MultipleResultsFound`` (which surfaced as the
generic "Something went wrong" 500).

Two layers now prevent it from ever happening again, for any company:
  * a unique index on ``(company_id, lower(trim(ledger_name)))``, and
  * :func:`get_or_create_ledger` -- the single entry point every code path uses
    to create a ledger, which returns the existing row on a name clash instead
    of inserting a duplicate.
"""
from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Ledger, LedgerMapping, VoucherEntry


def name_key(ledger_name: str) -> str:
    """The uniqueness key for a ledger name (matches the unique index)."""
    return (ledger_name or "").strip().lower()


async def find_ledger_by_name(db: AsyncSession, company_id: str, ledger_name: str) -> Ledger | None:
    """Case-insensitive lookup that returns a single row even if duplicates exist."""
    return (
        await db.execute(
            select(Ledger)
            .where(
                Ledger.company_id == company_id,
                func.lower(func.trim(Ledger.ledger_name)) == name_key(ledger_name),
            )
            .limit(1)
        )
    ).scalars().first()


async def dedupe_ledgers(db: AsyncSession, company_id: str) -> int:
    """Collapse duplicate ledger rows (same name, case-insensitive) into one.

    Keeps the oldest row, re-points any mapping rules / voucher entries at it and
    deletes the extras, so lists and lookups return a single entry per ledger.
    Returns the number of rows removed.
    """
    rows = (
        await db.execute(
            select(Ledger)
            .where(Ledger.company_id == company_id)
            .order_by(Ledger.created_at.asc(), Ledger.id.asc())
        )
    ).scalars().all()
    kept: dict[str, Ledger] = {}
    removed = 0
    for ledger in rows:
        key = name_key(ledger.ledger_name)
        keeper = kept.get(key)
        if keeper is None:
            kept[key] = ledger
            continue
        await db.execute(
            update(LedgerMapping).where(LedgerMapping.ledger_id == ledger.id).values(ledger_id=keeper.id)
        )
        await db.execute(
            update(VoucherEntry).where(VoucherEntry.ledger_id == ledger.id).values(ledger_id=keeper.id)
        )
        await db.delete(ledger)
        removed += 1
    return removed


async def get_or_create_ledger(
    db: AsyncSession,
    company_id: str,
    ledger_name: str,
    parent_group: str | None = None,
) -> Ledger:
    """Return the company's ledger with this name, creating it only if absent.

    Safe under concurrent writers: the insert runs inside a savepoint, so if the
    unique index rejects a duplicate created by another request the existing row
    is simply re-fetched instead of raising.
    """
    name = (ledger_name or "").strip()
    if not name:
        raise ValueError("ledger_name is required")

    found = await find_ledger_by_name(db, company_id, name)
    if found is not None:
        if parent_group and found.parent_group != parent_group:
            found.parent_group = parent_group
        return found

    ledger = Ledger(company_id=company_id, ledger_name=name, parent_group=parent_group)
    try:
        async with db.begin_nested():
            db.add(ledger)
    except IntegrityError:
        # Lost a race: another writer inserted the same name first. Use theirs.
        found = await find_ledger_by_name(db, company_id, name)
        if found is not None:
            return found
        raise
    return ledger
