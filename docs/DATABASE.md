# Database Design

## Engine: SQLite via SQLAlchemy (async) + Alembic

### Amount storage

All monetary values are stored as **integer paise** (1 rupee = 100 paise).  
Never use floating-point for financial amounts.

```python
# Correct
debit_paise = Column(Integer, default=0)   # 1200 means ₹12.00

# Wrong — never do this
debit_amount = Column(Float)
```

### Core tables

| Table | Key columns |
|---|---|
| users | id, name, email, password_hash, role |
| organisations | id, name |
| companies | id, organisation_id, company_name, tally_version |
| tally_connections | id, company_id, endpoint, adapter_type, status |
| bank_accounts | id, company_id, bank_name, account_alias |
| uploaded_files | id, company_id, filename, file_type, source_type, file_hash, status |
| processing_jobs | id, file_id, job_type, status, error_message |
| transactions | id, file_id, narration, debit_paise, credit_paise, idempotency_key |
| ledgers | id, company_id, ledger_name, parent_group, tally_guid |
| ledger_mappings | id, company_id, narration_pattern, ledger_id, confidence |
| vouchers | id, company_id, voucher_type, voucher_date, approval_status, import_status |
| voucher_entries | id, voucher_id, ledger_id, ledger_name, debit_paise, credit_paise |
| import_logs | id, voucher_id, tally_response, import_status |
| reconciliations | id, transaction_id, matched_voucher_id, status |
| audit_logs | id, user_id, action, entity_type, entity_id |

### Idempotency

Every transaction and voucher has an `idempotency_key` (SHA-256 of key fields).  
The duplicate detector checks this before inserting — same file imported twice produces zero duplicates.

### Migrations

Alembic manages schema migrations. Config in `engine/app/database/migrations/env.py`.

```powershell
# Generate a migration
cd engine
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head
```
