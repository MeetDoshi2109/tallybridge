"""
Detects whether Tally is running and identifies product + version.
Sends a minimal XML request and reads the response header.
"""
import logging
import httpx

from app.integrations.tally.connection import COMPANIES_XML, COMPANIES_XML_LEGACY

logger = logging.getLogger(__name__)


class TallyDetector:
    def __init__(self, host: str = "127.0.0.1", port: int = 9000):
        self.host = host
        self.port = port
        self.url  = f"http://{host}:{port}"

    async def detect(self) -> dict | None:
        # TallyPrime answers the modern Collection export; Tally.ERP 9 answers the
        # legacy report export. Ask with the request each product understands — the
        # legacy request sent to TallyPrime is ignored and comes back as an empty
        # HTTP 200, which previously made Prime look like ERP 9.
        async with httpx.AsyncClient(timeout=5.0) as client:
            for request, info in (
                (COMPANIES_XML,        {"product": "TallyPrime",  "adapter": "PRIME"}),
                (COMPANIES_XML_LEGACY, {"product": "Tally.ERP 9", "adapter": "ERP9"}),
            ):
                try:
                    resp = await client.post(
                        self.url,
                        content=request.encode("utf-8"),
                        headers={"Content-Type": "text/xml; charset=utf-8"},
                    )
                except Exception as exc:
                    logger.debug("Tally not reachable: %s", exc)
                    continue

                if resp.status_code != 200:
                    continue

                version_header = resp.headers.get("x-tally-version")
                if version_header:
                    return {"product": "TallyPrime", "version": version_header, "adapter": "PRIME"}

                body = (resp.text or "").upper()
                if "<ENVELOPE" in body or "<COMPANY" in body:
                    return {**info, "version": "unknown"}

        return None
