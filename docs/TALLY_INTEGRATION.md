# Tally Integration

## Strategy

XML is the baseline integration format for both TallyPrime and Tally.ERP 9.
JSON is an optional adapter for TallyPrime Release 7.0+ only.
Never assume JSON capability on ERP 9.

## Adapters

| Adapter | Class | Use when |
|---------|-------|----------|
| TallyPrime XML | `TallyPrimeXMLAdapter` | TallyPrime (all releases) |
| TallyPrime JSON | `TallyPrimeJSONAdapter` | TallyPrime ≥ Release 7.0 |
| ERP 9 XML | `TallyERP9XMLAdapter` | Tally.ERP 9 |

All three implement the same `TallyAdapter` interface:

```python
class TallyAdapter(ABC):
    async def detect_version(self) -> dict | None: ...
    async def connect(self) -> bool: ...
    async def get_companies(self) -> list[dict]: ...
    async def get_ledgers(self, company: str) -> list[dict]: ...
    async def import_vouchers(self, vouchers: list) -> dict: ...
    async def parse_response(self, response_text: str) -> dict: ...
```

## Connection workflow

1. `TallyDetector.detect()` — ping `http://127.0.0.1:9000`, read version header
2. Select adapter based on detected product + version
3. `adapter.get_companies()` — fetch active companies
4. `adapter.get_ledgers(company)` — sync ledger list to local DB
5. `adapter.import_vouchers(vouchers)` — send XML/JSON batch
6. `response_handler.parse_import_response(xml)` — read `CREATED`, `ALTERED`, `LINEERROR` counts

## Critical rule — never trust HTTP 200

Tally returns HTTP 200 even when vouchers fail to import.
Always inspect the XML response body:

```xml
<IMPORTRESULT>
  <CREATED>2</CREATED>
  <ALTERED>0</ALTERED>
  <DELETED>0</DELETED>
  <SKIPPED>0</SKIPPED>
  <LINEERROR>Ledger not found: Amazon Expenses</LINEERROR>
</IMPORTRESULT>
```

## XML envelope differences

| Field | TallyPrime | ERP 9 |
|-------|-----------|-------|
| Root request tag | `<TALLYREQUEST>Import Data</TALLYREQUEST>` | `<TALLYREQUEST>Import</TALLYREQUEST>` |
| Body wrapper | `<IMPORTDATA>` | `<DATA>` |
| Voucher attribute | `VCHTYPE="Payment"` | `VCHTYPE="Payment" OBJVIEW="Accounting Voucher View"` |

Always test both adapters against a real Tally instance before releasing.

## Reference documentation

- [TallyPrime XML integration](https://help.tallysolutions.com/xml-integration/)
- [Tally.ERP 9 XML integration](https://help.tallysolutions.com/article/DeveloperReference/integration-capabilities/using_XML_interface.htm)
- [TallyPrime JSON integration](https://help.tallysolutions.com/tally-prime-integration-using-json-1/)
- [Integration prerequisites](https://help.tallysolutions.com/pre-requisites-for-integrations/)
