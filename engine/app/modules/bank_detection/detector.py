"""
Bank detector — identifies which Indian bank a statement belongs to
and routes to the appropriate parser template.
"""
import re
import logging

logger = logging.getLogger(__name__)

BANK_SIGNATURES = {
    "HDFC":   ["hdfc bank", "hdfcbank"],
    "ICICI":  ["icici bank"],
    "SBI":    ["state bank of india", "sbi"],
    "AXIS":   ["axis bank"],
    "KOTAK":  ["kotak mahindra", "kotak bank"],
    "BOB":    ["bank of baroda"],
    "PNB":    ["punjab national bank", "pnb"],
    "IDFC":   ["idfc first bank", "idfc bank"],
}


class BankDetector:

    def detect(self, text: str) -> str:
        """Return bank code or 'GENERIC'."""
        lower = text.lower()
        for bank, signatures in BANK_SIGNATURES.items():
            if any(sig in lower for sig in signatures):
                logger.info("Detected bank: %s", bank)
                return bank
        return "GENERIC"
