# TallyBridge Architecture

## Overview

TallyBridge is a Windows desktop hybrid application. The UI runs inside Electron (React + Tailwind). All accounting logic runs in a local Python FastAPI service. The two communicate over authenticated localhost HTTP.

```
┌─────────────────────────────────────────────┐
│  Electron + React (renderer)                │
│  Dashboard / Import / Transactions /        │
│  Ledger Mapping / Vouchers / Settings       │
└───────────────┬─────────────────────────────┘
                │ IPC + localhost HTTP (127.0.0.1:8765)
┌───────────────▼─────────────────────────────┐
│  Python FastAPI Engine                      │
│  Document → Transaction → Voucher pipeline  │
│  SQLite (aiosqlite + SQLAlchemy)            │
└───────────────┬─────────────────────────────┘
                │ XML / JSON over HTTP
┌───────────────▼─────────────────────────────┐
│  TallyPrime / Tally.ERP 9 (localhost:9000)  │
└─────────────────────────────────────────────┘
```

## Key principles

1. **Accounting logic is UI-independent.** All debit/credit rules live in the engine, never in React components.
2. **Tally integration is decoupled from voucher generation.** The voucher engine produces standard objects; adapters handle XML/JSON translation.
3. **Every financial record is traceable** from source document through transaction to voucher to Tally import log.
4. **Imports are idempotent.** Duplicate detection runs on every file and every voucher batch.
5. **Core processing works offline.** Cloud services are purely optional.

## Module responsibilities

| Module | Responsibility |
|---|---|
| `document_parser` | PDF / Excel / CSV extraction |
| `bank_detection` | Bank identification + column normalisation |
| `transaction_engine` | Date normalisation, paise arithmetic, dedup |
| `ledger_mapping` | 3-stage: exact → rule → fuzzy |
| `voucher_engine` | Double-entry voucher generation, balance check |
| `integrations/tally` | Version-aware XML / JSON adapters |
| `reconciliation` | Bank transaction ↔ Tally voucher matching |
| `ai` | Keyword classifier + narration parser |
| `workers` | Background document processing jobs |
