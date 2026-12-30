"""
Detect vouchers that already exist in Tally so the user can be warned before a
push creates an obvious duplicate.

A duplicate is defined as an existing Tally entry with the **same date, same
party ledger and the exact same amount** as a voucher about to be pushed.
"""
import html
import re
from datetime import datetime

DATE_INPUT_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y",
    "%Y/%m/%d", "%d %b %Y", "%d %B %Y",
)


def normalise_date(value) -> str:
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


def _text(block: str, tag: str) -> str:
    m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", block, re.IGNORECASE | re.DOTALL)
    if not m:
        return ""
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()


def _to_amount(value: str) -> float:
    try:
        return abs(float(re.sub(r"[^0-9.\-]", "", value or "0")))
    except ValueError:
        return 0.0


def parse_existing_vouchers(xml: str) -> list[dict]:
    """Parse a 'TBExistingVouchers' collection export into lightweight dicts."""
    if not xml:
        return []
    existing: list[dict] = []
    for block in re.findall(r"<VOUCHER\b[^>]*>(.*?)</VOUCHER>", xml, re.IGNORECASE | re.DOTALL):
        party = _text(block, "PARTYLEDGERNAME") or _text(block, "PARTYNAME")
        existing.append({
            "date": normalise_date(_text(block, "DATE")),
            "party": party,
            "amount": _to_amount(_text(block, "AMOUNT")),
        })
    return existing


def _voucher_total(v) -> float:
    debits = sum(e.debit_paise for e in v.entries)
    if debits:
        return debits / 100.0
    return abs(sum(e.credit_paise for e in v.entries)) / 100.0


def find_duplicates(vouchers: list, existing: list[dict]) -> tuple[list[str], dict[str, str]]:
    """
    Return (duplicate_ids, details).

    `details` maps a voucher id to a short human-readable description of the
    matching Tally entry, shown in the confirmation pop-up.
    """
    by_date: dict[str, list[tuple[str, float]]] = {}
    for entry in existing:
        if not entry.get("date"):
            continue
        by_date.setdefault(entry["date"], []).append(
            ((entry.get("party") or "").strip().lower(), entry.get("amount") or 0.0)
        )

    duplicate_ids: list[str] = []
    details: dict[str, str] = {}
    for v in vouchers:
        vdate = normalise_date(v.voucher_date)
        ledgers = {(e.ledger_name or "").strip().lower() for e in v.entries if e.ledger_name}
        total = _voucher_total(v)
        match = None
        for party, amount in by_date.get(vdate, []):
            if party and party in ledgers and abs(amount - total) < 0.01:
                match = (party, amount)
                break
        if match:
            duplicate_ids.append(v.id)
            party_label = match[0].title()
            details[v.id] = f"{v.voucher_date} · ₹{total:,.2f} · {party_label}"
    return duplicate_ids, details
