"""LedgerCore - Streamlit interface (entry point and router).

Run (from this folder):
    python -m pip install -r requirements.txt
    python -m streamlit run app.py

Structure
    core/       configuration, session/authentication, formatting
    services/   all SQL and stored-procedure calls (customer.py, admin.py)
    ui/         theme (CSS), icons, reusable components, sidebar/top bar
    views/      screens: auth.py, customer/*, admin/*
    db.py       MySQL connection helper (unchanged)

The app never changes money or account status with its own SQL. It CALLs
the team's stored procedures, so every rule (balances, limits, locking,
ownership, roles) is enforced by the database.
"""

import streamlit as st

st.set_page_config(page_title="LedgerCore", page_icon=":material/account_balance:", layout="wide",
                   initial_sidebar_state="expanded")

from core import session as S  # noqa: E402
from services import admin as admin_svc, customer as cust_svc  # noqa: E402
from ui import layout, theme  # noqa: E402
from ui.icons import M  # noqa: E402
from views import Page, auth  # noqa: E402
from views.admin import (accounts as a_accounts, activity as a_activity, approvals as a_approvals,  # noqa: E402
                         cash_desk as a_cash, customers as a_customers, dashboard as a_dashboard,
                         reconciliation as a_recon, reports as a_reports, scheduled as a_sched,
                         settings as a_settings, settlement as a_settle, transactions as a_txns)
from views.customer import (accounts as c_accounts, cash_requests as c_cash, dashboard as c_dashboard,  # noqa: E402
                            requests as c_requests, statements as c_statements, transactions as c_txns,
                            transfer as c_transfer)

CUSTOMER_PAGES = {
    "c_dashboard": Page("Dashboard", M["dashboard"], c_dashboard.render, "CUSTOMER"),
    "c_accounts": Page("My accounts", M["wallet"], c_accounts.render_list, "CUSTOMER"),
    "c_account": Page("Account details", M["wallet"], c_accounts.render_detail, "CUSTOMER"),
    "c_open": Page("Open account", M["add"], c_accounts.render_open, "CUSTOMER"),
    "c_transactions": Page("Transactions", M["transactions"], c_txns.render, "CUSTOMER"),
    "c_transfer": Page("Transfer money", M["send"], c_transfer.render, "CUSTOMER"),
    "c_deposit": Page("Deposit request", M["deposit"], lambda u: c_cash.render(u, "deposit"), "CUSTOMER"),
    "c_withdraw": Page("Withdrawal request", M["withdraw"], lambda u: c_cash.render(u, "withdraw"), "CUSTOMER"),
    "c_requests": Page("Account requests", M["requests"], c_requests.render, "CUSTOMER"),
    "c_statements": Page("Statements", M["statement"], c_statements.render, "CUSTOMER"),
}
CUSTOMER_NAV = [
    (None, ["c_dashboard"]),
    ("Banking", ["c_accounts", "c_transactions", "c_transfer"]),
    ("Requests", ["c_deposit", "c_withdraw", "c_requests"]),
    ("Records", ["c_statements"]),
]

ADMIN_PAGES = {
    "a_dashboard": Page("Dashboard", M["dashboard"], a_dashboard.render, "ADMIN"),
    "a_customers": Page("Customers", M["users"], a_customers.render, "ADMIN"),
    "a_accounts": Page("Accounts", M["accounts"], a_accounts.render, "ADMIN"),
    "a_transactions": Page("Transactions", M["transactions"], a_txns.render, "ADMIN"),
    "a_approvals": Page("Approvals", M["approvals"], a_approvals.render, "ADMIN"),
    "a_cash": Page("Cash desk", M["cash"], a_cash.render, "ADMIN"),
    "a_settlement": Page("Settlement", M["settlement"], a_settle.render, "ADMIN"),
    "a_scheduled": Page("Scheduled payments", M["schedule"], a_sched.render, "ADMIN"),
    "a_recon": Page("Reconciliation", M["recon"], a_recon.render, "ADMIN"),
    "a_reports": Page("Reports", M["reports"], a_reports.render, "ADMIN"),
    "a_activity": Page("Activity log", M["activity"], a_activity.render, "ADMIN"),
    "a_settings": Page("Settings", M["settings"], a_settings.render, "ADMIN"),
}
ADMIN_NAV = [
    (None, ["a_dashboard"]),
    ("Banking", ["a_customers", "a_accounts", "a_transactions"]),
    ("Operations", ["a_approvals", "a_cash", "a_settlement", "a_scheduled", "a_recon"]),
    ("Insights", ["a_reports", "a_activity"]),
    ("System", ["a_settings"]),
]

# Detail screens highlight their parent in the sidebar
PARENT = {"c_account": "c_accounts", "c_open": "c_accounts"}

# Multi-step screens reset when the user navigates away
TRANSIENT = ["send_preview", "send_receipt", "cash_deposit", "cash_withdraw", "open_done", "st_result",
             "settle_result", "recon_result", "desk_account", "desk_receipt", "tx_page", "atx_page"]


def _on_page_change(page_id):
    last = st.session_state.get("_last_page")
    if last is not None and last != page_id:
        for key in TRANSIENT:
            st.session_state.pop(key, None)
    st.session_state["_last_page"] = page_id


def main():
    S.reset_run_cache()
    theme.inject()
    S.show_toasts()

    if not S.is_logged_in():
        auth.render()
        return

    user = S.current_user()
    admin = user["role"] == "ADMIN"
    pages = ADMIN_PAGES if admin else CUSTOMER_PAGES
    nav = ADMIN_NAV if admin else CUSTOMER_NAV
    if st.session_state.get("nav") not in pages:
        st.session_state["nav"] = next(iter(pages))
    page_id = st.session_state["nav"]
    _on_page_change(page_id)

    # Sidebar: highlight the parent of detail pages
    logout = layout.sidebar(pages, nav, user, "Admin console" if admin else "Customer portal",
                            active=PARENT.get(page_id, page_id))

    if logout:
        S.end_session()
        S.flash("success", "You have been signed out.")
        st.rerun()

    if admin:
        counts = admin_svc.badge_counts()
        theme.inject_badges({"a_approvals": counts.get("requests"), "a_settlement": counts.get("settlement")})
        layout.topbar("Admin console", pages[page_id].label, user, notifications=None, env_label="ADMIN")
    else:
        reqs = cust_svc.requests() or []
        theme.inject_badges({"c_requests": sum(1 for r in reqs if r["status"] == "PENDING")})
        news = cust_svc.new_incoming()
        layout.topbar("Customer portal", pages[page_id].label, user, notifications=len(news))
        seen = st.session_state.setdefault("_toasted", set())
        fresh = [r for r in news if r["entry_id"] not in seen]
        if len(fresh) == 1:
            st.toast(f"{fresh[0]['title']} · PKR {fresh[0]['amount']:,.2f}", icon=":material/payments:")
        elif fresh:
            st.toast(f"{len(fresh)} new incoming payments", icon=":material/payments:")
        seen.update(r["entry_id"] for r in fresh)

    page = pages[page_id]
    # Authorization check before rendering (the database enforces it again:
    # the customer MySQL login has no rights on admin procedures/tables).
    if page.role != user["role"]:
        st.error("You don't have access to this page.")
        return
    if page_id not in ("c_account", "c_requests"):  # these show flashes in their own layout
        S.show_flash()
    page.render(user)


main()
