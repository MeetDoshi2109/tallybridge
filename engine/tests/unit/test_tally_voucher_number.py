"""Unit tests — voucher numbering on push and delete-by-name XML (Revert).

Tally's XML delete addresses a voucher by its NAME (voucher number). A voucher
pushed without a number can never be deleted over XML — Tally refuses with
"Cannot delete unnamed object: VOUCHER!" — which is exactly what the Revert
action hit. These tests pin the fix: pushes carry a stable voucher number, and
delete messages address the voucher by that number.
"""
from types import SimpleNamespace

from app.integrations.tally.erp9 import templates as erp9
from app.integrations.tally.prime import templates as prime
from app.api.routes.tally import _make_voucher_number, _tally_error_hint

VID = "a23bc034-f2ae-4c96-a249-04b1036bdd03"


def _voucher(number=None, vid=VID):
    return SimpleNamespace(
        id=vid,
        voucher_type="Payment",
        voucher_date="2026-12-15",
        voucher_number=number,
        narration="Foreign Remittance Paid",
        entries=[
            SimpleNamespace(ledger_name="Foreign Expenses", debit_paise=120000, credit_paise=0),
            SimpleNamespace(ledger_name="HDFC Bank", debit_paise=0, credit_paise=120000),
        ],
    )


def test_make_voucher_number_is_stable_and_unique():
    a = _make_voucher_number(_voucher())
    b = _make_voucher_number(_voucher())
    c = _make_voucher_number(_voucher(vid="bbbbbbbb-0000-0000-0000-000000000000"))
    assert a == b                       # deterministic, so a re-push reuses it
    assert a != c                       # different vouchers get different numbers
    assert a.startswith("TB-")


def test_prime_create_sends_voucher_number():
    xml = prime.voucher_import_xml([_voucher(number="TB-A23BC034F2")], company_name="Acme")
    assert "<VOUCHERNUMBER>TB-A23BC034F2</VOUCHERNUMBER>" in xml


def test_prime_create_without_number_omits_number_tag():
    xml = prime.voucher_import_xml([_voucher(number=None)], company_name="Acme")
    assert "<VOUCHERNUMBER>" not in xml


def test_prime_delete_addresses_by_voucher_number():
    xml = prime.voucher_delete_xml([_voucher(number="TB-A23BC034F2")], company_name="Acme")
    assert 'ACTION="Delete"' in xml
    assert 'TAGNAME="Voucher Number" TAGVALUE="TB-A23BC034F2"' in xml
    assert "<VOUCHERNUMBER>TB-A23BC034F2</VOUCHERNUMBER>" in xml
    assert f"<REMOTEID>{VID}</REMOTEID>" in xml


def test_erp9_create_sends_voucher_number():
    xml = erp9.voucher_import_xml([_voucher(number="TB-A23BC034F2")], company_name="Acme")
    assert "<VOUCHERNUMBER>TB-A23BC034F2</VOUCHERNUMBER>" in xml


def test_erp9_delete_addresses_by_voucher_number():
    xml = erp9.voucher_delete_xml([_voucher(number="TB-A23BC034F2")], company_name="Acme")
    assert 'ACTION="Delete"' in xml
    assert 'TAGNAME="Voucher Number" TAGVALUE="TB-A23BC034F2"' in xml
    assert "<VOUCHERNUMBER>TB-A23BC034F2</VOUCHERNUMBER>" in xml


def test_unnamed_object_error_gets_an_actionable_hint():
    hint = _tally_error_hint(["Cannot delete unnamed object: VOUCHER!"])
    assert hint and "Alt+D" in hint and "voucher number" in hint.lower()
