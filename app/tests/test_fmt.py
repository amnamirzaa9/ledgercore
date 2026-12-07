"""Unit tests for pure formatting/validation helpers (no database needed)."""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import fmt  # noqa: E402


def test_money_and_signed():
    assert fmt.money(Decimal("1234.5")) == "PKR 1,234.50"
    assert fmt.money(None) == "-"
    assert fmt.signed_money(Decimal("-10")) == "−PKR 10.00"
    assert fmt.signed_money(Decimal("10")) == "+PKR 10.00"


def test_to_amount_rejects_bad_input():
    assert fmt.to_amount("1,000.456") == Decimal("1000.46")
    assert fmt.to_amount("") is None
    assert fmt.to_amount("abc") is None
    assert fmt.to_amount("NaN") is None
    assert fmt.to_amount("Infinity") is None


def test_account_number_helpers():
    assert fmt.clean_account_number(" 1234 5678 9012 3456 ") == "1234567890123456"
    assert fmt.spaced("1234567890123456") == "1234 5678 9012 3456"
    assert fmt.mask("1234567890123456") == "•••• 3456"
    assert fmt.spaced("HBL-CASH") == "HBL-CASH"


def test_html_escaping():
    assert fmt.h("<script>") == "&lt;script&gt;"
    assert fmt.h(None) == ""
