# TallyBridge

**Intelligent accounting automation for TallyPrime and Tally.ERP 9**

TallyBridge is a Windows desktop application that converts financial documents (bank statements, Excel files, CSVs) into accounting vouchers compatible with TallyPrime and Tally.ERP 9.

---

## Architecture

| Layer | Technology |
|---|---|
| Desktop UI | Electron + React + Tailwind CSS |
| Local API | Python + FastAPI |
| Database | SQLite + SQLAlchemy + Alembic |
| Integration | Tally XML (baseline), JSON (TallyPrime 7.0+) |
| AI | Ledger classification and narration parsing |
| Cloud | Optional — licence, backup, sync |

---

## Project Structure

```
tallybridge/
├── apps/
│   ├── desktop/        # Electron + React frontend
│   └── cloud-api/      # Optional cloud service
├── engine/             # Python FastAPI accounting engine
├── shared/             # Contracts, schemas, constants
├── infrastructure/     # Docker, installers, scripts
└── docs/               # Technical documentation
```

---

## Workflows

**Workflow A — Bank Statement to Tally**
Import PDF/Excel/CSV bank statements → extract transactions → suggest ledgers → generate vouchers → import into Tally.

**Workflow B — Excel Accounting to Tally**
Upload accounting Excel → map columns → validate entries → generate vouchers → import into Tally.

---

## Getting Started (Website)

### Quick Start (Single Server)

```powershell
.\start_web.ps1
```

Then open **http://127.0.0.1:8765** in your browser. Interactive API docs are at **http://127.0.0.1:8765/docs**.

### Development Mode (Two Terminals)

```bash
# Terminal 1 — FastAPI backend
cd engine
venv\Scripts\activate
uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload

# Terminal 2 — React web frontend (proxies /api to :8765)
cd apps/web
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

### Legacy Desktop Setup

### Prerequisites

- Windows 10 or Windows 11
- Node.js 18+
- Python 3.11+
- TallyPrime or Tally.ERP 9 installed locally (optional — XML export works without Tally running)

### Desktop Setup

```bash
cd apps/desktop
npm install
npm run dev
```

### Engine Setup

```bash
cd engine
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

---

## Tally Integration

TallyBridge uses XML as the baseline integration format for both TallyPrime and Tally.ERP 9. JSON integration is available as an optional adapter for TallyPrime Release 7.0 and above.

Reference documentation:
- [TallyPrime XML Integration](https://help.tallysolutions.com/xml-integration/)
- [Tally.ERP 9 XML Integration](https://help.tallysolutions.com/article/DeveloperReference/integration-capabilities/using_XML_interface.htm)
- [TallyPrime JSON Integration](https://help.tallysolutions.com/tally-prime-integration-using-json-1/)

---

## Version

**TallyBridge v1.0** — Architecture finalised, Windows desktop, Hybrid application.

---

## License

See [LICENSE](./LICENSE)
