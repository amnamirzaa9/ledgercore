"""My accounts, account details (with freeze / unfreeze / closure requests)
and open account."""

from datetime import date, timedelta

import streamlit as st

from core import session as S
from core.fmt import d, h, mask, money, spaced, title_case
from services import customer as svc
from ui import components as ui
from ui.icons import M


# ------------------------------------------------------------------ list
def render_list(user):
    accounts = svc.accounts()
    right = ui.page_header("My accounts", "Share an account number to receive money.", actions=True)
    with right:
        _, b = st.columns([1, 1.2])
        b.button("Open account", key="acc_open", icon=M["add"], type="primary", on_click=S.go, args=("c_open",))
    ui.spacer(8)

    if not accounts:
        with ui.card("noacc"):
            ui.empty_state("No accounts yet", "Open a savings or current account to get started.", "wallet")
        return

    counts = {s: sum(1 for a in accounts if a["status"] == s) for s in ("ACTIVE", "FROZEN", "CLOSED")}
    options = ["All"] + [f"{title_case(s)} ({n})" for s, n in counts.items() if n]
    choice = st.radio("Show", options, horizontal=True, key="acc_filter", label_visibility="collapsed")
    status = None if choice == "All" else choice.split(" ")[0].upper()
    shown = [a for a in accounts if status is None or a["status"] == status]

    types = {t["type_name"]: t for t in (svc.account_types() or [])}
    cols = st.columns(3)
    for i, a in enumerate(shown):
        with cols[i % 3]:
            limit = types.get(a["type_name"], {}).get("daily_limit")
            foot = f"Opened {d(a['opened_at'])}" + (f" · Daily withdrawal limit {money(limit)}" if limit else "")
            ui.account_tile(a, foot)
            st.button("View details", key=f"acc_view_{a['account_id']}", icon=M["eye"],
                      on_click=S.go, args=("c_account",), kwargs={"sel_account": a["account_id"]})
            ui.spacer(8)


# --------------------------------------------------------------- dialogs
@st.dialog("Freeze this account?")
def _freeze_dialog(a):
    ui.alert("danger", "Incoming and outgoing payments will be blocked.",
             "Only the bank can unfreeze it again, after you submit an unfreeze request.")
    ui.details([("Account", spaced(a["account_number"])), ("Bank", a["bank_name"]),
                ("Balance", money(a["balance"]))])
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="frz_cancel"):
        st.rerun()
    if c2.button("Freeze account", key="danger_frz_ok"):
        if svc.freeze(a["account_id"]):
            S.toast("Account frozen", ":material/ac_unit:")
            S.flash("success", f"Account {mask(a['account_number'])} is now frozen.")
            st.rerun()


@st.dialog("Request unfreezing")
def _unfreeze_dialog(a):
    st.write("The bank will review your request. The account stays frozen until it is approved.")
    ui.details([("Account", spaced(a["account_number"])), ("Bank", a["bank_name"])])
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="unf_cancel"):
        st.rerun()
    if c2.button("Submit request", key="unf_ok", type="primary"):
        if svc.request_unfreeze(a["account_id"], S.form_key("unfreeze")):
            S.renew_key("unfreeze")
            S.flash("success", "Unfreeze request submitted for review.")
            st.rerun()


@st.dialog("Request account closure")
def _close_dialog(a):
    ui.alert("warning", "Closing is permanent.",
             "The balance must be exactly zero, with no pending transfers or requests. "
             "The bank reviews the request before the account is closed.")
    ui.details([("Account", spaced(a["account_number"])), ("Balance", money(a["balance"]))])
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="cls_cancel"):
        st.rerun()
    if c2.button("Request closure", key="danger_cls_ok"):
        if svc.request_closure(a["account_id"], S.form_key("closure")):
            S.renew_key("closure")
            S.flash("success", "Closure request submitted for review.")
            st.rerun()


# ----------------------------------------------------------------- detail
def render_detail(user):
    account_id = st.session_state.get("sel_account")
    a = svc.account(account_id) if account_id else None
    st.button("Back to accounts", key="link_back_acc", icon=M["back"], on_click=S.go, args=("c_accounts",))
    if not a:
        ui.alert("info", "Choose an account", "Open an account from My accounts to see its details.")
        return
    S.show_flash()

    left, right = st.columns([1.7, 1], gap="medium")
    with left:
        ui.html(f'<div class="lc-hero"><div class="col"><div class="l">{h(a["bank_name"])} · '
                f'{h(title_case(a["type_name"]))} account</div>'
                f'<div class="big">{h(money(a["balance"]))}</div>'
                f'<div class="s lc-mono" style="font-size:.9rem;color:#C9D6E8">{h(spaced(a["account_number"]))}</div></div>'
                f'<div class="col sep" style="flex:0 0 auto"><div class="l">Status</div>'
                f'<div class="mval">{ui.badge(a["status"])}</div>'
                f'<div class="l" style="margin-top:10px">Opened</div><div class="mval">{h(d(a["opened_at"]))}</div></div></div>')
    with right:
        with ui.card("acc_actions"):
            ui.section("Actions")
            active = a["status"] == "ACTIVE"
            c1, c2 = st.columns(2)
            c1.button("Deposit", key="ad_dep", icon=M["deposit"], disabled=not active,
                      on_click=S.go, args=("c_deposit",), kwargs={"cash_account": a["account_id"]})
            c2.button("Withdraw", key="ad_wd", icon=M["withdraw"], disabled=not active,
                      on_click=S.go, args=("c_withdraw",), kwargs={"cash_account": a["account_id"]})
            c1, c2 = st.columns(2)
            c1.button("Statement", key="ad_stmt", icon=M["statement"], disabled=a["status"] == "CLOSED",
                      on_click=S.go, args=("c_statements",), kwargs={"stmt_account": a["account_id"]})
            if a["status"] == "ACTIVE":
                if c2.button("Freeze", key="ad_frz", icon=M["freeze"]):
                    _freeze_dialog(a)
            elif a["status"] == "FROZEN":
                if c2.button("Unfreeze", key="ad_unf", icon=M["unlock"]):
                    _unfreeze_dialog(a)
            if a["status"] != "CLOSED":
                if st.button("Request closure", key="ad_cls", icon=M["archive"]):
                    _close_dialog(a)

    tab_tx, tab_info, tab_req = st.tabs(["Transactions", "Account details", "Requests"])
    with tab_tx:
        _history(a)
    with tab_info:
        types = {t["type_name"]: t for t in (svc.account_types() or [])}
        limit = types.get(a["type_name"], {}).get("daily_limit")
        with ui.card("acc_info"):
            ui.details([("Account holder", user["full_name"]), ("Account number", spaced(a["account_number"])),
                        ("Bank", a["bank_name"]), ("Account type", title_case(a["type_name"])),
                        ("Daily withdrawal limit", money(limit) if limit else "No limit"),
                        ("Status", ui.badge(a["status"]), True), ("Opened", d(a["opened_at"]))])
    with tab_req:
        reqs = [r for r in (svc.requests() or []) if r["account_id"] == a["account_id"]]
        if reqs:
            ui.table(reqs, [("request_id", "Request #", "text"), ("request_type", "Type", "title"),
                            ("amount", "Amount", "money"), ("status", "Status", "badge"),
                            ("requested_at", "Submitted", "datetime"), ("reason", "Note", "text")])
        else:
            ui.empty_state("No requests for this account", "", "clipboard")


def _history(a):
    c1, c2, c3 = st.columns([1, 1, 0.7])
    start = c1.date_input("From", date.today() - timedelta(days=30), key="ad_from")
    end = c2.date_input("To", date.today(), key="ad_to")
    page = c3.number_input("Page", min_value=1, value=1, step=1, key="ad_page")
    if start > end:
        st.warning("'From' must be on or before 'To'.")
        return
    bal = svc.balance_at(a["account_id"], end)
    if bal is not None:
        st.caption(f"Ledger balance at the end of {end:%d %b %Y}: {money(bal)}")
    res = svc.history(a["account_id"], start, end, page)
    if res is None:
        return
    lines, info = res
    if lines:
        ui.table(lines, [("posted_at", "Date", "datetime"), ("txn_type", "Type", "type"),
                         ("txn_id", "Ref #", "text"), ("status", "Status", "badge"),
                         ("amount", "Amount", "signed")])
    else:
        ui.empty_state("No transactions in this period", "Try a wider date range.", "calendar")
    if info:
        st.caption(f"Page {info['page']} of {max(int(info['total_pages'] or 0), 1)} · "
                   f"{info['total_lines']} ledger lines in total")


# ------------------------------------------------------------------- open
def render_open(user):
    st.button("Back to accounts", key="link_back_open", icon=M["back"], on_click=S.go, args=("c_accounts",))
    ui.page_header("Open a new account", "Choose a bank and an account type. The account is active immediately.")
    done = st.session_state.get("open_done")
    if done:
        with ui.card("open_done"):
            ui.result("success", "Your account is open", text=f"{done['bank']} · {done['type']} account")
            ui.details([("Account number", spaced(done["number"])), ("Status", ui.badge("ACTIVE"), True),
                        ("Opening balance", money(0))])
            c1, c2 = st.columns(2)
            c1.button("Open another", key="open_again", on_click=S.pop_state, args=("open_done",))
            c2.button("Request a deposit", key="open_dep", type="primary", on_click=S.go, args=("c_deposit",))
        return

    banks = svc.banks()
    types = svc.account_types()
    if not banks or not types:
        ui.alert("danger", "Banks or account types are unavailable",
                 "The customer login needs SELECT on BANK and ACCOUNT_TYPE (granted by 299_security_roles.sql).")
        return
    left, right = st.columns([1.5, 1], gap="medium")
    with left:
        with ui.card("open_form"):
            bank_names = {b["bank_id"]: f'{b["bank_name"]} ({b["bank_code"]})' for b in banks}
            bank_id = st.selectbox("Bank", list(bank_names), format_func=bank_names.get, key="open_bank")
            type_map = {t["account_type_id"]: t for t in types}
            type_id = st.radio(
                "Account type", list(type_map), key="open_type",
                format_func=lambda i: f'{title_case(type_map[i]["type_name"])} · daily withdrawal limit '
                                      f'{money(type_map[i]["daily_limit"]) if type_map[i]["daily_limit"] else "none"}')
            agree = st.checkbox("I confirm the details above are correct.", key="open_agree")
            submit = st.button("Open account", key="open_submit", type="primary", disabled=not agree)
    with right:
        with ui.card("open_info"):
            ui.section("What happens next")
            ui.timeline([("check", "teal", "Account opens instantly", "With a 16-digit account number"),
                         ("arrow-down", "blue", "Fund it", "Submit a deposit request, or receive a transfer"),
                         ("shield", "navy", "Bank review", "Cash requests are approved by the bank")])
    if submit:
        new = svc.open_account(user["customer_id"], bank_id, type_id)
        if new is not None:
            st.session_state["open_done"] = {"number": new.get("account_number", ""),
                                             "bank": bank_names[bank_id].split(" (")[0],
                                             "type": title_case(type_map[type_id]["type_name"])}
            S.toast("New account opened", ":material/celebration:")
            st.rerun()
