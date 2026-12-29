"""
Low-level HTTP transport for Tally XML/JSON requests.
"""
import html
import logging
import re
import httpx

logger = logging.getLogger(__name__)

# Primary request: TallyPrime-style Collection export of Company masters.
# Returns <COMPANY NAME="..."> elements (with a <NAME> child).
COMPANIES_XML = """<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Collection</TYPE>
    <ID>List of Companies</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <COLLECTION NAME="List of Companies" ISMODIFY="No">
            <TYPE>Company</TYPE>
            <NATIVEMETHOD>Name</NATIVEMETHOD>
          </COLLECTION>
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""

# Fallback: classic "List of Companies" report export (works on Tally.ERP 9 too).
COMPANIES_XML_LEGACY = """<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>List of Companies</REPORTNAME>
        <STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""


class TallyConnection:
    def __init__(self, host: str = "127.0.0.1", port: int = 9000, timeout: float = 10.0):
        self.base_url = f"http://{host}:{port}"
        self.timeout  = timeout
        # Kept so the caller can surface the raw Tally body when the company
        # list comes back empty (the usual cause of "companies didn't show up").
        self.last_raw_response: str = ""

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
        # Try the modern Collection request first, then fall back to the classic
        # report export. Log the raw response when a request yields nothing so the
        # cause is visible on the Logs page.
        for label, request in (("collection", COMPANIES_XML), ("report", COMPANIES_XML_LEGACY)):
            try:
                xml = await self.post_xml(request)
            except Exception as exc:
                logger.error("get_companies (%s) request failed: %s", label, exc)
                continue
            self.last_raw_response = xml or ""
            companies = self._parse_companies(xml or "")
            if companies:
                return companies
            logger.warning("get_companies (%s) parsed 0 companies. Raw response: %s", label, (xml or "")[:600])
        return []

    def _parse_companies(self, xml: str) -> list[dict]:
        """Extract company names from a Tally 'List of Companies' response.

        Tally's response shape varies between Prime and ERP 9 (and by request):
        it can be a COLLECTION of <COMPANY NAME=".."> elements, blocks that carry
        the name in a child tag (<BASICCOMPANYNAME>/<COMPANYNAME>/<NAME>), or bare
        name tags. Handle all of them and de-duplicate.
        """
        def clean(value: str) -> str:
            return html.unescape(re.sub(r"\s+", " ", value or "")).strip()

        names: list[str] = []

        # 1) <COMPANY ...> ... </COMPANY> blocks — prefer a child name tag, else the NAME attribute.
        for attrs, inner in re.findall(r"<COMPANY(\s[^>]*)?>(.*?)</COMPANY>", xml, re.IGNORECASE | re.DOTALL):
            child = re.search(
                r"<(BASICCOMPANYNAME|COMPANYNAME|NAME)\b[^>]*>(.*?)</\1>",
                inner, re.IGNORECASE | re.DOTALL,
            )
            if child:
                names.append(clean(re.sub(r"<[^>]+>", "", child.group(2))))
            else:
                attr = re.search(r'NAME\s*=\s*"([^"]*)"', attrs or "", re.IGNORECASE)
                if attr:
                    names.append(clean(attr.group(1)))

        # 2) Attribute-only / self-closing company tags: <COMPANY NAME=".." />
        if not names:
            for attrs in re.findall(r"<COMPANY(\s[^>]*)?/?>", xml, re.IGNORECASE):
                attr = re.search(r'NAME\s*=\s*"([^"]*)"', attrs or "", re.IGNORECASE)
                if attr:
                    names.append(clean(attr.group(1)))

        # 3) Bare name tags (Prime/ERP 9 sometimes return these directly).
        if not names:
            for tag in ("BASICCOMPANYNAME", "COMPANYNAME", "COMPANYCONNECTNAME"):
                for value in re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", xml, re.IGNORECASE | re.DOTALL):
                    names.append(clean(value))

        # 4) Report-style export (Tally's default 'List of Companies' form) → <DSPDISPNAME>.
        if not names:
            for value in re.findall(r"<DSPDISPNAME\b[^>]*>(.*?)</DSPDISPNAME>", xml, re.IGNORECASE | re.DOTALL):
                names.append(clean(re.sub(r"<[^>]+>", "", value)))

        seen: set[str] = set()
        companies: list[dict] = []
        for name in names:
            if name and name.lower() not in seen:
                seen.add(name.lower())
                companies.append({"name": name})
        return companies
