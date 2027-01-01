"""
SQLAlchemy async engine and session factory for SQLite.
"""
from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings

# Convert sqlite:/// → sqlite+aiosqlite:///
_db_url = settings.database_url.replace("sqlite:///", "sqlite+aiosqlite:///")

engine = create_async_engine(
    _db_url,
    connect_args={"check_same_thread": False},
    echo=settings.debug,
)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    """SQLite defaults (rollback journal, no busy timeout) make a second writer
    fail instantly with "database is locked" -- which is what happened when a
    background import overlapped a request. WAL lets reads run alongside the
    writer and busy_timeout makes writers wait their turn instead of erroring."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    """Create all tables on first run and seed starter company/ledgers if empty."""
    from sqlalchemy import select, text
    from app.database import models  # noqa: F401 — registers models with Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # create_all does not add columns to existing tables — patch new ones here.
        cols = {
            row[1]
            for row in (await conn.execute(text("PRAGMA table_info(uploaded_files)"))).fetchall()
        }
        if "bank_name" not in cols:
            await conn.execute(text("ALTER TABLE uploaded_files ADD COLUMN bank_name VARCHAR"))
        if "account_number" not in cols:
            await conn.execute(text("ALTER TABLE uploaded_files ADD COLUMN account_number VARCHAR"))
        if "bank_ledger" not in cols:
            await conn.execute(text("ALTER TABLE uploaded_files ADD COLUMN bank_ledger VARCHAR"))

        # processing_jobs gains granular progress columns so the UI can show a
        # real progress indicator instead of an indefinite spinner.
        jcols = {
            row[1]
            for row in (await conn.execute(text("PRAGMA table_info(processing_jobs)"))).fetchall()
        }
        if "progress" not in jcols:
            await conn.execute(text("ALTER TABLE processing_jobs ADD COLUMN progress INTEGER DEFAULT 0"))
        if "current_stage" not in jcols:
            await conn.execute(text("ALTER TABLE processing_jobs ADD COLUMN current_stage VARCHAR"))

        # vouchers.file_id lets vouchers be grouped by the upload they came from.
        vcols = {
            row[1]
            for row in (await conn.execute(text("PRAGMA table_info(vouchers)"))).fetchall()
        }
        if "file_id" not in vcols:
            await conn.execute(text("ALTER TABLE vouchers ADD COLUMN file_id VARCHAR"))

    # --- Ledger uniqueness migration ---------------------------------------
    # A ledger must be unique per company by name. Older installs could hold
    # duplicate rows (a repeated Tally sync inserted a second row per ledger),
    # which showed every ledger twice and made "assign ledger" fail. Collapse any
    # duplicates that already exist, then add the unique index so it can never
    # recur -- for any company, existing or new. Runs on every boot; harmless
    # when there is nothing to fix.
    from app.database.ledger_utils import dedupe_ledgers, get_or_create_ledger
    async with AsyncSessionLocal() as session:
        company_ids = [
            row[0]
            for row in (await session.execute(text("SELECT DISTINCT company_id FROM ledgers"))).fetchall()
        ]
        for cid in company_ids:
            await dedupe_ledgers(session, cid)
        await session.commit()

    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_ledger_company_name "
                "ON ledgers(company_id, lower(trim(ledger_name)))"
            )
        )
        # Hot-path indexes for the company-scoped list endpoints. Safe to run on
        # every boot; they only speed up reads.
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_uploaded_files_company_id ON uploaded_files(company_id)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_transactions_file_id ON transactions(file_id)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_transactions_transaction_date ON transactions(transaction_date)"))

    # Seed default organisation, company, and common Tally ledgers on first boot
    async with AsyncSessionLocal() as session:
        existing_org = (await session.execute(select(models.Organisation).limit(1))).scalar_one_or_none()
        if not existing_org:
            org = models.Organisation(name="Default Organisation")
            session.add(org)
            await session.flush()

            company = models.Company(
                organisation_id=org.id,
                company_name="Demo Enterprises Pvt Ltd",
                tally_version="PRIME",
            )
            session.add(company)
            await session.flush()

            starter_ledgers = [
                ("Bank Account", "Bank Accounts"),
                ("Cash", "Cash-in-Hand"),
                ("Salary Expense", "Indirect Expenses"),
                ("Rent Expense", "Indirect Expenses"),
                ("Bank Charges", "Indirect Expenses"),
                ("Office Expenses", "Indirect Expenses"),
                ("Electricity Expense", "Indirect Expenses"),
                ("Travel & Conveyance", "Indirect Expenses"),
                ("Food & Refreshments", "Indirect Expenses"),
                ("Online Purchases", "Purchase Accounts"),
                ("Interest Received", "Indirect Incomes"),
                ("Sales Account", "Sales Accounts"),
                ("Suspense Account", "Suspense A/c"),
            ]
            for name, group in starter_ledgers:
                await get_or_create_ledger(session, company.id, name, group)
            await session.commit()

    # Backfill vouchers.file_id for rows created before the column existed, so
    # past uploads keep their file grouping. Vouchers share their source
    # transaction's idempotency key ("vchr|<tx key>"), which is how we recover it.
    async with AsyncSessionLocal() as session:
        orphans = (
            await session.execute(
                text("SELECT id, idempotency_key FROM vouchers WHERE file_id IS NULL")
            )
        ).fetchall()
        for voucher_id, idem_key in orphans:
            if not idem_key or not str(idem_key).startswith("vchr|"):
                continue
            tx_key = str(idem_key)[len("vchr|"):]
            file_id = (
                await session.execute(
                    text("SELECT file_id FROM transactions WHERE idempotency_key = :k"),
                    {"k": tx_key},
                )
            ).scalar_one_or_none()
            if file_id:
                await session.execute(
                    text("UPDATE vouchers SET file_id = :f WHERE id = :v"),
                    {"f": file_id, "v": voucher_id},
                )
        await session.commit()


async def get_db():
    """FastAPI dependency — yields an async DB session."""
    async with AsyncSessionLocal() as session:
        yield session
