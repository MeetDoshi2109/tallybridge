"""Unit tests — narration parser"""
import re

import pytest
from app.ai.narration_parser import parse_narration


@pytest.mark.parametrize("narration,expected_mode,has_counterparty", [
    ("UPI/AMAZON PAY/9876543210",  "UPI",   True),
    ("NEFT/HDFC0001234/REF98765",  "NEFT",  False),
    ("IMPS/987654321098",          "IMPS",  False),
    ("RTGS/AXISBANK/CORP001",      "RTGS",  False),
    ("CHQ NO 001234",              "CHQ",   False),
    ("ATM WITHDRAWAL SEC 15",      "ATM",   False),
    ("SOME RANDOM DESCRIPTION",    "OTHER", False),
])
def test_payment_modes(narration, expected_mode, has_counterparty):
    result = parse_narration(narration)
    assert result.payment_mode == expected_mode
    if has_counterparty:
        assert result.counterparty is not None


def test_upi_extracts_counterparty():
    result = parse_narration("UPI/SWIGGY INDIA/9876543210")
    assert result.payment_mode == "UPI"
    assert result.counterparty is not None


def test_cleaned_text_not_empty():
    result = parse_narration("NEFT/SALARY CREDIT/DEC2026")
    assert len(result.cleaned) > 0


# ---------------------------------------------------------------------------
# Regression: a trailing "DD/MM/YY" date must never be read as the counterparty.
# Previously every HDFC row ending in "…/26" collapsed into "Bank Payment to 26".
# ---------------------------------------------------------------------------
DATE_SUFFIXED_NARRATIONS = [
    "FDTHROUGHNET-50301427047150:VJINSTRUM NBNKGEVBEVBNDVLP 01/10/26",
    "NEFTCR-SBIN0000404-VJINSTRUMENTS-VJIN SBIN126274280356 01/10/26",
    "SELF-CHQPAID-KARANJA 0000000000000163 14/10/26",
    "031026I049915970DPO2728030837555CGST 0000071026172229 07/10/26",
    "S0701FOREIGNBANKCHARGES 102BC09263030006 04/11/26",
    "ADVANCEPAYMENTOFIMPORTBILL-102BC0926 102BC09263030006 30/10/26",
    "INW241126I049900596USD7100.0@91.0 0000301126225410 30/11/26",
]


@pytest.mark.parametrize("narration", DATE_SUFFIXED_NARRATIONS)
def test_date_suffix_never_becomes_counterparty(narration):
    result = parse_narration(narration, debit_paise=100)
    assert result.counterparty != "26"
    assert not result.cleaned.endswith(" to 26")
    assert not result.cleaned.endswith(" from 26")


@pytest.mark.parametrize("narration,is_credit,expected_mode,expected_cleaned", [
    # Special / statutory / fee categories
    ("031026I049915970DPO2728030837555CGST 0000071026172229 07/10/26",
     False, "TAX", "GST / Bank Tax Charges"),
    ("S0701FOREIGNBANKCHARGES 102BC09263030006 04/11/26",
     False, "CHARGES", "Bank Charges"),
    ("FDREDEEMPRINCIPAL-50300588213384/2 000000000000000 07/10/26",
     True,  "OTHER", "Fixed Deposit"),
    ("INW241126I049900596USD7100.0@91.0 0000301126225410 30/11/26",
     True,  "OTHER", "Foreign Remittance Received"),
    ("ADVANCEPAYMENTOFIMPORTBILL-102BC0926 102BC09263030006 30/10/26",
     False, "OTHER", "Advance Payment / Import Bill"),
    ("BY CASH", True, "CASH", "Cash Deposit"),
    ("Int on FD/RD", True, "INTEREST", "Bank Interest Received"),
    ("IMPS Chg Jan", False, "CHARGES", "Bank Charges"),
    ("09/04/2025 UPI/DR/546527259053/Ayush", False, "UPI", "UPI Payment to Ayush"),
    ("UPI/RAHUL", False, "UPI", "UPI Payment to Rahul"),
    ("MMT/IMPS/6285125", False, "IMPS", "IMPS Payment 6285125"),
    # "Txn Amt. … Charges. 17.41/NEFT/…/Party" must stay a transfer, not a charge
    ("TRANSFER TO 89634006896 Txn Amt. 2,00,000.00 Charges. 17.41/NEFT/ICIC/"
     "IDIBN52026040837405980/AASHA ME/ /Fund Transfer /BRANCH : SHYAM CHOWK AMRAVATI",
     False, "NEFT", "NEFT Payment to Aasha"),
    ("TRANSFER FROM 97167000125 NEFT/UTIB/UTIBN62026093006222876/GOOGLE IND/"
     "/BRANCH : MUMBAI FORT",
     True,  "NEFT", "NEFT Receipt from Google Ind"),
    ("TO TRANSFER-INB NEFT UTR NO: SBIN526274322929- Vivek Deoda HDFC New",
     False, "NEFT", "NEFT Payment to Vivek Deoda New"),
    ("NEFT ASHIRWAD MEDICALS 50200058143402 HDFC0000001 HDFCN520260401811689",
     True,  "NEFT", "NEFT Receipt from Ashirwad Medicals"),
    ("FDC LIMITED", False, "OTHER", "Bank Payment to Fdc"),
    ("SELF-CHQPAID-KARANJA 0000000000000163 14/10/26",
     False, "CHQ", "Cheque Payment to Karanja"),
])
def test_real_bank_formats(narration, is_credit, expected_mode, expected_cleaned):
    result = parse_narration(
        narration,
        debit_paise=0 if is_credit else 100,
        credit_paise=100 if is_credit else 0,
    )
    assert result.payment_mode == expected_mode
    assert result.cleaned == expected_cleaned


def test_unattributable_rows_do_not_collapse():
    """Two distinct rows with no identifiable party must not share a group key."""
    a = parse_narration("BIL/INFT/FGQ64675", credit_paise=100)
    b = parse_narration("BIL/INFT/FGQ64799", credit_paise=100)
    assert a.cleaned != b.cleaned


# ---------------------------------------------------------------------------
# Regression: the generic fallback must not leak the transaction date back into
# the label (previously rows like "21/04/2025 NACH00000000002146" grouped by the
# date, splitting one payee into a dozen per-date buckets).
# ---------------------------------------------------------------------------
FALLBACK_NARRATIONS = [
    "21/04/2025 NACH00000000002146",
    "28/04/2025 NACH00000000002146",
    "27/03/2026 NACH00000000002146",
    "14/04/2025 411555",
    "02/05/2025 SBIYA25122221705673069475",
]


@pytest.mark.parametrize("narration", FALLBACK_NARRATIONS)
def test_fallback_never_reintroduces_date(narration):
    cleaned = parse_narration(narration, debit_paise=100).cleaned
    assert re.search(r"\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}", cleaned) is None
    assert "/20" not in cleaned


def test_fallback_groups_ignore_the_date():
    a = parse_narration("21/04/2025 NACH00000000002146", debit_paise=100)
    b = parse_narration("28/04/2025 NACH00000000002146", debit_paise=100)
    assert a.cleaned == b.cleaned
