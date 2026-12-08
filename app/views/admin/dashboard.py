"""Admin dashboard: operational status, KPIs, volume chart, latest
transactions and recent activity."""

from datetime import date, timedelta

import streamlit as st

from core import session as S
from core.fmt import first_name, greeting, h, money, time_ago, txn_type_label
from services import admin as svc
from ui import components as ui
from ui.icons import M

FEED_STYLE = {
    "REQUEST_SUBMITTED": ("clipboard", "amber"), "REQUEST_APPROVED": ("check", "green"),
    "REQUEST_REJECTED": ("x", "red"), "REQUEST_CANCELLED": ("undo", "grey"),
    "SETTLED": ("transfer", "teal"), "REVERSAL": ("undo", "blue"),
    "RECON_COMPLETED": ("scale", "green"), "RECON_UNBALANCED": ("alert", "red"),
}


def feed_items(rows):
    return [(*FEED_STYLE.get(r["kind"], ("activity", "grey")), r["text"],
             " · ".join(x for x in (time_ago(r["at"]), r.get("actor") or "",
                                    money(r["amount"]) if r.get("amount") is not None else "") if x))
            for r in rows]


def txn_party(r, side):
    """Readable 'from'/'to' text for a transaction row."""
    if side == "to" and r.get("dest_account_number") and r["txn_type"] == "INTER_TRANSFER":
        return f"{r['dest_account_number']} ({r['dest_bank']})"
    owner = r[f"{side}_owner"]
    kind = r[f"{side}_kind"]
    if kind != "CUSTOMER":
        return f"{r[f'{side}_bank']} {kind.title()}"
    return f"{owner} · {r[f'{side}_account'][-4:]}"


def render(user):
    o = svc.overview()
    if not o:
        return
    recon = svc.last_recon()
    right = ui.page_header("Operations overview", f"{greeting()}, {first_name(user)} · {date.today():%A, %d %B %Y}",
                           actions=True)
    with right:
        a, b = st.columns(2)
        a.button("Reports", key="ad_rep", icon=M["reports"], on_click=S.go, args=("a_reports",))
        b.button("Approvals", key="ad_appr", icon=M["approvals"], type="primary", on_click=S.go, args=("a_approvals",))
    ui.spacer(10)

    if recon:
        recon_line = f'{"Balanced" if recon["status"] == "COMPLETED" else "Unbalanced"}'
        recon_sub = f'Run #{recon["recon_id"]} · {time_ago(recon["run_at"])} · {recon["discrepancies"]} discrepancies'
    else:
        recon_line, recon_sub = "Not run yet", "Run reconciliation to verify the ledger"
    ui.html(f'<div class="lc-hero">'
            f'<div class="col"><div class="l">Settlement queue</div><div class="big" style="font-size:1.35rem">'
            f'{o["pending"]} pending</div><div class="s">{h(money(o["pending_amount"]))} awaiting inter-bank settlement</div></div>'
            f'<div class="col sep"><div class="l">Approval queue</div><div class="big" style="font-size:1.35rem">'
            f'{o["pending_requests"]} requests</div><div class="s">Deposits, withdrawals and account changes</div></div>'
            f'<div class="col sep"><div class="l">Reconciliation</div><div class="big" style="font-size:1.35rem">'
            f'{h(recon_line)}</div><div class="s">{h(recon_sub)}</div></div></div>')

    ui.kpi_row([("Customers", f"{o['customers']:,}", "registered customers", "users", "navy"),
                ("Open accounts", f"{o['accounts']:,}", f"{o['frozen']} frozen", "wallet", "blue"),
                ("Customer balances", money(o["customer_money"]), "money held in customer accounts", "landmark", "teal"),
                ("Transactions today", f"{o['today']:,}", money(o["today_amount"]), "activity", "amber")])

    left, side = st.columns([1.65, 1], gap="medium")
    with left, ui.card("vol"):
        head, toggle = st.columns([2, 1.3], vertical_alignment="center")
        with head:
            ui.section("Transaction volume", "Last 7 days, settlement legs excluded")
        metric = toggle.radio("Metric", ["Amount", "Count"], horizontal=True, key="dash_metric",
                              label_visibility="collapsed")
        vol = svc.volume_by_day(7) or []
        ui.bar_chart([f"{r['day']:%a}" for r in vol],
                     [r["amount"] if metric == "Amount" else r["n"] for r in vol], highlight_last=True)
    with side, ui.card("bytype"):
        ui.section("By type", "Last 30 days, settlement legs excluded")
        rows = svc.by_type(date.today() - timedelta(days=29), date.today()) or []
        if rows:
            ui.progress_list([(txn_type_label(r["txn_type"]), r["amount"], f'{r["n"]} txns') for r in rows])
        else:
            ui.empty_state("No transactions", "", "chart")

    left, side = st.columns([1.65, 1], gap="medium")
    with left, ui.card("latest"):
        head, link = st.columns([3, 1], vertical_alignment="center")
        with head:
            ui.section("Latest transactions")
        link.button("View all", key="linkr_ad_tx", on_click=S.go, args=("a_transactions",))
        rows = svc.latest_transactions(8)
        if rows:
            ui.table(rows, [("txn_id", "Ref", "text"), ("created_at", "Time", "datetime"),
                            ("txn_type", "Type", "type"), ("from", "From", "text"), ("to", "To", "text"),
                            ("amount", "Amount", "money"), ("status", "Status", "badge")],
                     raw={"from": lambda r: h(txn_party(r, "from")), "to": lambda r: h(txn_party(r, "to"))})
        elif rows is not None:
            ui.empty_state("No transactions yet", "", "activity")
    with side, ui.card("feed"):
        head, link = st.columns([3, 1.2], vertical_alignment="center")
        with head:
            ui.section("Recent activity")
        link.button("Activity log", key="linkr_ad_act", on_click=S.go, args=("a_activity",))
        feed = svc.activity_feed(6)
        if feed:
            ui.timeline(feed_items(feed))
        elif feed is not None:
            ui.empty_state("No activity yet", "", "activity")
