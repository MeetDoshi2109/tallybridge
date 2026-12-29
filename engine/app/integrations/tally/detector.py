"""
Detects whether Tally is running and identifies product + version.
Sends a minimal XML request and reads the response header.
"""
import logging
import httpx

logger = logging.getLogger(__name__)

DETECT_XML = """<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>List of Companies</REPORTNAME>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""


class TallyDetector:
    def __init__(self, host: str = "127.0.0.1", port: int = 9000):
        self.host = host
        self.port = port
        self.url  = f"http://{host}:{port}"

    async def detect(self) -> dict | None:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(self.url, content=DETECT_XML,
                                         headers={"Content-Type": "text/xml"})
            if resp.status_code == 200:
                return self._parse_version_header(resp.headers, resp.text)
        except Exception as exc:
            logger.debug("Tally not reachable: %s", exc)
        return None

    def _parse_version_header(self, headers: dict, body: str) -> dict:
        # TallyPrime sets X-Tally-Version; ERP 9 may not — fall back to body parsing
        version_header = headers.get("x-tally-version", "")
        if version_header:
            return {"product": "TallyPrime", "version": version_header, "adapter": "PRIME"}
        if "TallyPrime" in body:
            return {"product": "TallyPrime", "version": "unknown", "adapter": "PRIME"}
        return {"product": "Tally.ERP 9", "version": "unknown", "adapter": "ERP9"}
