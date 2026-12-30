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
    return f"""<VOUCHER VCHTYPE="{_esc(v.voucher_type)}" ACTION="Delete" OBJVIEW="Accounting Voucher View">
      <DATE>{_tally_date(v.voucher_date)}</DATE>
      <VOUCHERTYPENAME>{_esc(v.voucher_type)}</VOUCHERTYPENAME>
      <REMOTEID>{_esc(v.id)}</REMOTEID>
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
        amount     = debit_amt if debit_amt > 0 else -credit_amt
        entries_xml += f"""
        <ALLLEDGERENTRIES.LIST>
          <LEDGERNAME>{_esc(entry.ledger_name)}</LEDGERNAME>
          <ISDEEMEDPOSITIVE>{'Yes' if debit_amt > 0 else 'No'}</ISDEEMEDPOSITIVE>
          <AMOUNT>{amount:.2f}</AMOUNT>
        </ALLLEDGERENTRIES.LIST>"""

    return f"""<VOUCHER VCHTYPE="{_esc(v.voucher_type)}" ACTION="Create" OBJVIEW="Accounting Voucher View">
      <DATE>{_tally_date(v.voucher_date)}</DATE>
      <VOUCHERTYPENAME>{_esc(v.voucher_type)}</VOUCHERTYPENAME>
      <REMOTEID>{_esc(v.id)}</REMOTEID>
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
