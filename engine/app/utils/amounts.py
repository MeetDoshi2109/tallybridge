"""Amount helpers — always work in integer paise."""
from decimal import Decimal, InvalidOperation


def rupees_to_paise(amount) -> int:
    try:
        return int(Decimal(str(amount)) * 100)
    except (InvalidOperation, TypeError):
        return 0


def paise_to_rupees(paise: int) -> str:
    return f"{paise / 100:.2f}"


def format_inr(paise: int) -> str:
    return f"₹{paise / 100:,.2f}"
