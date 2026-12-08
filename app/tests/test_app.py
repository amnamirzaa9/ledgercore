"""Streamlit AppTest checks.

The first tests need no database. The role-separation tests need the
LedgerCore schema, 299_security_roles.sql and sample_data loaded on a local
MySQL (see the root README); they are skipped automatically otherwise.
Set LEDGERCORE_TEST_DB=1 to require them. The app has no default database
passwords (QA SEC-03), so these tests read them from
LEDGERCORE_DB_CUSTOMER_PASSWORD / LEDGERCORE_DB_ADMIN_PASSWORD.
"""
import os
import sys

import pytest

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_DIR)

from streamlit.testing.v1 import AppTest  # noqa: E402

import db  # noqa: E402
from core.config import DEFAULT_SETTINGS  # noqa: E402

APP = os.path.join(APP_DIR, "app.py")
TEST_SETTINGS = dict(DEFAULT_SETTINGS,
                     customer_password=os.environ.get("LEDGERCORE_DB_CUSTOMER_PASSWORD", ""),
                     admin_password=os.environ.get("LEDGERCORE_DB_ADMIN_PASSWORD", ""))
CUSTOMER = ("maya.rafiq@demo.invalid", "LedgerDemo#2026")
OTHER_CUSTOMER = "omar.shah@demo.invalid"
ADMIN = ("admin@ledgercore.pk", os.environ.get("LEDGERCORE_ADMIN_APP_PASSWORD", "Admin#2026"))


def _db_available():
    try:
        c = db.connect(TEST_SETTINGS, TEST_SETTINGS["customer_user"], TEST_SETTINGS["customer_password"])
        db.call(c, "sp_log_in", *CUSTOMER)
        c.close()
        return True
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _db_available() and not os.environ.get("LEDGERCORE_TEST_DB"),
                              reason="LedgerCore MySQL with sample data not available")


def _app(settings=None):
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["db_settings"] = dict(settings or TEST_SETTINGS)
    at.run()
    return at


def _login(at, email, pw):
    at.text_input(key="login_email").input(email)
    at.text_input(key="login_password").input(pw)
    at.button(key="FormSubmitter:login_form-Sign in").click()
    at.run()
    return at


def _all_text(at):
    return " ".join(m.value for m in at.markdown)


# ------------------------------------------------------------ no database
def test_login_page_renders_without_exceptions():
    at = _app()
    assert not at.exception
    assert "Sign in to LedgerCore" in _all_text(at)


def test_login_validation_before_database():
    at = _app()
    at.button(key="FormSubmitter:login_form-Sign in").click()
    at.run()
    assert any("Enter your email address and password" in e.value for e in at.error)


def test_unreachable_database_is_reported_safely():
    at = _app(dict(TEST_SETTINGS, port="1", customer_password="x", admin_password="x"))  # nothing listens on port 1
    _login(at, *CUSTOMER)
    assert at.error, "expected a connection error"
    text = " ".join(e.value for e in at.error)
    assert "Customer#2026" not in text and "Admin#2026" not in text  # never leak credentials
    assert "conn" not in at.session_state


def test_missing_db_passwords_are_refused_clearly():
    """QA SEC-03: no built-in demo passwords; a clear message instead."""
    at = _app(dict(DEFAULT_SETTINGS))
    _login(at, *CUSTOMER)
    text = " ".join(e.value for e in at.error)
    assert "Database passwords are not set" in text
    assert "conn" not in at.session_state


def test_default_settings_hold_no_passwords():
    assert not DEFAULT_SETTINGS["customer_password"] and not DEFAULT_SETTINGS["admin_password"]


# ------------------------------------------------------- role separation
@needs_db
def test_customer_cannot_open_admin_pages():
    at = _login(_app(), *CUSTOMER)
    assert at.session_state["user"]["role"] == "CUSTOMER"
    at.session_state["nav"] = "a_settlement"  # forged navigation state
    at.run()
    assert not at.exception
    assert at.session_state["nav"] == "c_dashboard"  # falls back to the customer portal
    assert "Settlement center" not in _all_text(at)


@needs_db
def test_customer_mysql_login_is_refused_admin_objects():
    c = db.connect(TEST_SETTINGS, TEST_SETTINGS["customer_user"], TEST_SETTINGS["customer_password"])
    db.call(c, "sp_log_in", *CUSTOMER)
    for sql in ("CALL sp_run_settlement()", "CALL sp_review_account_request(1, 'APPROVE', NULL)",
                "CALL sp_deposit(1, 10, 'x')", "CALL sp_run_reconciliation()",
                "SELECT * FROM ACCOUNT", "SELECT password_hash FROM CUSTOMER"):
        with pytest.raises(db.Error) as err:
            db.query(c, sql)
        assert db.code(err.value) in db.NO_PERMISSION, sql
    c.close()


@needs_db
def test_customer_cannot_read_another_customers_account():
    admin = db.connect(TEST_SETTINGS, TEST_SETTINGS["admin_user"], TEST_SETTINGS["admin_password"])
    db.call(admin, "sp_log_in", *ADMIN)
    other = db.query(admin, "SELECT a.account_id FROM ACCOUNT a JOIN CUSTOMER c ON c.customer_id = a.customer_id "
                            "WHERE c.email = %s LIMIT 1", (OTHER_CUSTOMER,))[0]["account_id"]
    admin.close()
    c = db.connect(TEST_SETTINGS, TEST_SETTINGS["customer_user"], TEST_SETTINGS["customer_password"])
    db.call(c, "sp_log_in", *CUSTOMER)
    with pytest.raises(db.Error) as err:
        db.call(c, "sp_account_history", other, "2000-01-01", "2100-01-01", 1)
    assert "own accounts" in db.message(err.value)
    assert all(r["account_id"] != other for r in db.query(c, "SELECT account_id FROM v_my_accounts"))
    c.close()


@needs_db
def test_admin_login_renders_every_admin_page():
    at = _login(_app(), *ADMIN)
    assert at.session_state["user"]["role"] == "ADMIN"
    for page in ("a_dashboard", "a_customers", "a_accounts", "a_transactions", "a_approvals", "a_cash",
                 "a_settlement", "a_scheduled", "a_recon", "a_reports", "a_activity", "a_settings"):
        at.session_state["nav"] = page
        at.run()
        assert not at.exception, (page, at.exception)


@needs_db
def test_customer_login_renders_every_customer_page():
    at = _login(_app(), *CUSTOMER)
    for page in ("c_dashboard", "c_accounts", "c_open", "c_transactions", "c_transfer", "c_deposit",
                 "c_withdraw", "c_requests", "c_statements", "c_account"):
        at.session_state["nav"] = page
        at.run()
        assert not at.exception, (page, at.exception)
