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

    async def create_ledgers(self, ledgers: list, company_name: str | None = None) -> dict:
        """
        Create/update ledger masters only, returning Tally's normalised response.

        Sent as a standalone request (separate from voucher import) so master
        CREATED counts never contaminate an individual voucher's result.
        Default is a no-op; adapters that support master import override this.
        """
        return {}

    async def delete_vouchers(self, vouchers: list, company_name: str | None = None) -> dict:
        """
        Remove already-imported vouchers from Tally by their identifier.

        Used by the "Revert" action so undoing a push leaves no stray entry
        behind. Default is a no-op; adapters that support delete override this.
        """
        return {}

    async def export_vouchers(self, company_name: str | None, from_date: str, to_date: str) -> str:
        """
        Export the vouchers already in Tally for [from_date, to_date] (YYYYMMDD).

        Used to warn about duplicates (same date / party / amount) before a push.
        Default is a no-op returning an empty body; adapters that support the
        export override this.
        """
        return ""

    @abstractmethod
    async def parse_response(self, response_text: str) -> dict:
        """Parse Tally's XML/JSON response into a normalised result dict."""
