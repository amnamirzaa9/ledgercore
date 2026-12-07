"""Transactions: filterable history (sp_my_activity) with a details panel."""

import csv
import io
from datetime import date, timedelta

import streamlit as st

from core import session as S
from core.fmt import dt, mask, money, spaced, txn_type_label
from services import customer as svc
from ui import components as ui
from ui.icons import M

PAGE = 15


@st.dialog("Transaction details", width="large")
def _details(r, accounts):
    money_in = r["direction"] == "C"
    acc = next((a for a in accounts if a["account_id"] == r["my_account_id"]), None)
    ui.result("success" if r["state"] in ("Completed", "Delivered") else
              ("pending" if r["state"] == "On its way" else "error"),
              r["title"], amount=r["amount"],
              text=("Money in" if money_in else "Money out") + f" · {dt(r['posted_at'])}")
    ui.details([("Reference", f"#{r['txn_id']}"), ("Type", txn_type_label(r["txn_type"])),
                ("Status", ui.badge(r["state"]), True), ("Ledger status", ui.badge(r["status"]), True),
                ("Your account", f"{acc['bank_name']} · {spaced(r['my_account'])}" if acc else spaced(r["my_account"])),
                ("Direction", "Credit (money in)" if money_in else "Debit (money out)"),
                ("Ledger entry", f"#{r['entry_id']}")])
    if r["state"] == "On its way":
        ui.alert("info", "Waiting for inter-bank settlement",
                 "The money has left your account and will be credited after the bank runs settlement. "
                 "If the receiver's account is invalid, the bank refunds it to you.")


def _csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["posted_at", "reference", "account", "type", "description", "direction", "amount", "status"])
    for r in rows:
        w.writerow([r["posted_at"], r["txn_id"], r["my_account"], r["txn_type"], r["title"],
                    "IN" if r["direction"] == "C" else "OUT", r["amount"], r["state"]])
    return buf.getvalue().encode("utf-8")


def render(user):
    rows = svc.activity()
    accounts = svc.accounts()
    right = ui.page_header("Transactions", "Every rupee in and out of your accounts.", actions=True)
    if rows is None:
        ui.alert("danger", "Transactions are unavailable",
                 S.run_cache().get("activity_error", "sp_my_activity could not be called."))
        return

    with ui.card("tx_filters"):
        c1, c2, c3, c4 = st.columns([1.3, 1, 1, 1.4])
        names = {0: "All accounts"}
        names.update({a["account_id"]: f"{a['bank_name']} · {mask(a['account_number'])}" for a in accounts})
        acc = c1.selectbox("Account", list(names), format_func=names.get, key="tx_acc")
        direction = c2.selectbox("Direction", ["All", "Money in", "Money out"], key="tx_dir")
        types = sorted({r["txn_type"] for r in rows})
        kind = c3.selectbox("Type", ["All"] + types, key="tx_type",
                            format_func=lambda t: "All types" if t == "All" else txn_type_label(t))
        default_start = min((r["posted_at"].date() for r in rows), default=date.today() - timedelta(days=30))
        period = c4.date_input("Period", (default_start, date.today()), key="tx_period")
        search = st.text_input("Search", key="tx_search", placeholder="Search description or reference #",
                               label_visibility="collapsed")

    start, end = (period if isinstance(period, (tuple, list)) and len(period) == 2
                  else (date(2000, 1, 1), date.today()))
    needle = search.strip().lower()
    shown = [r for r in rows
             if (acc == 0 or r["my_account_id"] == acc)
             and (direction == "All" or (r["direction"] == "C") == (direction == "Money in"))
             and (kind == "All" or r["txn_type"] == kind)
             and start <= r["posted_at"].date() <= end
             and (not needle or needle in str(r["title"]).lower() or needle == str(r["txn_id"]))]

    with right:
        a, b = st.columns(2)
        if svc.new_incoming(rows):
            if a.button("Mark all read", key="tx_mark", icon=M["done_all"]):
                err = svc.mark_seen()
                if err:
                    st.error(err)
                else:
                    st.rerun()
        b.download_button("Export CSV", _csv(shown), file_name=f"ledgercore-transactions-{date.today()}.csv",
                          mime="text/csv", key="tx_csv", icon=M["download"], disabled=not shown)
    ui.spacer(6)

    money_in = sum((r["amount"] for r in shown if r["direction"] == "C"), 0)
    money_out = sum((r["amount"] for r in shown if r["direction"] == "D"), 0)
    waiting = sum(1 for r in shown if r["state"] == "On its way")
    ui.kpi_row([("Transactions", f"{len(shown):,}", "matching your filters", "activity", "navy"),
                ("Money in", money(money_in), "credits", "arrow-in", "green"),
                ("Money out", money(money_out), "debits", "arrow-out", "grey"),
                ("On its way", f"{waiting}", "inter-bank, awaiting settlement", "hourglass", "amber")])

    with ui.card("tx_list"):
        if not shown:
            ui.empty_state("No transactions match", "Change the filters or the period.", "search")
        else:
            pages = max((len(shown) + PAGE - 1) // PAGE, 1)
            page = min(st.session_state.get("tx_page", 1), pages)
            chunk = shown[(page - 1) * PAGE: page * PAGE]
            for r in chunk:
                c_row, c_btn = st.columns([12, 1.3], vertical_alignment="center")
                with c_row:
                    ui.html(ui.activity_row(r, show_account=(acc == 0)))
                if c_btn.button("View", key=f"linkr_tx_{r['entry_id']}"):
                    _details(r, accounts)
            p1, p2, p3 = st.columns([1, 2, 1], vertical_alignment="center")
            p1.button("Previous", key="tx_prev", icon=M["back"], disabled=page <= 1,
                      on_click=S.set_state, args=("tx_page", page - 1))
            p2.caption(f"Page {page} of {pages} · {len(shown)} transactions")
            p3.button("Next", key="tx_next", icon=M["next"], disabled=page >= pages,
                      on_click=S.set_state, args=("tx_page", page + 1))
    if len(rows) >= svc.ACTIVITY_LIMIT:
        st.caption(f"Showing your latest {svc.ACTIVITY_LIMIT} ledger lines (the limit of sp_my_activity). "
                   "Use an account's details page for full date-range history.")
