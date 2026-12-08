"""Amounts travel as decimal strings ("1500.00"), never floats (QA UI-01, DB-03, DB-04)."""
import re
from decimal import Decimal

MAX_AMOUNT = Decimal("1000000000.00")
_AMOUNT = re.compile(r"^\d{1,10}(\.\d{1,2})?$")


class AmountError(ValueError):
    pass


def parse_amount(raw) -> Decimal:
    """'1,500' / '1500.5' -> Decimal('1500.50'). Refuses floats, >2 decimals, <=0 and > the maximum."""
    if not isinstance(raw, str):
        raise AmountError("Send the amount as text, for example \"1500.00\"")
    s = raw.replace(",", "").strip()
    if not _AMOUNT.match(s):
        raise AmountError("Enter an amount with at most two decimals, for example 1500.00")
    value = Decimal(s).quantize(Decimal("0.01"))
    if value <= 0:
        raise AmountError("Amount must be more than 0")
    if value > MAX_AMOUNT:
        raise AmountError("Amount is too large: the most per transaction is PKR 1,000,000,000.00")
    return value


def account_number(raw) -> str:
    digits = re.sub(r"\s", "", str(raw or ""))
    if not re.fullmatch(r"\d{16}", digits):
        raise AmountError("Account numbers are 16 digits")
    return digits
