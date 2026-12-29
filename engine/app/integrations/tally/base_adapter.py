"""
Abstract base class that every Tally adapter must implement.
Keeps the accounting engine fully independent of Tally's version-specific details.
"""
from abc import ABC, abstractmethod
from typing import Any


class TallyAdapter(ABC):

    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"

    @abstractmethod
    async def detect_version(self) -> dict | None:
        """Return product name and version string, or None if unreachable."""

    @abstractmethod
    async def connect(self) -> bool:
        """Verify connectivity. Return True on success."""

    @abstractmethod
    async def get_companies(self) -> list[dict]:
        """Return list of company dicts from Tally."""

    @abstractmethod
    async def get_ledgers(self, company_name: str) -> list[dict]:
        """Return ledger list for the given Tally company."""

    @abstractmethod
    async def import_vouchers(self, vouchers: list) -> dict:
        """
        Send vouchers to Tally.
        IMPORTANT: always inspect Tally's response counts.
        Never infer success from an HTTP 200 alone.
        """

    @abstractmethod
    async def parse_response(self, response_text: str) -> dict:
        """Parse Tally's XML/JSON response into a normalised result dict."""
