"""
Integration tests — Tally XML template correctness.
Validates that generated XML is well-formed and contains required elements.
"""
import xml.etree.ElementTree as ET
import pytest
from unittest.mock import MagicMock
from app.integrations.tally.prime import templates as prime_templates
from app.integrations.tally.erp9  import templates as erp9_templates


def _mock_voucher(voucher_type="Payment", date="2026-12-15", narration="Test payment"):
    entry_dr = MagicMock()
    entry_dr.ledger_name  = "Amazon Expenses"
    entry_dr.debit_paise  = 120000
    entry_dr.credit_paise = 0

    entry_cr = MagicMock()
    entry_cr.ledger_name  = "HDFC Bank"
    entry_cr.debit_paise  = 0
    entry_cr.credit_paise = 120000

    v = MagicMock()
    v.voucher_type = voucher_type
    v.voucher_date = date
    v.narration    = narration
    v.entries      = [entry_dr, entry_cr]
    return v


def test_prime_voucher_import_xml_is_valid():
    xml_str = prime_templates.voucher_import_xml([_mock_voucher()])
    root = ET.fromstring(xml_str)   # raises if malformed
    assert root.tag == "ENVELOPE"


def test_prime_xml_contains_import_data():
    xml_str = prime_templates.voucher_import_xml([_mock_voucher()])
    assert "IMPORTDATA" in xml_str
    assert "VOUCHER" in xml_str
    assert "Amazon Expenses" in xml_str
    assert "HDFC Bank" in xml_str


def test_prime_xml_date_format():
    """TallyPrime expects date in YYYYMMDD (no dashes)"""
    xml_str = prime_templates.voucher_import_xml([_mock_voucher(date="2026-12-15")])
    assert "20261215" in xml_str
    assert "2026-12-15" not in xml_str


def test_erp9_voucher_import_xml_is_valid():
    xml_str = erp9_templates.voucher_import_xml([_mock_voucher()])
    root = ET.fromstring(xml_str)
    assert root.tag == "ENVELOPE"


def test_erp9_xml_has_objview_attribute():
    """ERP 9 vouchers require OBJVIEW='Accounting Voucher View'"""
    xml_str = erp9_templates.voucher_import_xml([_mock_voucher()])
    assert "Accounting Voucher View" in xml_str


def test_xml_escaping():
    """Special characters in narration must be escaped"""
    v = _mock_voucher(narration="AT&T payment <Dec> 2026")
    xml_str = prime_templates.voucher_import_xml([v])
    assert "&amp;" in xml_str or "AT" in xml_str   # & must be escaped
    root = ET.fromstring(xml_str)   # still valid XML after escaping
    assert root is not None


def test_prime_ledger_export_xml_is_valid():
    xml_str = prime_templates.ledger_export_xml("Test Company")
    root = ET.fromstring(xml_str)
    assert root.tag == "ENVELOPE"
    assert "Test Company" in xml_str


def test_erp9_ledger_export_xml_is_valid():
    xml_str = erp9_templates.ledger_export_xml("Test Company")
    root = ET.fromstring(xml_str)
    assert root.tag == "ENVELOPE"
