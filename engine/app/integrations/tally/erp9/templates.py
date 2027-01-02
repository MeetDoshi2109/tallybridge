"""
Tally.ERP 9 XML request templates.
ERP 9 envelope structure differs from TallyPrime — keep them separate.
"""
import re
from datetime import datetime
from typing import Any

DATE_INPUT_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y",
    "%Y/%m/%d", "%d %b %Y", "%d %B %Y",
)


def ledger_export_xml(company_name: str) -> str:
    """Primary ledger export: a Collection of Ledger masters (Tally.ERP 9)."""
    return f"""<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Collection</TYPE>
    <ID>TBAllLedgers</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
        <SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <COLLECTION NAME="TBAllLedgers" ISMODIFY="No">
            <TYPE>Ledger</TYPE>
            <NATIVEMETHOD>Name</NATIVEMETHOD>
            <NATIVEMETHOD>Parent</NATIVEMETHOD>
          </COLLECTION>
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""


def ledger_export_xml_report(company_name: str) -> str:
    """Fallback ledger export: the classic "List of Accounts" report."""
    return f"""<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Data</TYPE>
    <ID>List of Accounts</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>
      </STATICVARIABLES>
    </DESC>
  </BODY>
</ENVELOPE>"""


def vouchers_export_xml(company_name: str | None, from_date: str, to_date: str) -> str:
    """
    Export the vouchers already present in Tally for a date range.

    Used to warn the user before a push would create a duplicate entry. The
    fingerprint an entry needs is its date, its ledger lines and its amount.
    The ledger lines are requested (AllLedgerEntries) rather than PartyLedgerName
    because Tally's <PARTYLEDGERNAME> is frequently blank in a Collection export.
    """
    company_var = f"<SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>" if company_name else ""
    return f"""<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Collection</TYPE>
    <ID>TBExistingVouchers</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
        {company_var}
        <SVFROMDATE>{from_date}</SVFROMDATE>
        <SVTODATE>{to_date}</SVTODATE>
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <COLLECTION NAME="TBExistingVouchers" ISMODIFY="No">
            <TYPE>Voucher</TYPE>
            <NATIVEMETHOD>Date</NATIVEMETHOD>
            <NATIVEMETHOD>VoucherTypeName</NATIVEMETHOD>
            <NATIVEMETHOD>Amount</NATIVEMETHOD>
            <NATIVEMETHOD>PartyLedgerName</NATIVEMETHOD>
            <NATIVEMETHOD>AllLedgerEntries</NATIVEMETHOD>
          </COLLECTION>
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""


def voucher_import_xml(vouchers: list, company_name: str | None = None) -> str:
    entries_xml = "\n".join(_voucher_xml(v) for v in vouchers)
    static_vars = (
        f"<STATICVARIABLES><SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>"
        f"{_period_vars(vouchers)}</STATICVARIABLES>"
        if company_name else ""
    )
    return f"""<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Import</TALLYREQUEST>
    <TYPE>Data</TYPE>
    <ID>Vouchers</ID>
  </HEADER>
  <BODY>
    <DESC>
      {static_vars}
    </DESC>
    <DATA>
      <TALLYMESSAGE>
        {entries_xml}
      </TALLYMESSAGE>
    </DATA>
  </BODY>
</ENVELOPE>"""


def voucher_delete_xml(vouchers: list, company_name: str | None = None) -> str:
    """Delete vouchers from Tally.ERP 9 by their <REMOTEID> (see the "Revert" action)."""
    static_vars = (
        f"<STATICVARIABLES><SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>"
        f"{_period_vars(vouchers)}</STATICVARIABLES>"
        if company_name else ""
    )
    entries_xml = "\n".join(_voucher_delete_item(v) for v in vouchers)
    return f"""<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Import</TALLYREQUEST>
    <TYPE>Data</TYPE>
    <ID>Vouchers</ID>
  </HEADER>
  <BODY>
    <DESC>
      {static_vars}
    </DESC>
    <DATA>
      <TALLYMESSAGE>
        {entries_xml}
      </TALLYMESSAGE>
    </DATA>
  </BODY>
</ENVELOPE>"""


def _voucher_delete_item(v: Any) -> str:
    # Tally deletes a voucher by its NAME (voucher number); a numberless voucher
    # is refused ("Cannot delete unnamed object"). Emit the number as the
    # documented TAGNAME/TAGVALUE address and as a <VOUCHERNUMBER> child, and keep
    # <REMOTEID> as a secondary handle for vouchers imported with one.
    number = getattr(v, "voucher_number", None)
    tag_attr   = f' TAGNAME="Voucher Number" TAGVALUE="{_esc(number)}"' if number else ""
    number_xml = f"\n      <VOUCHERNUMBER>{_esc(number)}</VOUCHERNUMBER>" if number else ""
    return f"""<VOUCHER VCHTYPE="{_esc(v.voucher_type)}" ACTION="Delete" OBJVIEW="Accounting Voucher View"{tag_attr}>
      <DATE>{_tally_date(v.voucher_date)}</DATE>
      <VOUCHERTYPENAME>{_esc(v.voucher_type)}</VOUCHERTYPENAME>
      <REMOTEID>{_esc(v.id)}</REMOTEID>{number_xml}
    </VOUCHER>"""


def _period_vars(vouchers: list) -> str:
    dates = sorted(d for d in (_tally_date(v.voucher_date) for v in vouchers) if len(d) == 8)
    if not dates:
        return ""
    return f"<SVFROMDATE>{dates[0]}</SVFROMDATE><SVTODATE>{dates[-1]}</SVTODATE>"


def _voucher_xml(v: Any) -> str:
    entries_xml = ""
    for entry in v.entries:
        debit_amt  = entry.debit_paise / 100
        credit_amt = entry.credit_paise / 100
        # Tally.ERP 9 XML sign convention: Debit (ISDEEMEDPOSITIVE=Yes) MUST be
        # negative; Credit (ISDEEMEDPOSITIVE=No) MUST be positive.
        is_debit   = debit_amt > 0
        amount     = -debit_amt if is_debit else credit_amt
        entries_xml += f"""
        <ALLLEDGERENTRIES.LIST>
          <LEDGERNAME>{_esc(entry.ledger_name)}</LEDGERNAME>
          <ISDEEMEDPOSITIVE>{'Yes' if is_debit else 'No'}</ISDEEMEDPOSITIVE>
          <AMOUNT>{amount:.2f}</AMOUNT>
        </ALLLEDGERENTRIES.LIST>"""

    # Send the voucher number so Tally stores a *named* voucher. Tally's XML
    # delete locates a voucher by name, so an unnamed voucher (documented error
    # "Cannot delete unnamed object: VOUCHER!") can never be removed by Revert.
    number = getattr(v, "voucher_number", None)
    number_xml = f"\n      <VOUCHERNUMBER>{_esc(number)}</VOUCHERNUMBER>" if number else ""

    return f"""<VOUCHER VCHTYPE="{_esc(v.voucher_type)}" ACTION="Create" OBJVIEW="Accounting Voucher View">
      <DATE>{_tally_date(v.voucher_date)}</DATE>
      <VOUCHERTYPENAME>{_esc(v.voucher_type)}</VOUCHERTYPENAME>
      <REMOTEID>{_esc(v.id)}</REMOTEID>{number_xml}
      <NARRATION>{_esc(v.narration or '')}</NARRATION>
      {entries_xml}
    </VOUCHER>"""


def _tally_date(value) -> str:
    """Normalise assorted date inputs to Tally's YYYYMMDD format."""
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    s = s.split("T")[0].split(" ")[0]
    if re.fullmatch(r"\d{8}", s):
        return s
    for fmt in DATE_INPUT_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y%m%d")
        except ValueError:
            continue
    return re.sub(r"\D", "", s)


def _esc(text: str) -> str:
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))
