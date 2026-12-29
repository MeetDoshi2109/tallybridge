"""
Parses Tally import responses.

IMPORTANT: Tally returns a successful HTTP 200 even when vouchers fail to import.
Always read IMPORTRESULT/LASTVCHID and IMPORTRESULT/ERRORCOUNT from the XML body.
"""
import re
import logging

logger = logging.getLogger(__name__)


class TallyResponseHandler:

    def parse_import_response(self, xml: str) -> dict:
        """
        Returns:
            {
                "success": bool,
                "imported_count": int,
                "failed_count": int,
                "errors": [str],
            }
        """
        try:
            created  = int(self._extract(xml, "CREATED",  "0"))
            altered  = int(self._extract(xml, "ALTERED",  "0"))
            deleted  = int(self._extract(xml, "DELETED",  "0"))
            skipped  = int(self._extract(xml, "SKIPPED",  "0"))
            errors   = self._extract_errors(xml)

            imported_count = created + altered
            failed_count   = len(errors)

            return {
                "success":        failed_count == 0,
                "imported_count": imported_count,
                "failed_count":   failed_count,
                "created":        created,
                "altered":        altered,
                "deleted":        deleted,
                "skipped":        skipped,
                "errors":         errors,
            }
        except Exception as exc:
            logger.error("Failed to parse Tally response: %s", exc)
            return {"success": False, "imported_count": 0, "failed_count": 1,
                    "errors": [str(exc)]}

    def _extract(self, xml: str, tag: str, default: str = "") -> str:
        m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", xml, re.IGNORECASE | re.DOTALL)
        return m.group(1).strip() if m else default

    def _extract_errors(self, xml: str) -> list[str]:
        return re.findall(r"<LINEERROR[^>]*>(.*?)</LINEERROR>", xml, re.IGNORECASE | re.DOTALL)
