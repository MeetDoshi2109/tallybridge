"""
TallyPrime XML adapter.
XML envelope structure follows TallyPrime import specification.
Reference: https://help.tallysolutions.com/xml-integration/
"""
from app.integrations.tally.base_adapter import TallyAdapter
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
        xml = templates.ledger_export_xml(company_name)
        resp = await self._conn.post_xml(xml)
        return self._parse_ledgers(resp)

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

    def _parse_ledgers(self, xml: str) -> list[dict]:
        import re
        names   = re.findall(r"<NAME[^>]*>(.*?)</NAME>", xml, re.IGNORECASE)
        parents = re.findall(r"<PARENT[^>]*>(.*?)</PARENT>", xml, re.IGNORECASE)
        result  = []
        for i, name in enumerate(names):
            result.append({
                "ledger_name":  name.strip(),
                "parent_group": parents[i].strip() if i < len(parents) else "",
            })
        return result
