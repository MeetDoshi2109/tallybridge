"""
TallyPrime JSON adapter — available from TallyPrime Release 7.0 only.
Do NOT use for Tally.ERP 9.
Reference: https://help.tallysolutions.com/tally-prime-integration-using-json-1/
"""
import logging
import httpx
from app.integrations.tally.base_adapter import TallyAdapter

logger = logging.getLogger(__name__)


class TallyPrimeJSONAdapter(TallyAdapter):
    """
    JSON integration for TallyPrime 7.0+.
    Falls back gracefully if the endpoint returns non-JSON (older release).
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 9000):
        super().__init__(host, port)
        self._json_url = f"http://{host}:{port}/api"

    async def detect_version(self) -> dict | None:
        from app.integrations.tally.detector import TallyDetector
        return await TallyDetector(self.host, self.port).detect()

    async def connect(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self._json_url}/1/master/ledger")
                return resp.status_code < 500
        except Exception:
            return False

    async def get_companies(self) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{self._json_url}/1/collection/company")
                resp.raise_for_status()
                data = resp.json()
                return [{"name": c.get("name", "")} for c in data.get("data", [])]
        except Exception as exc:
            logger.error("JSON get_companies failed: %s", exc)
            return []

    async def get_ledgers(self, company_name: str) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{self._json_url}/1/master/ledger")
                resp.raise_for_status()
                data = resp.json()
                return [{"ledger_name": l.get("name", ""), "parent_group": l.get("parent", "")}
                        for l in data.get("data", [])]
        except Exception as exc:
            logger.error("JSON get_ledgers failed: %s", exc)
            return []

    async def import_vouchers(self, vouchers: list) -> dict:
        payload = {"data": [self._voucher_payload(v) for v in vouchers]}
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(f"{self._json_url}/1/voucher", json=payload)
                resp.raise_for_status()
                return self._parse_json_response(resp.json())
        except Exception as exc:
            logger.error("JSON import_vouchers failed: %s", exc)
            return {"success": False, "imported_count": 0, "failed_count": len(vouchers), "errors": [str(exc)]}

    async def parse_response(self, response_text: str) -> dict:
        import json
        try:
            return self._parse_json_response(json.loads(response_text))
        except Exception:
            return {"success": False, "imported_count": 0, "failed_count": 0, "errors": ["Invalid JSON response"]}

    def _voucher_payload(self, v) -> dict:
        return {
            "date":        v.voucher_date,
            "vouchertype": v.voucher_type,
            "narration":   v.narration or "",
            "ledgerentries": [
                {
                    "ledgername":       e.ledger_name,
                    "isdeemedpositive": e.debit_paise > 0,
                    "amount":           (e.credit_paise - e.debit_paise) / 100,
                }
                for e in v.entries
            ],
        }

    def _parse_json_response(self, data: dict) -> dict:
        status  = data.get("status", "")
        success = status.lower() == "success"
        return {
            "success":        success,
            "imported_count": data.get("created", 0) + data.get("altered", 0),
            "failed_count":   data.get("skipped", 0),
            "errors":         data.get("errors", []),
        }
