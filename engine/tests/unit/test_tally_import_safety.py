"""Regression tests — protect existing Tally ledger groups & fix Dr/Cr signs.

Covers two critical Tally import bugs:
1. Sending <LEDGER ACTION="Create"> for ledgers that already exist in Tally
   (or defaulting a missing parent_group to "Indirect Expenses") caused Tally to
   overwrite existing Bank Accounts' group to "Indirect Expenses" and zero out
   their opening balance.
2. Voucher XML emitted positive <AMOUNT> for Debit (ISDEEMEDPOSITIVE=Yes) and
   negative <AMOUNT> for Credit (ISDEEMEDPOSITIVE=No), which is the opposite of
   Tally's sign convention and flipped every entry's debit/credit side.
"""
from types import SimpleNamespace
import xml.etree.ElementTree as ET

from app.api.routes.tally import _filter_missing_ledgers
from app.integrations.tally.erp9 import templates as erp9
from app.integrations.tally.prime import templates as prime
from app.integrations.tally.prime.json_adapter import TallyPrimeJSONAdapter


def _voucher(voucher_type="Payment"):
    return SimpleNamespace(
        id="v-1",
        voucher_type=voucher_type,
        voucher_date="2026-12-15",
        voucher_number="TB-V1",
        narration="Test payment",
        entries=[
            SimpleNamespace(ledger_name="Office Expenses", debit_paise=125050, credit_paise=0),
            SimpleNamespace(ledger_name="HDFC Bank", debit_paise=0, credit_paise=125050),
        ],
    )


def _entry_map(xml_str: str) -> dict[str, tuple[str, str]]:
    root = ET.fromstring(xml_str)
    out: dict[str, tuple[str, str]] = {}
    for el in root.findall(".//ALLLEDGERENTRIES.LIST"):
        name = el.findtext("LEDGERNAME") or ""
        deemed = el.findtext("ISDEEMEDPOSITIVE") or ""
        amount = el.findtext("AMOUNT") or ""
        out[name] = (deemed, amount)
    return out


def test_filter_missing_ledgers_skips_existing_bank_accounts():
    local = [
        SimpleNamespace(ledger_name="HDFC Bank", parent_group="Bank Accounts"),
        SimpleNamespace(ledger_name="SBI Bank", parent_group="Indirect Expenses"),
        SimpleNamespace(ledger_name="No Group Ledger", parent_group=""),
        SimpleNamespace(ledger_name="New Vendor", parent_group="Sundry Creditors"),
        SimpleNamespace(ledger_name="new vendor", parent_group="Sundry Creditors"),
    ]
    existing_in_tally = [
        {"ledger_name": "  hdfc bank ", "parent_group": "Bank Accounts"},
        {"ledger_name": "SBI Bank", "parent_group": "Bank Accounts"},
    ]
    missing = _filter_missing_ledgers(local, existing_in_tally)
    assert [l.ledger_name for l in missing] == ["New Vendor"]


def test_prime_ledger_master_xml_never_defaults_to_indirect_expenses_or_zero_balance():
    ledgers = [
        SimpleNamespace(ledger_name="HDFC Bank", parent_group=None),
        SimpleNamespace(ledger_name="Empty Group", parent_group="   "),
        SimpleNamespace(ledger_name="New Vendor", parent_group="Sundry Creditors"),
    ]
    xml_str = prime.ledger_master_xml(ledgers, company_name="Acme")
    assert "HDFC Bank" not in xml_str
    assert "Empty Group" not in xml_str
    assert "Indirect Expenses" not in xml_str
    assert "OPENINGBALANCE" not in xml_str
    assert "New Vendor" in xml_str
    assert "Sundry Creditors" in xml_str


def test_prime_voucher_import_xml_omits_empty_all_masters_block():
    xml_str = prime.voucher_import_xml([_voucher()], ledgers=None, company_name="Acme")
    assert "All Masters" not in xml_str
    xml_str2 = prime.voucher_import_xml(
        [_voucher()],
        ledgers=[SimpleNamespace(ledger_name="HDFC Bank", parent_group="")],
        company_name="Acme",
    )
    assert "All Masters" not in xml_str2


def test_prime_voucher_xml_uses_tally_debit_credit_signs():
    xml_str = prime.voucher_import_xml([_voucher()], company_name="Acme")
    entries = _entry_map(xml_str)
    # Tally convention: Debit (Yes) is negative, Credit (No) is positive
    assert entries["Office Expenses"] == ("Yes", "-1250.50")
    assert entries["HDFC Bank"] == ("No", "1250.50")


def test_erp9_voucher_xml_uses_tally_debit_credit_signs():
    xml_str = erp9.voucher_import_xml([_voucher()], company_name="Acme")
    entries = _entry_map(xml_str)
    assert entries["Office Expenses"] == ("Yes", "-1250.50")
    assert entries["HDFC Bank"] == ("No", "1250.50")


def test_json_adapter_uses_tally_debit_credit_signs():
    adapter = TallyPrimeJSONAdapter()
    payload = adapter._voucher_payload(_voucher())
    by_name = {e["ledgername"]: e for e in payload["ledgerentries"]}
    assert by_name["Office Expenses"]["isdeemedpositive"] is True
    assert by_name["Office Expenses"]["amount"] == -1250.5
    assert by_name["HDFC Bank"]["isdeemedpositive"] is False
    assert by_name["HDFC Bank"]["amount"] == 1250.5
