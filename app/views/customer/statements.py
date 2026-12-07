"""Statements (sp_generate_statement: persists the statement and returns
header + lines with running balances)."""

import csv
import io
from datetime import date, timedelta
from decimal import Decimal

import streamlit as st

from core.fmt import d, h, money, spaced, title_case
from ui import components as ui
from ui.icons import M
from services import customer as svc
from views.customer.transfer import account_picker


def _period(choice):
    today = date.today()
    first = today.replace(day=1)
    if choice == "This month":
        return first, today
    if choice == "Last month":
        last_end = first - timedelta(days=1)
        return last_end.replace(day=1), last_end
    if choice == "Last 90 days":
        return today - timedelta(days=89), today
    return today - timedelta(days=29), today


def _csv(account, head, lines):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["statement_id", head.get("statement_id"), "account", account["account_number"]])
    w.writerow(["period", head["period_start"], head["period_end"]])
    w.writerow(["opening_balance", head["opening_balance"], "closing_balance", head["closing_balance"]])
    w.writerow([])
    w.writerow(["posted_at", "entry_id", "money_in", "money_out", "running_balance"])
    for l in lines:
        w.writerow([l["posted_at"], l["entry_id"], l["amount"] if l["direction"] == "C" else "",
                    l["amount"] if l["direction"] == "D" else "", l["running_balance"]])
    return buf.getvalue().encode("utf-8")


def render(user):
    ui.page_header("Statements", "Generate a statement for any period. Print it or export it as CSV.")
    with ui.card("st_form"):
        c1, c2, c3, c4 = st.columns([1.6, 1, 1, 1], vertical_alignment="bottom")
        with c1:
            account = account_picker("Account", "st_acc", active_only=False,
                                     default_id=st.session_state.pop("stmt_account", None))
        if not account:
            return
        preset = c2.selectbox("Period", ["This month", "Last month", "Last 30 days", "Last 90 days", "Custom"],
                              key="st_preset")
        if preset == "Custom":
            start = c3.date_input("From", date.today().replace(day=1), key="st_from")
            end = c4.date_input("To", date.today(), key="st_to")
        else:
            start, end = _period(preset)
            c3.text_input("From", d(start), disabled=True, key=f"st_from_ro_{preset}")
            c4.text_input("To", d(end), disabled=True, key=f"st_to_ro_{preset}")
        make = st.button("Generate statement", key="st_make", type="primary", icon=M["statement"])

    if make:
        if start > end:
            st.error("The start date must be on or before the end date.")
        elif end > date.today():
            st.error("The end date cannot be in the future.")
        else:
            res = svc.generate_statement(account["account_id"], start, end)
            if res:
                st.session_state["st_result"] = {"account": account, "head": res[0], "lines": res[1]}

    out = st.session_state.get("st_result")
    if not out:
        with ui.card("st_empty"):
            ui.empty_state("No statement yet", "Choose an account and a period, then generate.", "file")
        return
    account, head, lines = out["account"], out["head"], out["lines"]
    if not head:
        ui.alert("danger", "The statement could not be generated.")
        return
    money_in = sum((l["amount"] for l in lines if l["direction"] == "C"), Decimal("0"))
    money_out = sum((l["amount"] for l in lines if l["direction"] == "D"), Decimal("0"))

    with ui.card("st_doc"):
        top, act = st.columns([3, 1.2], vertical_alignment="center")
        with top:
            ui.html(f'<div class="lc-label">Statement #{h(head.get("statement_id"))}</div>'
                    f'<div class="lc-h2" style="font-size:1.15rem">{h(account["bank_name"])} · '
                    f'{h(title_case(account["type_name"]))} account</div>'
                    f'<div class="lc-sub">{h(user["full_name"])} · <span class="lc-mono">'
                    f'{h(spaced(account["account_number"]))}</span> · {h(d(head["period_start"]))} – '
                    f'{h(d(head["period_end"]))}</div>')
        act.download_button("Download CSV", _csv(account, head, lines), key="st_csv", icon=M["download"],
                            file_name=f"statement-{head.get('statement_id')}.csv", mime="text/csv")
        ui.spacer(8)
        ui.kpi_row([("Opening balance", money(head["opening_balance"]), d(head["period_start"]), "wallet", "navy"),
                    ("Money in", money(money_in), f"{sum(1 for l in lines if l['direction'] == 'C')} credits",
                     "arrow-in", "green"),
                    ("Money out", money(money_out), f"{sum(1 for l in lines if l['direction'] == 'D')} debits",
                     "arrow-out", "grey"),
                    ("Closing balance", money(head["closing_balance"]), d(head["period_end"]), "scale", "teal")])
        if lines:
            ui.table([{"posted_at": l["posted_at"], "entry_id": l["entry_id"],
                       "in": l["amount"] if l["direction"] == "C" else None,
                       "out": l["amount"] if l["direction"] == "D" else None,
                       "running_balance": l["running_balance"]} for l in lines],
                     [("posted_at", "Date", "datetime"), ("entry_id", "Entry #", "text"),
                      ("in", "Money in", "money"), ("out", "Money out", "money"),
                      ("running_balance", "Balance", "money")])
        else:
            ui.empty_state("No money moved in this period", "", "calendar")
        st.caption("Tip: press Ctrl + P to print this statement or save it as PDF.")
