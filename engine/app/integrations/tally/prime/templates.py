"""
TallyPrime XML request templates.
Each template produces a complete, valid XML envelope for TallyPrime.
"""
import re
from datetime import datetime
from typing import Any

DATE_INPUT_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y",
    "%Y/%m/%d", "%d %b %Y", "%d %B %Y",
)


def ledger_export_xml(company_name: str) -> str:
    """Primary ledger export: a Collection of Ledger masters.

    A Collection request (the same shape that reliably lists companies) returns
    one ``<LEDGER NAME="..">`` block per ledger with its ``<PARENT>`` group,
    which is what the ledger picker needs. The classic "List of Accounts" report
    is kept as a fallback (see ``ledger_export_xml_report``).
    """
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


def ledger_master_xml(ledgers: list, company_name: str | None = None) -> str:
    """
    Build an envelope that creates/updates ledger masters only (no vouchers).

    Sent as a dedicated request so the resulting CREATED counts never mix with a
    voucher's own result — which would make per-voucher status unreliable.
    """
    company_var = f"<SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>" if company_name else ""
    master_static = f"<STATICVARIABLES>{company_var}</STATICVARIABLES>" if company_var else ""
    return f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Import Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>All Masters</REPORTNAME>
        {master_static}
      </REQUESTDESC>
      <REQUESTDATA>
        {_ledger_master_items(ledgers)}
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>"""


def voucher_import_xml(
    vouchers: list,
    ledgers: list | None = None,
    company_name: str | None = None,
) -> str:
    """
    Build a TallyPrime XML envelope.

    - When `ledgers` is provided, emits <LEDGER ACTION="Create"> masters first
      so Tally auto-creates missing ledgers instead of rejecting vouchers.
    - When `company_name` is provided, targets that company via
      <SVCURRENTCOMPANY> and sets the request period (<SVFROMDATE>/<SVTODATE>)
      to span the batch, so voucher dates inside the range are accepted.
    """
    company_var = f"<SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>" if company_name else ""
    period_vars = _period_vars(vouchers) if company_name else ""
    master_static = f"<STATICVARIABLES>{company_var}</STATICVARIABLES>" if company_var else ""
    voucher_static = (
        f"<STATICVARIABLES>{company_var}{period_vars}</STATICVARIABLES>"
        if (company_var or period_vars) else ""
    )

    master_xml = _ledger_master_items(ledgers) if ledgers else ""
    masters_block = (
        f"""    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>All Masters</REPORTNAME>
        {master_static}
      </REQUESTDESC>
      <REQUESTDATA>
        {master_xml}
      </REQUESTDATA>
    </IMPORTDATA>
"""
        if master_xml
        else ""
    )

    entries_xml = "\n".join(_voucher_xml(v) for v in vouchers)
    return f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Import Data</TALLYREQUEST>
  </HEADER>
  <BODY>
{masters_block}    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Vouchers</REPORTNAME>
        {voucher_static}
      </REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          {entries_xml}
        </TALLYMESSAGE>
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>"""


def voucher_delete_xml(vouchers: list, company_name: str | None = None) -> str:
    """
    Build an envelope that deletes vouchers from Tally by their <REMOTEID>.

    Used by the "Revert" action. Vouchers are pushed with a stable <REMOTEID>
    (our voucher id), so Tally can locate and remove the exact voucher that was
    created — leaving no stray entry behind when the user undoes a push.
    """
    company_var = f"<SVCURRENTCOMPANY>{_esc(company_name)}</SVCURRENTCOMPANY>" if company_name else ""
    period_vars = _period_vars(vouchers)
    voucher_static = (
        f"<STATICVARIABLES>{company_var}{period_vars}</STATICVARIABLES>"
        if (company_var or period_vars) else ""
    )
    entries_xml = "\n".join(_voucher_delete_item(v) for v in vouchers)
    return f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Import Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Vouchers</REPORTNAME>
        {voucher_static}
      </REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          {entries_xml}
        </TALLYMESSAGE>
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>"""


def _voucher_delete_item(v: Any) -> str:
    # Tally's delete syntax locates a voucher by its NAME (voucher number); a
    # numberless voucher is refused with "Cannot delete unnamed object". Emit the
    # number both as the documented TAGNAME/TAGVALUE address and as a
    # <VOUCHERNUMBER> child so either form resolves, and keep <REMOTEID> as a
    # secondary handle for vouchers Tally imported with one.
    number = getattr(v, "voucher_number", None)
    tag_attr    = f' TAGNAME="Voucher Number" TAGVALUE="{_esc(number)}"' if number else ""
    number_xml  = f"\n        <VOUCHERNUMBER>{_esc(number)}</VOUCHERNUMBER>" if number else ""
    return f"""<VOUCHER VCHTYPE="{_esc(v.voucher_type)}" ACTION="Delete" OBJVIEW="Accounting Voucher View"{tag_attr}>
        <DATE>{_tally_date(v.voucher_date)}</DATE>
        <VOUCHERTYPENAME>{_esc(v.voucher_type)}</VOUCHERTYPENAME>
        <REMOTEID>{_esc(v.id)}</REMOTEID>{number_xml}
      </VOUCHER>"""


def _ledger_master_items(ledgers: list) -> str:
    """Build the <TALLYMESSAGE><LEDGER ACTION="Create"> block for a list of ledgers.

    Never defaults a missing parent_group to "Indirect Expenses" (doing so
    overwrites existing bank/party accounts if Tally treats ACTION="Create" as
    an update) and omits <OPENINGBALANCE> so existing balances are preserved.
    """
    master_items = []
    for l in ledgers:
        name = ((l.ledger_name if hasattr(l, "ledger_name") else l.get("ledger_name")) or "").strip()
        group = ((l.parent_group if hasattr(l, "parent_group") else l.get("parent_group")) or "").strip()
        if not name or not group:
            continue
        master_items.append(
            f"""<TALLYMESSAGE xmlns:UDF="TallyUDF">
        <LEDGER NAME="{_esc(name)}" ACTION="Create">
          <NAME>{_esc(name)}</NAME>
          <PARENT>{_esc(group)}</PARENT>
        </LEDGER>
      </TALLYMESSAGE>"""
        )
    return "\n      ".join(master_items)


def _period_vars(vouchers: list) -> str:
    dates = sorted(d for d in (_tally_date(v.voucher_date) for v in vouchers) if len(d) == 8)
    if not dates:
        return ""
    return f"<SVFROMDATE>{dates[0]}</SVFROMDATE><SVTODATE>{dates[-1]}</SVTODATE>"


def _voucher_xml(v: Any) -> str:
    """Build a single VOUCHER element from a Voucher ORM object."""
    entries_xml = ""
    for entry in v.entries:
        debit_amt  = entry.debit_paise / 100
        credit_amt = entry.credit_paise / 100
        # Tally XML sign convention: Debit (ISDEEMEDPOSITIVE=Yes) MUST be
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
    # delete addresses a voucher by name, so an unnamed voucher (documented
    # error "Cannot delete unnamed object: VOUCHER!") can never be removed by
    # the Revert action. Numbering each push makes Revert possible.
    number = getattr(v, "voucher_number", None)
    number_xml = f"\n        <VOUCHERNUMBER>{_esc(number)}</VOUCHERNUMBER>" if number else ""

    return f"""<VOUCHER VCHTYPE="{_esc(v.voucher_type)}" ACTION="Create">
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
    """Minimal XML character escaping."""
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))
