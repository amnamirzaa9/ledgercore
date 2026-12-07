"""Transaction monitoring: server-side filtered, paged list with a details
panel showing the double-entry ledger lines."""

import csv
import io
from datetime import date, timedelta

import streamlit as st

from core import session as S
from core.fmt import dt, h, money, txn_type_label
from services import admin as svc
from ui import components as ui
from ui.icons import M
from views.admin.dashboard import txn_party

TYPES = ["All", "DEPOSIT", "WITHDRAWAL", "INTRA_TRANSFER", "INTER_TRANSFER", "SETTLEMENT", "REVERSAL"]
STATUSES = ["All", "PENDING", "POSTED", "SETTLED", "FAILED", "REVERSED"]


@st.dialog("Transaction details", width="large")
def _details(txn_id):
    t = svc.transaction(txn_id)
    if not t:
        st.warning("Transaction not found.")
        return
    top_l, top_r = st.columns([2, 1])
    with top_l:
        ui.html(f'<div class="lc-label">Transaction #{t["txn_id"]}</div>'
                f'<div style="font-size:1.6rem;font-weight:700">{h(money(t["amount"]))}</div>'
                f'<div class="lc-sub">{h(txn_type_label(t["txn_type"]))} · {h(dt(t["created_at"]))}</div>')
    with top_r:
        ui.html(f'<div style="text-align:right;margin-top:8px">{ui.badge(t["status"])}</div>')
    ui.details([("From", f"{txn_party(t, 'from')} · {t['from_account']}"),
                ("To", f"{txn_party(t, 'to')} · {t['to_account']}"),
                ("Idempotency key", t["idempotency_key"])]
               + ([("Destination", f"{t['dest_account_number']} at {t['dest_bank']}"),
                   ("Settled at", dt(t["settled_at"]) if t["settled_at"] else "Not settled"),
                   ("Failure reason", t["failure_reason"] or "-")] if t["dest_account_number"] else []))
    ui.spacer(6)
    ui.section("Ledger lines", "Debits must equal credits")
    lines = svc.transaction_lines(txn_id) or []
    if lines:
        ui.table(lines, [("entry_id", "Entry", "text"), ("account_number", "Account", "mono"),
                         ("owner", "Owner", "text"), ("bank_code", "Bank", "text"),
                         ("direction", "D/C", "text"), ("amount", "Amount", "money")])
        debits = sum((l["amount"] for l in lines if l["direction"] == "D"), 0)
        credits = sum((l["amount"] for l in lines if l["direction"] == "C"), 0)
        if debits == credits:
            ui.alert("success", f"Balanced: debits {money(debits)} = credits {money(credits)}")
        else:
            ui.alert("danger", f"Unbalanced: debits {money(debits)} vs credits {money(credits)}")


def _csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["txn_id", "created_at", "type", "status", "amount", "from_account", "to_account",
                "dest_account", "dest_bank"])
    for r in rows:
        w.writerow([r["txn_id"], r["created_at"], r["txn_type"], r["status"], r["amount"], r["from_account"],
                    r["to_account"], r["dest_account_number"] or "", r["dest_bank"] or ""])
    return buf.getvalue().encode("utf-8")


def render(user):
    right = ui.page_header("Transactions", "Monitor every posted, pending and reversed transaction.", actions=True)
    with ui.card("atx_filters"):
        c1, c2, c3, c4 = st.columns([2, 1.2, 1, 1.5])
        search = c1.text_input("Search", key="atx_search", placeholder="Ref #, account number or customer name")
        ttype = c2.selectbox("Type", TYPES, key="atx_type",
                             format_func=lambda t: "All types" if t == "All" else txn_type_label(t))
        status = c3.selectbox("Status", STATUSES, key="atx_status",
                              format_func=lambda s: "All statuses" if s == "All" else s.title())
        period = c4.date_input("Period", (date.today() - timedelta(days=30), date.today()), key="atx_period")
    start, end = (period if isinstance(period, (tuple, list)) and len(period) == 2
                  else (date.today() - timedelta(days=30), date.today()))
    filt = (search, ttype, status, start, end)
    if st.session_state.get("_atx_filt") != filt:
        st.session_state["_atx_filt"] = filt
        st.session_state["atx_page"] = 1
    page = st.session_state.get("atx_page", 1)
    res = svc.transactions(search, ttype, status, start, end, page)
    if res is None:
        return
    rows, total, amount = res
    with right:
        _, b = st.columns(2)
        b.download_button("Export page", _csv(rows), file_name=f"transactions-p{page}.csv", mime="text/csv",
                          key="atx_csv", icon=M["download"], disabled=not rows)
    ui.kpi_row([("Transactions", f"{total:,}", "matching filters", "activity", "navy"),
                ("Total amount", money(amount), "matching filters", "banknote", "teal"),
                ("Pending on this page", f"{sum(1 for r in rows if r['status'] == 'PENDING')}", "", "hourglass", "amber"),
                ("Reversed / failed", f"{sum(1 for r in rows if r['status'] in ('REVERSED', 'FAILED'))}",
                 "on this page", "undo", "red")])
    with ui.card("atx_list"):
        if not rows:
            ui.empty_state("No transactions match", "Change the filters or widen the period.", "search")
            return
        widths = [0.7, 1.4, 1.5, 2.2, 2.2, 1.4, 1, 0.7]
        hdr = st.columns(widths)
        for col, label in zip(hdr, ["Ref", "Time", "Type", "From", "To", "Amount", "Status", ""]):
            with col:
                ui.html(f'<div class="lc-label">{label}</div>')
        for r in rows:
            c = st.columns(widths, vertical_alignment="center")
            c[0].markdown(f"#{r['txn_id']}")
            c[1].caption(dt(r["created_at"]))
            c[2].markdown(txn_type_label(r["txn_type"]))
            c[3].markdown(h(txn_party(r, "from")))
            c[4].markdown(h(txn_party(r, "to")))
            c[5].markdown(f"**{money(r['amount'])}**")
            with c[6]:
                ui.html(ui.badge(r["status"]))
            if c[7].button("View", key=f"link_atx_{r['txn_id']}"):
                _details(r["txn_id"])
        pages = max((total + svc.PAGE_SIZE - 1) // svc.PAGE_SIZE, 1)
        p1, p2, p3 = st.columns([1, 2, 1], vertical_alignment="center")
        p1.button("Previous", key="atx_prev", disabled=page <= 1, on_click=S.set_state, args=("atx_page", page - 1))
        p2.caption(f"Page {page} of {pages} · {total} transactions")
        p3.button("Next", key="atx_next", disabled=page >= pages, on_click=S.set_state, args=("atx_page", page + 1))
