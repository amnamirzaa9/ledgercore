"""Admin settings: profile, connection status (no credentials), banks and
system accounts, account types. Read-only: the schema has no procedures for
changing banks, account types or limits."""

import streamlit as st

from core import config
from core.fmt import money
from services import admin as svc
from ui import components as ui


def render(user):
    ui.page_header("Settings", "Your profile, the connected database and reference data.")
    left, right = st.columns([1, 1.4], gap="medium")
    s = config.db_settings()
    with left:
        with ui.card("set_profile"):
            ui.section("Your profile")
            ui.details([("Name", user["full_name"]), ("Role", "Administrator"),
                        ("Customer ID", str(user["customer_id"]))])
        with ui.card("set_conn"):
            ui.section("Database connection")
            ui.details([("Status", ui.badge("Connected", "green"), True), ("Server", f"{s['host']}:{s['port']}"),
                        ("Database", s["database"]), ("App role", "Admin (least-privilege MySQL role)"),
                        ("Streamlit", st.__version__)])
            st.caption("Credentials are configured in app/.streamlit/secrets.toml and are never shown here.")
    with right:
        with ui.card("set_banks"):
            ui.section("Banks and system accounts", "CASH and CLEARING may go negative by design")
            banks = svc.banks_overview()
            if banks:
                ui.table(banks, [("bank_code", "Code", "text"), ("bank_name", "Bank", "text"),
                                 ("customer_accounts", "Accounts", "number"),
                                 ("customer_balance", "Customer money", "money"),
                                 ("cash_balance", "CASH", "money"), ("clearing_balance", "CLEARING", "money")])
        with ui.card("set_types"):
            ui.section("Account types")
            types = svc.account_types()
            if types:
                ui.table([dict(t, limit=money(t["daily_limit"]) if t["daily_limit"] else "No limit") for t in types],
                         [("type_name", "Type", "title"), ("limit", "Daily withdrawal limit", "text")])
    ui.alert("info", "Reference data is read-only here",
             "Banks, account types and limits are seeded by db/00_shared/009_starting_data.sql. "
             "There are no stored procedures for editing them yet.")
