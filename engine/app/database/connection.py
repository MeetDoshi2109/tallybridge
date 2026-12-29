"""
SQLAlchemy async engine and session factory for SQLite.
"""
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

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    """Create all tables on first run and seed starter company/ledgers if empty."""
    from sqlalchemy import select
    from app.database import models  # noqa: F401 — registers models with Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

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
                session.add(models.Ledger(company_id=company.id, ledger_name=name, parent_group=group))
            await session.commit()


async def get_db():
    """FastAPI dependency — yields an async DB session."""
    async with AsyncSessionLocal() as session:
        yield session
