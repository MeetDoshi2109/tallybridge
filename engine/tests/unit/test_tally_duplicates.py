"""Unit tests — Tally duplicate detection for voucher pushes."""
from unittest.mock import MagicMock

from app.integrations.tally import duplicates


def _entry(ledger, debit=0, credit=0):
    e = MagicMock()
    e.ledger_name = ledger
    e.debit_paise = debit
    e.credit_paise = credit
    return e


def _voucher(voucher_id="v1", date="2026-12-15"):
    v = MagicMock()
    v.id = voucher_id
    v.voucher_date = date
    v.entries = [
        _entry("Amazon Expenses", debit=120000),
        _entry("HDFC Bank", credit=120000),
    ]
    return v


EXISTING_XML = """
<ENVELOPE>
  <BODY><DATA><COLLECTION>
    <VOUCHER VCHTYPE="Payment">
      <DATE>20261215</DATE>
      <AMOUNT>1200.00</AMOUNT>
      <PARTYLEDGERNAME></PARTYLEDGERNAME>
      <ALLLEDGERENTRIES.LIST>
        <LEDGERNAME>Amazon Expenses</LEDGERNAME>
        <AMOUNT>1200.00</AMOUNT>
      </ALLLEDGERENTRIES.LIST>
      <ALLLEDGERENTRIES.LIST>
        <LEDGERNAME>HDFC Bank</LEDGERNAME>
        <AMOUNT>-1200.00</AMOUNT>
      </ALLLEDGERENTRIES.LIST>
    </VOUCHER>
  </COLLECTION></DATA></BODY>
</ENVELOPE>
"""


def test_normalise_date_variants():
    assert duplicates.normalise_date("2026-12-15") == "20261215"
    assert duplicates.normalise_date("15/12/2026") == "20261215"
    assert duplicates.normalise_date("20261215") == "20261215"


def test_parse_existing_vouchers_reads_ledger_lines():
    parsed = duplicates.parse_existing_vouchers(EXISTING_XML)
    assert len(parsed) == 1
    entry = parsed[0]
    assert entry["date"] == "20261215"
    assert entry["ledgers"] == {"amazon expenses", "hdfc bank"}
    # Total is derived from the (absolute) ledger-entry amounts, not the blank party.
    assert entry["amount"] == 1200.0


def test_find_duplicates_flags_matching_voucher():
    existing = duplicates.parse_existing_vouchers(EXISTING_XML)
    ids, details = duplicates.find_duplicates([_voucher()], existing)
    assert ids == ["v1"]
    assert "1,200.00" in details["v1"]


def test_find_duplicates_ignores_different_amount():
    existing = duplicates.parse_existing_vouchers(EXISTING_XML)
    other = _voucher(voucher_id="v2")
    other.entries = [_entry("Amazon Expenses", debit=50000), _entry("HDFC Bank", credit=50000)]
    ids, _ = duplicates.find_duplicates([other], existing)
    assert ids == []


def test_find_duplicates_ignores_different_date():
    existing = duplicates.parse_existing_vouchers(EXISTING_XML)
    ids, _ = duplicates.find_duplicates([_voucher(date="2026-12-16")], existing)
    assert ids == []


def test_find_duplicates_with_no_existing_entries():
    ids, details = duplicates.find_duplicates([_voucher()], [])
    assert ids == []
    assert details == {}
