"""Date utilities shared across modules."""
from datetime import datetime

DATE_FORMATS = [
    "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y",
    "%Y-%m-%d", "%m/%d/%Y", "%d %b %Y", "%d %B %Y",
    "%d%m%Y",
]


def parse_date(raw: str) -> str | None:
    """Return ISO date string or None."""
    raw = str(raw).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def tally_date(iso: str) -> str:
    """Convert ISO date to Tally's YYYYMMDD format."""
    return iso.replace("-", "")
