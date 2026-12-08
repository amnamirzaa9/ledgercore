"""Formatting helpers (money, account numbers, dates). Pure functions, no Streamlit."""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from html import escape


def h(text):
    """Escape text before it goes into HTML (names and numbers come from users)."""
    return escape("" if text is None else str(text))


def money(value, symbol="PKR"):
    if value is None:
        return "-"
    return f"{symbol} {Decimal(value):,.2f}"


def signed_money(value, symbol="PKR"):
    if value is None:
        return "-"
    v = Decimal(value)
    sign = "+" if v > 0 else ("−" if v < 0 else "")
    return f"{sign}{symbol} {abs(v):,.2f}"


MAX_AMOUNT = Decimal("1000000000.00")   # same cap as the money procedures (QA DB-02)
_AMOUNT_RE = re.compile(r"^\d{1,10}(\.\d{1,2})?$")


def to_amount(value):
    """Parse typed text into an exact 2-decimal Decimal (QA UI-01, DB-03).

    Text, never a float: '1,000.50' -> Decimal('1000.50'). More than two
    decimals, signs, exponents, NaN or more than MAX_AMOUNT return None,
    so nothing is rounded silently."""
    if value is None or isinstance(value, (bool, float)):
        return None
    text = str(value).replace(",", "").strip()
    if not _AMOUNT_RE.match(text):
        return None
    try:
        amount = Decimal(text).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None
    if amount > MAX_AMOUNT:
        return None
    return amount


def mask(number):
    number = str(number or "").strip()
    return f"•••• {number[-4:]}" if len(number) > 4 else number


def spaced(number):
    number = str(number or "").strip()
    if not number.isdigit():
        return number
    return " ".join(number[i:i + 4] for i in range(0, len(number), 4))


def clean_account_number(text):
    return "".join(ch for ch in str(text or "") if not ch.isspace())


def title_case(value):
    return str(value or "").replace("_", " ").title()


def dt(value):
    if isinstance(value, datetime):
        return value.strftime("%d %b %Y, %H:%M")
    if isinstance(value, date):
        return value.strftime("%d %b %Y")
    return "-" if value is None else str(value)


def d(value):
    if isinstance(value, (datetime, date)):
        return value.strftime("%d %b %Y")
    return "-" if value is None else str(value)


def time_ago(moment):
    if not isinstance(moment, datetime):
        return dt(moment)
    now = datetime.now()
    seconds = (now - moment).total_seconds()
    if seconds < 60:
        return "Just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if moment.date() == now.date():
        return f"Today, {moment:%H:%M}"
    if moment.date() == (now - timedelta(days=1)).date():
        return f"Yesterday, {moment:%H:%M}"
    return f"{moment:%d %b %Y, %H:%M}"


def day_label(day):
    today = date.today()
    if day == today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    return f"{day:%d %B %Y}"


def greeting():
    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def initials(name):
    parts = [p for p in str(name or "?").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def first_name(user):
    return (str(user.get("full_name") or "there").split() or ["there"])[0]


TXN_TYPE_LABELS = {
    "DEPOSIT": "Deposit",
    "WITHDRAWAL": "Withdrawal",
    "INTRA_TRANSFER": "Same-bank transfer",
    "INTER_TRANSFER": "Inter-bank transfer",
    "SETTLEMENT": "Settlement",
    "REVERSAL": "Reversal",
}

REQUEST_TYPE_LABELS = {
    "DEPOSIT": "Deposit request",
    "WITHDRAWAL": "Withdrawal request",
    "CLOSE_ACCOUNT": "Account closure",
    "UNFREEZE_ACCOUNT": "Unfreeze account",
}


def txn_type_label(value):
    return TXN_TYPE_LABELS.get(str(value), title_case(value))


def request_type_label(value):
    return REQUEST_TYPE_LABELS.get(str(value), title_case(value))
