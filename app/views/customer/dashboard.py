"""Customer dashboard: balance overview, quick actions, recent activity,
accounts and pending requests."""

from datetime import date

import streamlit as st

from core import session as S
from core.fmt import first_name, greeting, h, mask, money, request_type_label, time_ago, title_case
from services import customer as svc
from ui import components as ui
from ui.icons import M


def render(user):
    accounts = svc.accounts()
    rows = svc.activity()
    reqs = svc.requests() or []
    pending = [r for r in reqs if r["status"] == "PENDING"]
    news = svc.new_incoming(rows)

    right = ui.page_header(f"{greeting()}, {first_name(user)}",
                           f"{date.today():%A, %d %B %Y} · here is where your money stands.", actions=True)
    with right:
        a, b = st.columns(2)
        a.button("Deposit request", key="dash_dep", icon=M["deposit"], on_click=S.go, args=("c_deposit",))
        b.button("Transfer money", key="dash_send", icon=M["send"], type="primary", on_click=S.go, args=("c_transfer",))
    ui.spacer(10)

    if not accounts:
        with ui.card("welcome"):
            ui.empty_state("You don't have a bank account yet",
                           "Open a savings or current account to start receiving money.", "wallet")
            _, mid, _ = st.columns([1, 1, 1])
            mid.button("Open my first account", key="dash_open", type="primary", icon=M["add"],
                       on_click=S.go, args=("c_open",))
        return

    ui.balance_hero(accounts)

    quick = [("Transfer", "send", "c_transfer"), ("Deposit", "deposit", "c_deposit"),
             ("Withdraw", "withdraw", "c_withdraw"), ("Statement", "statement", "c_statements"),
             ("Open account", "add", "c_open")]
    cols = st.columns(len(quick))
    for col, (label, ic, page) in zip(cols, quick):
        col.button(label, key=f"quick_{page}", icon=M[ic], on_click=S.go, args=(page,))
    ui.spacer(14)

    left, side = st.columns([1.65, 1], gap="medium")
    with left:
        with ui.card("recent"):
            head, link = st.columns([3, 1], vertical_alignment="center")
            with head:
                ui.section("Recent transactions", "Your latest money in and out")
            link.button("View all", key="linkr_all_tx", on_click=S.go, args=("c_transactions",))
            if rows is None:
                ui.alert("warning", "Activity is unavailable",
                         S.run_cache().get("activity_error", "sp_my_activity could not be called."))
            elif rows:
                ui.activity_list(rows[:7])
            else:
                ui.empty_state("No transactions yet", "Submit a deposit request to fund your account.", "activity")

    with side:
        if news:
            with ui.card("news"):
                ui.section("New incoming payments", f"{len(news)} unread")
                ui.timeline([("arrow-in", "green", f'{r["title"]} · +{money(r["amount"])}', time_ago(r["posted_at"]))
                             for r in news[:4]])
                if st.button("Mark all as read", key="dash_mark", icon=M["done_all"]):
                    err = svc.mark_seen()
                    if err:
                        st.error(err)
                    else:
                        st.rerun()

        with ui.card("accts"):
            head, link = st.columns([3, 1.3], vertical_alignment="center")
            with head:
                ui.section("My accounts")
            link.button("Manage", key="linkr_accts", on_click=S.go, args=("c_accounts",))
            items = "".join(
                f'<div class="lc-kv"><span class="k">{h(title_case(a["type_name"]))} {h(mask(a["account_number"]))}'
                f'<br><span style="font-size:.72rem">{h(a["bank_name"])}</span></span>'
                f'<span class="v">{h(money(a["balance"]))}<br>{ui.badge(a["status"])}</span></div>'
                for a in accounts)
            ui.html(items)

        with ui.card("pending"):
            head, link = st.columns([3, 1.3], vertical_alignment="center")
            with head:
                ui.section("Pending requests", "Waiting for bank review")
            link.button("All requests", key="linkr_reqs", on_click=S.go, args=("c_requests",))
            if pending:
                ui.timeline([("clock", "amber",
                              f'{request_type_label(r["request_type"])}'
                              + (f' · {money(r["amount"])}' if r["amount"] is not None else ""),
                              f'{mask(r["account_number"])} · {time_ago(r["requested_at"])}')
                             for r in pending[:4]])
            else:
                ui.empty_state("Nothing pending", "Requests you submit will appear here.", "check-circle")
