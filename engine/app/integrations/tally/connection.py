"""
Low-level HTTP transport for Tally XML/JSON requests.
"""
import logging
import httpx

logger = logging.getLogger(__name__)

COMPANIES_XML = """<ENVELOPE>
  <HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC><REPORTNAME>List of Companies</REPORTNAME></REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""


class TallyConnection:
    def __init__(self, host: str = "127.0.0.1", port: int = 9000, timeout: float = 10.0):
        self.base_url = f"http://{host}:{port}"
        self.timeout  = timeout

    async def post_xml(self, xml: str) -> str:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                self.base_url,
                content=xml.encode("utf-8"),
                headers={"Content-Type": "text/xml; charset=utf-8"},
            )
            resp.raise_for_status()
            return resp.text

    async def test(self) -> bool:
        try:
            await self.post_xml(COMPANIES_XML)
            return True
        except Exception as exc:
            logger.warning("Tally connection test failed: %s", exc)
            return False

    async def get_companies(self) -> list[dict]:
        try:
            xml = await self.post_xml(COMPANIES_XML)
            return self._parse_companies(xml)
        except Exception as exc:
            logger.error("get_companies failed: %s", exc)
            return []

    def _parse_companies(self, xml: str) -> list[dict]:
        """Very small parser — production version uses a proper XML library."""
        import re
        names = re.findall(r"<BASICCOMPANYNAME[^>]*>(.*?)</BASICCOMPANYNAME>", xml, re.IGNORECASE)
        return [{"name": n.strip()} for n in names]
