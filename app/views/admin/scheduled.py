"""Scheduled payments (kept from the original app): list standing orders
and pay all due ones now with sp_run_scheduled_payments."""

from datetime import datetime

import streamlit as st

from core import session as S
from core.fmt import money
from services import admin as svc
from ui import components as ui
from ui.icons import M


@st.dialog("Pay all due payments now?")
def _run(due):
    st.write(f"{due} scheduled payment(s) are due. Each is posted separately; a payment that fails "
             "(for example, insufficient funds) is skipped and tried again next run.")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="sch_cancel"):
        st.rerun()
    if c2.button("Pay due payments", key="sch_ok", type="primary", icon=M["play"]):
        if svc.run_scheduled():
            S.flash("success", "Due scheduled payments were processed.")
            st.rerun()


def render(user):
    right = ui.page_header("Scheduled payments", "Standing orders that pay automatically.", actions=True)
    rows = svc.scheduled_payments()
    if rows is None:
        return
    now = datetime.now()
    due = [r for r in rows if r["is_active"] and r["next_run_at"] <= now]
    with right:
        _, b = st.columns([1, 1.4])
        if b.button("Pay due now", key="sch_run", type="primary", icon=M["play"], disabled=not due):
            _run(len(due))
    ui.spacer(6)
    ui.kpi_row([("Scheduled payments", f"{len(rows)}", "", "calendar", "navy"),
                ("Active", f"{sum(1 for r in rows if r['is_active'])}", "", "check-circle", "green"),
                ("Due now", f"{len(due)}", "next run in the past", "clock", "amber"),
                ("Active monthly value", money(sum((r["amount"] for r in rows if r["is_active"]
                                                   and r["frequency"] == "MONTHLY"), 0)), "", "banknote", "teal")])
    with ui.card("sch_list"):
        if rows:
            ui.table([dict(r, active="Yes" if r["is_active"] else "No") for r in rows],
                     [("schedule_id", "#", "text"), ("payer", "Payer", "text"), ("from_account", "From", "mono"),
                      ("payee", "Payee", "text"), ("to_account", "To", "mono"), ("amount", "Amount", "money"),
                      ("frequency", "Frequency", "title"), ("next_run_at", "Next run", "datetime"),
                      ("active", "Active", "text")],
                     highlight=lambda r: r["is_active"] and r["next_run_at"] <= now)
        else:
            ui.empty_state("No scheduled payments", "", "calendar")
    st.caption("A MySQL EVENT also runs these daily when the server's event scheduler is enabled. "
               "Creating or editing schedules is not supported by the current procedures.")
