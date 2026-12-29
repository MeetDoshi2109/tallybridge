"""
Tally.ERP 9 XML request templates.
ERP 9 envelope structure differs from TallyPrime — keep them separate.
"""
from typing import Any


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


def voucher_import_xml(vouchers: list) -> str:
    entries_xml = "\n".join(_voucher_xml(v) for v in vouchers)
    return f"""<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Import</TALLYREQUEST>
    <TYPE>Data</TYPE>
    <ID>Vouchers</ID>
  </HEADER>
  <BODY>
    <DESC/>
    <DATA>
      <TALLYMESSAGE>
        {entries_xml}
      </TALLYMESSAGE>
    </DATA>
  </BODY>
</ENVELOPE>"""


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
      <DATE>{v.voucher_date.replace('-', '')}</DATE>
      <VOUCHERTYPENAME>{_esc(v.voucher_type)}</VOUCHERTYPENAME>
      <NARRATION>{_esc(v.narration or '')}</NARRATION>
      {entries_xml}
    </VOUCHER>"""


def _esc(text: str) -> str:
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))
