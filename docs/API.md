# API Reference

All endpoints are served by the local FastAPI engine at `http://127.0.0.1:8765/api/v1`.
Every request must carry the session token in the `Authorization: Bearer <token>` header.

## Standard response envelope

```json
{ "success": true,  "data": {},   "error": null,                                      "request_id": "req_001" }
{ "success": false, "data": null, "error": { "code": "NOT_FOUND", "message": "..." }, "request_id": "req_002" }
```

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET  | /health | Engine status |
| POST | /files/upload | Upload document (multipart) |
| GET  | /files | List uploaded files |
| GET  | /files/{id} | File details |
| POST | /files/{id}/process | Start extraction job |
| GET  | /jobs/{id} | Job status |
| GET  | /transactions | List transactions |
| PATCH | /transactions/{id} | Edit transaction |
| POST | /transactions/bulk-review | Approve / reject in bulk |
| GET  | /ledgers | List ledgers |
| POST | /ledgers/sync | Sync ledgers from Tally |
| GET  | /mappings | List ledger mapping rules |
| POST | /mappings | Create mapping rule |
| POST | /vouchers/generate | Generate vouchers from transactions |
| GET  | /vouchers | List vouchers |
| PATCH | /vouchers/{id} | Edit voucher |
| POST | /vouchers/{id}/approve | Approve voucher |
| POST | /tally/detect | Detect Tally instance |
| POST | /tally/connect | Test Tally connection |
| GET  | /tally/companies | List Tally companies |
| POST | /tally/import | Import approved vouchers into Tally |
| GET  | /tally/imports/{batch_id} | Import batch result |
| POST | /reconciliation/run | Run reconciliation |
| GET  | /reconciliation | Reconciliation results |
| POST | /backup | Create local backup |

## Example: upload a bank statement

```bash
curl -X POST http://127.0.0.1:8765/api/v1/files/upload \
  -H "Authorization: Bearer <token>" \
  -F "file=@hdfc_dec.pdf" \
  -F "company_id=company_001" \
  -F "source_type=BANK_STATEMENT"
```

## Example: import vouchers into TallyPrime

```bash
curl -X POST http://127.0.0.1:8765/api/v1/tally/import \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"company_id":"company_001","tally_version":"PRIME","voucher_ids":["v1","v2"],"dry_run":false}'
```

**Important:** Always read `imported_count` and `failed_count` from the response body.
An HTTP 200 from Tally does not mean every voucher was imported successfully.
