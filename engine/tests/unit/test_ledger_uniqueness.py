"""Regression tests — a ledger is unique per company by name.

Historically nothing enforced that, so a repeated Tally sync inserted a second
row for every ledger. That made each ledger (and every bank account) appear
twice and made "assign ledger" fail with ``MultipleResultsFound`` — which the
API surfaced as the generic "Something went wrong" 500. These tests lock in the
two guarantees that prevent it from ever happening again, for any company:

  * the unique index on ``(company_id, lower(trim(ledger_name)))``, and
  * ``get_or_create_ledger`` — the single entry point every code path uses.
"""
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.database.ledger_utils import (
    dedupe_ledgers,
    find_ledger_by_name,
    get_or_create_ledger,
)
from app.database.models import Company, Ledger, LedgerMapping, Organisation


async def _make_company(db, name: str = "Test Co") -> Company:
    org = Organisation(name="Test Org")
    db.add(org)
    await db.flush()
    company = Company(organisation_id=org.id, company_name=name, tally_version="PRIME")
    db.add(company)
    await db.flush()
    return company


async def _count(db, company_id: str) -> int:
    return (
        await db.execute(select(func.count(Ledger.id)).where(Ledger.company_id == company_id))
    ).scalar() or 0


async def test_get_or_create_ledger_is_idempotent(db_session):
    """Repeated creates with the same name (any case/whitespace) yield ONE row."""
    company = await _make_company(db_session)

    first = await get_or_create_ledger(db_session, company.id, "HDFC Bank", "Bank Accounts")
    second = await get_or_create_ledger(db_session, company.id, "  hdfc bank ", "Bank Accounts")
    await db_session.commit()

    assert first.id == second.id
    assert await _count(db_session, company.id) == 1


async def test_get_or_create_ledger_keeps_parent_group_in_sync(db_session):
    company = await _make_company(db_session)
    await get_or_create_ledger(db_session, company.id, "Rent Expense", "Indirect Expenses")
    updated = await get_or_create_ledger(db_session, company.id, "Rent Expense", "Direct Expenses")
    await db_session.commit()

    assert updated.parent_group == "Direct Expenses"
    assert await _count(db_session, company.id) == 1


async def test_unique_index_rejects_a_duplicate_row(db_session):
    """The DB itself refuses a second row for the same company + name."""
    company = await _make_company(db_session)
    db_session.add(Ledger(company_id=company.id, ledger_name="Cash"))
    await db_session.commit()

    db_session.add(Ledger(company_id=company.id, ledger_name="cash"))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_duplicates_are_scoped_per_company(db_session):
    """Two different companies may each have a ledger with the same name."""
    a = await _make_company(db_session, "Company A")
    b = await _make_company(db_session, "Company B")
    await get_or_create_ledger(db_session, a.id, "Cash")
    await get_or_create_ledger(db_session, b.id, "Cash")
    await db_session.commit()

    assert await _count(db_session, a.id) == 1
    assert await _count(db_session, b.id) == 1


async def test_dedupe_collapses_legacy_duplicates_and_repoints_mappings(db_session):
    """A pre-existing database (no index yet) is cleaned up by dedupe_ledgers."""
    company = await _make_company(db_session)

    # Simulate a legacy database that predates the unique index.
    await db_session.execute(text("DROP INDEX idx_ledger_company_name"))
    await db_session.commit()

    keeper = Ledger(company_id=company.id, ledger_name="Rent Expense")
    duplicate = Ledger(company_id=company.id, ledger_name="rent expense")
    db_session.add_all([keeper, duplicate])
    await db_session.flush()
    db_session.add(
        LedgerMapping(
            company_id=company.id,
            narration_pattern="RENT",
            ledger_id=duplicate.id,
            confidence=100,
        )
    )
    await db_session.commit()

    removed = await dedupe_ledgers(db_session, company.id)
    await db_session.commit()

    assert removed == 1
    assert await _count(db_session, company.id) == 1

    survivor = (
        await db_session.execute(select(Ledger).where(Ledger.company_id == company.id))
    ).scalars().first()
    # Read the raw column so a stale identity-mapped object can't mask the result.
    mapping_ledger_id = (
        await db_session.execute(select(LedgerMapping.ledger_id))
    ).scalar_one()
    assert mapping_ledger_id == survivor.id
    assert await find_ledger_by_name(db_session, company.id, "RENT EXPENSE") is not None
