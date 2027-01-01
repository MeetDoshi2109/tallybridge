"""
TallyPrime XML adapter.
XML envelope structure follows TallyPrime import specification.
Reference: https://help.tallysolutions.com/xml-integration/
"""
from app.integrations.tally.base_adapter import TallyAdapter, parse_ledgers
from app.integrations.tally.connection import TallyConnection
from app.integrations.tally.response_handler import TallyResponseHandler
from app.integrations.tally.prime import templates


class TallyPrimeXMLAdapter(TallyAdapter):

    def __init__(self, host: str = "127.0.0.1", port: int = 9000):
        super().__init__(host, port)
        self._conn    = TallyConnection(host, port)
        self._handler = TallyResponseHandler()

    async def detect_version(self) -> dict | None:
        from app.integrations.tally.detector import TallyDetector
        return await TallyDetector(self.host, self.port).detect()

    async def connect(self) -> bool:
        return await self._conn.test()

    async def get_companies(self) -> list[dict]:
        return await self._conn.get_companies()

    async def get_ledgers(self, company_name: str) -> list[dict]:
        # Try the Collection export first, then the classic report. If every
        # request errored (Tally unreachable / port closed) re-raise so the API
        # can show a connection message instead of "no ledgers".
        last_exc: Exception | None = None
        last_xml = ""
        for request in (templates.ledger_export_xml, templates.ledger_export_xml_report):
            try:
                resp = await self._conn.post_xml(request(company_name))
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                continue
            last_xml = resp or ""
            ledgers = parse_ledgers(last_xml)
            if ledgers:
                return ledgers
        if last_exc is not None and not last_xml:
            raise last_exc
        return parse_ledgers(last_xml)

    async def import_vouchers(
        self,
        vouchers: list,
        ledgers: list | None = None,
        company_name: str | None = None,
    ) -> dict:
        xml = templates.voucher_import_xml(vouchers, ledgers=ledgers, company_name=company_name)
        resp = await self._conn.post_xml(xml)
        return self._handler.parse_import_response(resp)

    async def create_ledgers(self, ledgers: list, company_name: str | None = None) -> dict:
        if not ledgers:
            return {}
        xml = templates.ledger_master_xml(ledgers, company_name=company_name)
        resp = await self._conn.post_xml(xml)
        return self._handler.parse_import_response(resp)

    async def delete_vouchers(self, vouchers: list, company_name: str | None = None) -> dict:
        if not vouchers:
            return {}
        xml = templates.voucher_delete_xml(vouchers, company_name=company_name)
        resp = await self._conn.post_xml(xml)
        return self._handler.parse_import_response(resp)

    async def export_vouchers(self, company_name: str | None, from_date: str, to_date: str) -> str:
        xml = templates.vouchers_export_xml(company_name, from_date, to_date)
        return await self._conn.post_xml(xml)

    async def parse_response(self, response_text: str) -> dict:
        return self._handler.parse_import_response(response_text)
