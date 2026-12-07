"""Account management: filterable account list and account details with
freeze (sp_freeze_account) and close (sp_close_account)."""

import streamlit as st

from core import session as S
from core.fmt import d, h, money, spaced, title_case
from services import admin as svc
from ui import components as ui
from ui.icons import M

PAGE = 15


@st.dialog("Freeze account?")
def _freeze(a):
    ui.alert("danger", "All payments in and out will be blocked.",
             "There is no direct unfreeze procedure: the customer must submit an unfreeze request, "
             "which you then approve in Approvals.")
    ui.details([("Account", spaced(a["account_number"])), ("Owner", a["owner"] or "-"),
                ("Balance", money(a["balance"]))])
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="afz_cancel"):
        st.rerun()
    if c2.button("Freeze account", key="danger_afz_ok"):
        if svc.freeze(a["account_id"]):
            S.flash("success", f"Account {a['account_number']} frozen.")
            st.rerun()


@st.dialog("Close account?")
def _close(a):
    ui.alert("warning", "Closing is permanent.",
             "The database only allows it when the ledger balance is zero and nothing is pending.")
    ui.details([("Account", spaced(a["account_number"])), ("Owner", a["owner"] or "-"),
                ("Ledger balance", money(a["ledger_balance"])), ("Pending transactions", str(a["pending_txns"])),
                ("Pending requests", str(a["pending_requests"]))])
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="acl_cancel"):
        st.rerun()
    if c2.button("Close account", key="danger_acl_ok"):
        if svc.close(a["account_id"]):
            S.flash("success", f"Account {a['account_number']} closed.")
            st.rerun()


def render(user):
    aid = st.session_state.get("sel_account_admin")
    if aid:
        _detail(aid)
        return
    ui.page_header("Accounts", "Every account in the system. Open one to freeze or close it.")
    with ui.card("ac_filters"):
        c1, c2, c3, c4 = st.columns([2.2, 1, 1, 1.1])
        search = c1.text_input("Search", key="ac_search", placeholder="Owner, email or account number")
        status = c2.selectbox("Status", ["All", "ACTIVE", "FROZEN", "CLOSED"], key="ac_status",
                              format_func=lambda s: s.title())
        bank = c3.selectbox("Bank", ["All"] + svc.bank_codes(), key="ac_bank")
        kind = c4.selectbox("Kind", ["CUSTOMER", "All", "CASH", "CLEARING"], key="ac_kind",
                            format_func=lambda k: {"All": "All kinds", "CUSTOMER": "Customer"}.get(k, k.title()))
    rows = svc.accounts(search, status, bank, kind)
    if rows is None:
        return
    cust = [r for r in rows if r["account_kind"] == "CUSTOMER"]
    ui.kpi_row([("Accounts", f"{len(rows):,}", "matching filters", "wallet", "navy"),
                ("Active", f"{sum(1 for r in rows if r['status'] == 'ACTIVE'):,}", "", "check-circle", "green"),
                ("Frozen", f"{sum(1 for r in rows if r['status'] == 'FROZEN'):,}", "", "snowflake", "blue"),
                ("Customer balances", money(sum((r["balance"] for r in cust), 0)), "in these accounts",
                 "landmark", "teal")])
    with ui.card("ac_list"):
        if not rows:
            ui.empty_state("No accounts match", "Change the filters.", "search")
            return
        pages = max((len(rows) + PAGE - 1) // PAGE, 1)
        page = min(st.session_state.get("ac_page", 1), pages)
        widths = [2.2, 2.2, 0.8, 1, 1.5, 1, 0.8]
        hdr = st.columns(widths)
        for col, label in zip(hdr, ["Account", "Owner", "Bank", "Type", "Balance", "Status", ""]):
            with col:
                ui.html(f'<div class="lc-label">{label}</div>')
        for r in rows[(page - 1) * PAGE: page * PAGE]:
            c = st.columns(widths, vertical_alignment="center")
            with c[0]:
                ui.html(f'<span class="lc-mono" style="font-size:.84rem">{h(spaced(r["account_number"]))}</span>')
            c[1].markdown(h(r["owner"]))
            c[2].markdown(r["bank_code"])
            c[3].markdown(title_case(r["type_name"] if r["account_kind"] == "CUSTOMER" else r["account_kind"]))
            c[4].markdown(f"**{money(r['balance'])}**")
            with c[5]:
                ui.html(ui.badge(r["status"]))
            c[6].button("View", key=f"link_ac_{r['account_id']}", on_click=S.set_state,
                        args=("sel_account_admin", r["account_id"]))
        p1, p2, p3 = st.columns([1, 2, 1], vertical_alignment="center")
        p1.button("Previous", key="ac_prev", disabled=page <= 1, on_click=S.set_state, args=("ac_page", page - 1))
        p2.caption(f"Page {page} of {pages} · {len(rows)} accounts")
        p3.button("Next", key="ac_next", disabled=page >= pages, on_click=S.set_state, args=("ac_page", page + 1))


def _detail(aid):
    st.button("Back to accounts", key="link_ac_back", icon=M["back"], on_click=S.pop_state,
              args=("sel_account_admin",))
    S.show_flash()
    a = svc.account(aid)
    if not a:
        ui.alert("warning", "Account not found")
        return
    matches = a["ledger_balance"] is not None and a["ledger_balance"] == a["balance"]
    left, right = st.columns([1.7, 1], gap="medium")
    with left:
        ui.html(f'<div class="lc-hero"><div class="col"><div class="l">{h(a["bank_name"])} · '
                f'{h(title_case(a["type_name"] if a["account_kind"] == "CUSTOMER" else a["account_kind"]))}</div>'
                f'<div class="big">{h(money(a["balance"]))}</div>'
                f'<div class="s lc-mono" style="font-size:.9rem;color:#C9D6E8">{h(spaced(a["account_number"]))}</div></div>'
                f'<div class="col sep"><div class="l">Owner</div><div class="mval">{h(a["owner"] or "Bank system account")}</div>'
                f'<div class="l" style="margin-top:10px">Status</div><div class="mval">{ui.badge(a["status"])}</div></div></div>')
        if not matches:
            ui.alert("danger", "Cached balance does not match the ledger",
                     f"Ledger balance is {money(a['ledger_balance'])}. Run reconciliation.")
    with right, ui.card("ac_actions"):
        ui.section("Actions")
        is_cust = a["account_kind"] == "CUSTOMER"
        c1, c2 = st.columns(2)
        if c1.button("Freeze", key="ac_frz", icon=M["freeze"], disabled=not (is_cust and a["status"] == "ACTIVE")):
            _freeze(a)
        if c2.button("Close", key="ac_cls", icon=M["archive"], disabled=not is_cust or a["status"] == "CLOSED"):
            _close(a)
        if a["status"] == "FROZEN":
            st.caption("Unfreezing happens by approving the customer's unfreeze request in Approvals.")
        if a["customer_id"]:
            st.button("Customer profile", key="ac_cust", icon=M["users"], on_click=S.go, args=("a_customers",),
                      kwargs={"sel_customer": a["customer_id"]})
    c1, c2 = st.columns([1, 1.7], gap="medium")
    with c1, ui.card("ac_info"):
        ui.section("Details")
        ui.details([("Account ID", str(a["account_id"])), ("Kind", title_case(a["account_kind"])),
                    ("Email", a["email"] or "-"), ("Opened", d(a["opened_at"])),
                    ("Daily withdrawal limit", money(a["daily_limit"]) if a["daily_limit"] else "No limit"),
                    ("Withdrawn today", money(a["withdrawn_today"])),
                    ("Cached balance", money(a["balance"])), ("Ledger balance", money(a["ledger_balance"])),
                    ("Pending transactions", str(a["pending_txns"])), ("Pending requests", str(a["pending_requests"]))])
    with c2, ui.card("ac_ledger"):
        ui.section("Ledger entries", "Latest 25 lines for this account")
        lines = svc.account_ledger(aid)
        if lines:
            ui.table(lines, [("entry_id", "Entry", "text"), ("posted_at", "Posted", "datetime"),
                             ("txn_id", "Txn", "text"), ("txn_type", "Type", "type"),
                             ("status", "Status", "badge"), ("amount", "Amount", "signed")])
        elif lines is not None:
            ui.empty_state("No ledger entries", "", "file")
