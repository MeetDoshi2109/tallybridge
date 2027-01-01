"""
Detect vouchers that already exist in Tally so the user can be warned before a
push creates an obvious duplicate.

A duplicate is an existing Tally entry with the **same date, the same party /
ledger lines, and the exact same amount** as a voucher about to be pushed.

Tally's <PARTYLEDGERNAME> is frequently blank in a Collection export, so the
match is built from the voucher's <ALLLEDGERENTRIES.LIST> ledger names instead —
which is the same information TallyBridge itself pushes.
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


def _norm_name(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip().lower()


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
        ledgers: set[str] = set()
        amounts: list[float] = []
        for entry in re.findall(
            r"<ALLLEDGERENTRIES\.LIST\b[^>]*>(.*?)</ALLLEDGERENTRIES\.LIST>",
            block, re.IGNORECASE | re.DOTALL,
        ):
            name = _text(entry, "LEDGERNAME")
            if name:
                ledgers.add(_norm_name(name))
            amounts.append(_to_amount(_text(entry, "AMOUNT")))

        # A balanced voucher's total is half the sum of its (signed) entry amounts.
        total = round(sum(amounts) / 2.0, 2) if amounts else _to_amount(_text(block, "AMOUNT"))
        existing.append({
            "date": normalise_date(_text(block, "DATE")),
            "ledgers": ledgers,
            "amount": total,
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

    Two entries match when they share the same date, the same set of ledger
    lines and the same amount. `details` maps a voucher id to a short
    description of the match, shown in the confirmation pop-up.
    """
    by_date: dict[str, list[tuple[frozenset, float]]] = {}
    for entry in existing:
        if not entry.get("date") or not entry.get("ledgers"):
            continue
        by_date.setdefault(entry["date"], []).append((frozenset(entry["ledgers"]), entry.get("amount") or 0.0))

    duplicate_ids: list[str] = []
    details: dict[str, str] = {}
    for v in vouchers:
        vdate = normalise_date(v.voucher_date)
        ledgers = frozenset(_norm_name(e.ledger_name) for e in v.entries if e.ledger_name)
        if not ledgers:
            continue
        total = _voucher_total(v)
        matched = any(
            existing_ledgers == ledgers and abs(amount - total) < 0.02
            for existing_ledgers, amount in by_date.get(vdate, [])
        )
        if matched:
            duplicate_ids.append(v.id)
            names = " / ".join(sorted({(e.ledger_name or "").strip() for e in v.entries if e.ledger_name}))
            details[v.id] = f"{v.voucher_date} · ₹{total:,.2f} · {names}"
    return duplicate_ids, details
