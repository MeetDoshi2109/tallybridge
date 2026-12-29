"""Unit tests — TallyResponseHandler"""
import pytest
from app.integrations.tally.response_handler import TallyResponseHandler


@pytest.fixture
def handler():
    return TallyResponseHandler()


SUCCESSFUL_RESPONSE = """
<IMPORTRESULT>
  <CREATED>2</CREATED>
  <ALTERED>0</ALTERED>
  <DELETED>0</DELETED>
  <SKIPPED>0</SKIPPED>
</IMPORTRESULT>
"""

PARTIAL_FAILURE_RESPONSE = """
<IMPORTRESULT>
  <CREATED>1</CREATED>
  <ALTERED>0</ALTERED>
  <DELETED>0</DELETED>
  <SKIPPED>0</SKIPPED>
  <LINEERROR>Ledger not found: Amazon Expenses</LINEERROR>
</IMPORTRESULT>
"""

FULL_FAILURE_RESPONSE = """
<IMPORTRESULT>
  <CREATED>0</CREATED>
  <ALTERED>0</ALTERED>
  <LINEERROR>Invalid voucher date</LINEERROR>
  <LINEERROR>Ledger not found: Bank Account</LINEERROR>
</IMPORTRESULT>
"""


def test_successful_import(handler):
    result = handler.parse_import_response(SUCCESSFUL_RESPONSE)
    assert result["success"]         is True
    assert result["imported_count"]  == 2
    assert result["failed_count"]    == 0
    assert result["errors"]          == []


def test_partial_failure(handler):
    result = handler.parse_import_response(PARTIAL_FAILURE_RESPONSE)
    # Has errors — not a full success
    assert result["success"]        is False
    assert result["imported_count"] == 1
    assert result["failed_count"]   == 1
    assert len(result["errors"])    == 1


def test_full_failure(handler):
    result = handler.parse_import_response(FULL_FAILURE_RESPONSE)
    assert result["success"]        is False
    assert result["imported_count"] == 0
    assert result["failed_count"]   == 2


def test_empty_response_does_not_raise(handler):
    result = handler.parse_import_response("")
    assert isinstance(result, dict)
    assert "success" in result
