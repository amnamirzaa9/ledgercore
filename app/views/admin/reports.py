"""Reports: transaction volumes by day, type and bank for a period, with CSV export."""

import csv
import io
from datetime import date, timedelta
from decimal import Decimal

import streamlit as st

from core.fmt import money, txn_type_label
from services import admin as svc
from ui import components as ui
from ui.icons import M

PRESETS = {"Last 7 days": 7, "Last 30 days": 30, "Last 90 days": 90}


def _csv(daily):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["day", "transactions", "deposits", "withdrawals", "same_bank", "inter_bank", "reversals"])
    for r in daily:
        w.writerow([r["day"], r["n"], r["deposits"], r["withdrawals"], r["intra"], r["inter"], r["reversals"]])
    return buf.getvalue().encode("utf-8")


def render(user):
    right = ui.page_header("Reports", "Transaction volumes from the ledger, by day, type and bank.", actions=True)
    with ui.card("rep_filters"):
        c1, c2, c3 = st.columns([1.2, 1, 1])
        preset = c1.selectbox("Period", list(PRESETS) + ["Custom"], index=1, key="rep_preset")
        if preset == "Custom":
            start = c2.date_input("From", date.today() - timedelta(days=30), key="rep_from")
            end = c3.date_input("To", date.today(), key="rep_to")
        else:
            start, end = date.today() - timedelta(days=PRESETS[preset] - 1), date.today()
            c2.text_input("From", f"{start:%d %b %Y}", disabled=True, key=f"rep_f_{preset}")
            c3.text_input("To", f"{end:%d %b %Y}", disabled=True, key=f"rep_t_{preset}")
    if start > end:
        st.error("'From' must be on or before 'To'.")
        return
    daily = svc.report_daily(start, end)
    types = svc.by_type(start, end)
    banks = svc.report_by_bank(start, end)
    if daily is None or types is None or banks is None:
        return
    with right:
        _, b = st.columns([1, 1.3])
        b.download_button("Export CSV", _csv(daily), file_name=f"ledgercore-report-{start}-{end}.csv",
                          mime="text/csv", key="rep_csv", icon=M["download"], disabled=not daily)
    ui.spacer(6)
    t = {r["txn_type"]: r for r in types}
    get = lambda k: t.get(k, {"n": 0, "amount": Decimal("0")})  # noqa: E731
    ui.kpi_row([("Deposits", money(get("DEPOSIT")["amount"]), ui.plural(get("DEPOSIT")["n"], "transaction"), "arrow-down", "green"),
                ("Withdrawals", money(get("WITHDRAWAL")["amount"]), ui.plural(get("WITHDRAWAL")["n"], "transaction"), "arrow-up", "red"),
                ("Transfers", money(get("INTRA_TRANSFER")["amount"] + get("INTER_TRANSFER")["amount"]),
                 f'{get("INTRA_TRANSFER")["n"]} same-bank · {get("INTER_TRANSFER")["n"]} inter-bank', "transfer", "teal"),
                ("Reversals", money(get("REVERSAL")["amount"]), ui.plural(get("REVERSAL")["n"], "refund"), "undo", "amber")])
    if not daily:
        with ui.card("rep_empty"):
            ui.empty_state("No transactions in this period", "Choose a wider period.", "chart")
        return

    left, side = st.columns([1.65, 1], gap="medium")
    with left, ui.card("rep_chart"):
        ui.section("Daily volume", "Customer-facing transactions (settlement legs excluded)")
        by_day = {r["day"]: r for r in daily}
        days = [(start + timedelta(days=i)) for i in range((end - start).days + 1)]
        if len(days) > 31:  # group by week for long periods
            buckets = {}
            for dday in days:
                key = dday - timedelta(days=dday.weekday())
                r = by_day.get(dday)
                buckets[key] = buckets.get(key, Decimal("0")) + (
                    (r["deposits"] + r["withdrawals"] + r["intra"] + r["inter"]) if r else 0)
            ui.bar_chart([f"{k:%d %b}" for k in buckets], list(buckets.values()))
        else:
            vals = [(lambda r: (r["deposits"] + r["withdrawals"] + r["intra"] + r["inter"]) if r else 0)(by_day.get(x))
                    for x in days]
            ui.bar_chart([f"{x:%d}" for x in days], vals)
    with side, ui.card("rep_types"):
        ui.section("By type")
        ui.progress_list([(txn_type_label(r["txn_type"]), r["amount"], f'{r["n"]} txns') for r in types])

    left, side = st.columns([1.65, 1], gap="medium")
    with left, ui.card("rep_daily"):
        ui.section("Daily breakdown")
        ui.table(daily, [("day", "Day", "date"), ("n", "Txns", "number"), ("deposits", "Deposits", "money"),
                         ("withdrawals", "Withdrawals", "money"), ("intra", "Same-bank", "money"),
                         ("inter", "Inter-bank", "money"), ("reversals", "Reversals", "money")])
    with side, ui.card("rep_banks"):
        ui.section("Outgoing by bank", "Withdrawals and transfers sent")
        ui.table(banks, [("bank_code", "Bank", "text"), ("n", "Txns", "number"), ("amount", "Amount", "money")])
