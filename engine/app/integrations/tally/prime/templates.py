"""
TallyPrime XML request templates.
Each template produces a complete, valid XML envelope for TallyPrime.
"""
from typing import Any


def ledger_export_xml(company_name: str) -> str:
    return f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>List of Accounts</REPORTNAME>
        <STATICVARIABLES>
          <SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""


def voucher_import_xml(vouchers: list, ledgers: list | None = None) -> str:
    """
    Build a TallyPrime XML envelope.
    When `ledgers` is provided, emits <LEDGER ACTION="Create"> masters first
    so Tally auto-creates any missing ledgers instead of rejecting vouchers.
    """
    master_xml = ""
    if ledgers:
        master_items = []
        for l in ledgers:
            name = l.ledger_name if hasattr(l, "ledger_name") else l["ledger_name"]
            group = (l.parent_group if hasattr(l, "parent_group") else l.get("parent_group")) or "Indirect Expenses"
            master_items.append(
                f"""<TALLYMESSAGE xmlns:UDF="TallyUDF">
        <LEDGER NAME="{_esc(name)}" ACTION="Create">
          <NAME>{_esc(name)}</NAME>
          <PARENT>{_esc(group)}</PARENT>
          <OPENINGBALANCE>0.00</OPENINGBALANCE>
        </LEDGER>
      </TALLYMESSAGE>"""
            )
        master_xml = "\n      ".join(master_items)

    entries_xml = "\n".join(_voucher_xml(v) for v in vouchers)
    return f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Import Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>All Masters</REPORTNAME>
      </REQUESTDESC>
      <REQUESTDATA>
        {master_xml}
      </REQUESTDATA>
    </IMPORTDATA>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Vouchers</REPORTNAME>
      </REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          {entries_xml}
        </TALLYMESSAGE>
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>"""


def _voucher_xml(v: Any) -> str:
    """Build a single VOUCHER element from a Voucher ORM object."""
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

    return f"""<VOUCHER VCHTYPE="{_esc(v.voucher_type)}" ACTION="Create">
        <DATE>{v.voucher_date.replace('-', '')}</DATE>
        <VOUCHERTYPENAME>{_esc(v.voucher_type)}</VOUCHERTYPENAME>
        <NARRATION>{_esc(v.narration or '')}</NARRATION>
        {entries_xml}
      </VOUCHER>"""


def _esc(text: str) -> str:
    """Minimal XML character escaping."""
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))
