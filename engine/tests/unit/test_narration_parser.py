"""Unit tests — narration parser"""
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
