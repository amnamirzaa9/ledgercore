"""Activity log, derived from records the schema already keeps. There is no
dedicated audit table, so logins, failed attempts and admin page views are
not available."""

from datetime import date, timedelta

import streamlit as st

from services import admin as svc
from ui import components as ui
from views.admin.dashboard import FEED_STYLE

KINDS = {"All events": None, "Requests": ["REQUEST_"], "Settlements": ["SETTLED"], "Reversals": ["REVERSAL"],
         "Reconciliation": ["RECON_"]}


def render(user):
    ui.page_header("Activity log", "Operational events recorded by the ledger and request workflow.")
    ui.alert("warning", "Derived activity, not a full audit trail",
             "The current schema has no audit-log table. This page lists events already recorded in "
             "ACCOUNT_REQUEST, INTERBANK_TRANSFER, TRANSACTIONS and RECON_RUN. Logins and failed "
             "sign-in attempts are not recorded by the backend.")
    with ui.card("act_filters"):
        c1, c2, c3 = st.columns([1.2, 1.5, 0.8])
        kind = c1.selectbox("Event type", list(KINDS), key="act_kind")
        period = c2.date_input("Period", (date.today() - timedelta(days=30), date.today()), key="act_period")
        limit = c3.selectbox("Show", [50, 100, 200], key="act_limit")
    start, end = (period if isinstance(period, (tuple, list)) and len(period) == 2
                  else (date.today() - timedelta(days=30), date.today()))
    rows = svc.activity_feed(limit, start, end, KINDS[kind])
    if rows is None:
        return
    with ui.card("act_list"):
        if not rows:
            ui.empty_state("No events in this period", "Widen the period or change the event type.", "activity")
            return
        ui.table(rows, [("at", "Time", "datetime"), ("kind", "Event", "text"), ("text", "Details", "text"),
                        ("actor", "By", "text"), ("amount", "Amount", "money")],
                 raw={"kind": lambda r: ui.badge(r["kind"].replace("REQUEST_", "").replace("RECON_", "Recon ")
                                                 .replace("_", " ").title(),
                                                 FEED_STYLE.get(r["kind"], ("", "grey"))[1]
                                                 .replace("navy", "blue"))})
