"""Database and application configuration.

Values come from (lowest to highest priority):
  1. DEFAULT_SETTINGS below - connection details only. There are NO default
     passwords (QA SEC-03): put them in secrets.toml or the developer panel.
  2. app/.streamlit/secrets.toml  [mysql] section (git-ignored)
  3. Values typed into the developer panel on the login page
     (only shown when [app] developer_mode = true)
"""

import streamlit as st

DEFAULT_SETTINGS = {
    "host": "localhost",
    "port": "3306",
    "database": "ledgercore",
    "customer_user": "ledger_customer",
    "customer_password": "",
    "admin_user": "ledger_admin",
    "admin_password": "",
    "time_zone": "+05:00",
}

SETTING_LABELS = {
    "host": "Host",
    "port": "Port",
    "database": "Database",
    "customer_user": "Customer MySQL login",
    "customer_password": "Customer MySQL password",
    "admin_user": "Admin MySQL login",
    "admin_password": "Admin MySQL password",
}


def db_settings():
    """The MySQL settings for this browser session."""
    if "db_settings" not in st.session_state:
        values = dict(DEFAULT_SETTINGS)
        try:
            values.update({k: str(v) for k, v in dict(st.secrets["mysql"]).items()})
        except Exception:
            pass  # no secrets file: use the defaults
        st.session_state["db_settings"] = values
    return st.session_state["db_settings"]


def missing_passwords(settings=None):
    """Names of required secrets that are not set (the app refuses to connect)."""
    s = settings or db_settings()
    return [SETTING_LABELS[k] for k in ("customer_password", "admin_password") if not str(s.get(k) or "").strip()]


def app_flag(name, default=False):
    """Read a boolean from the [app] section of secrets.toml."""
    try:
        return bool(dict(st.secrets["app"]).get(name, default))
    except Exception:
        return default


def developer_mode():
    """Shows the database-settings panel and demo-login hint on the login page.
    Off by default so no connection details appear in the UI."""
    return app_flag("developer_mode", False)
