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
    async def import_vouchers(
        self,
        vouchers: list,
        ledgers: list | None = None,
        company_name: str | None = None,
    ) -> dict:
        """
        Send vouchers to Tally.
        When `ledgers` is provided, ledger masters are emitted first so Tally
        auto-creates missing ledgers instead of rejecting the vouchers.
        When `company_name` is provided, the request targets that company via
        <SVCURRENTCOMPANY> and spans the batch dates via <SVFROMDATE>/<SVTODATE>.
        IMPORTANT: always inspect Tally's response counts.
        Never infer success from an HTTP 200 alone.
        """

    @abstractmethod
    async def parse_response(self, response_text: str) -> dict:
        """Parse Tally's XML/JSON response into a normalised result dict."""
