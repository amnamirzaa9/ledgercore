"""Approval center: review PENDING customer requests with
sp_review_account_request (APPROVE / REJECT with reason)."""

import streamlit as st

from core import session as S
from core.fmt import dt, h, mask, money, request_type_label, spaced, time_ago, title_case
from services import admin as svc
from ui import components as ui
from ui.icons import M, icon

TYPES = ["All", "DEPOSIT", "WITHDRAWAL", "CLOSE_ACCOUNT", "UNFREEZE_ACCOUNT"]


def _checks(r, acct):
    """Pre-checks shown to the reviewer. Informational only: the procedure
    re-checks everything under row locks when the decision is submitted."""
    checks = []
    status_ok = (r["account_status"] == "FROZEN") if r["request_type"] == "UNFREEZE_ACCOUNT" \
        else (r["account_status"] == "ACTIVE") if r["request_type"] in ("DEPOSIT", "WITHDRAWAL") \
        else r["account_status"] != "CLOSED"
    checks.append((status_ok, f"Account is {r['account_status'].lower()}"))
    if r["request_type"] == "WITHDRAWAL":
        checks.append((r["balance"] >= r["amount"], f"Balance {money(r['balance'])} covers {money(r['amount'])}"))
        if r["daily_limit"]:
            used = acct["withdrawn_today"] if acct else 0
            checks.append((used + r["amount"] <= r["daily_limit"],
                           f"Within daily limit ({money(used)} used of {money(r['daily_limit'])})"))
    if r["request_type"] == "CLOSE_ACCOUNT":
        checks.append((r["balance"] == 0 and (not acct or acct["ledger_balance"] == 0), "Balance is zero"))
        if acct:
            checks.append((acct["pending_txns"] == 0, "No pending transactions"))
            checks.append((acct["pending_requests"] <= 1, "No other pending requests"))
    return checks


@st.dialog("Approve request?")
def _approve(r):
    effect = {
        "DEPOSIT": f"{money(r['amount'])} will be credited from the bank's CASH account.",
        "WITHDRAWAL": f"{money(r['amount'])} will be debited to the bank's CASH account.",
        "CLOSE_ACCOUNT": "The account will be closed. This cannot be undone.",
        "UNFREEZE_ACCOUNT": "The account will become ACTIVE again.",
    }[r["request_type"]]
    ui.details([("Request", f"#{r['request_id']} · {request_type_label(r['request_type'])}"),
                ("Customer", r["customer"]), ("Account", spaced(r["account_number"]))])
    ui.alert("info", effect, "The database checks status, balance and limits again before posting.")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="apv_cancel"):
        st.rerun()
    if c2.button("Approve", key="apv_ok", type="primary", icon=M["check"]):
        row = svc.review_request(r["request_id"], "APPROVE", None)
        if row is not None:
            if row.get("status") == "APPROVED":
                S.flash("success", f"Request #{r['request_id']} approved"
                        + (f" · transaction #{row['txn_id']} posted." if row.get("txn_id") else "."))
            else:
                S.flash("warning", f"Request #{r['request_id']} was rejected automatically by the database "
                        "(see the reason in History).")
            st.session_state.pop("sel_request", None)
            st.rerun()


@st.dialog("Reject request?")
def _reject(r):
    ui.details([("Request", f"#{r['request_id']} · {request_type_label(r['request_type'])}"),
                ("Customer", r["customer"])])
    reason = st.text_area("Reason (shown to the customer)", key="rej_reason", max_chars=255,
                          placeholder="e.g. Cash not received at the branch")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="rej_cancel"):
        st.rerun()
    if c2.button("Reject", key="danger_rej_ok"):
        if not reason.strip():
            st.error("A rejection reason is required.")
        else:
            if svc.review_request(r["request_id"], "REJECT", reason.strip()) is not None:
                S.flash("success", f"Request #{r['request_id']} rejected.")
                st.session_state.pop("sel_request", None)
                st.rerun()


def render(user):
    ui.page_header("Approval center", "Review customer cash and account-change requests.")
    S.show_flash()
    tab_q, tab_h = st.tabs(["Pending queue", "History"])
    with tab_q:
        _queue()
    with tab_h:
        rows = svc.request_history()
        if rows:
            ui.table(rows, [("request_id", "#", "text"), ("request_type", "Type", "text"), ("customer", "Customer", "text"),
                            ("account_number", "Account", "text"), ("amount", "Amount", "money"),
                            ("status", "Status", "badge"), ("reviewer", "Reviewed by", "text"),
                            ("reviewed_at", "Reviewed", "datetime"), ("txn_id", "Txn", "text"),
                            ("reason", "Reason", "text")],
                     raw={"request_type": lambda r: h(request_type_label(r["request_type"])),
                          "account_number": lambda r: h(mask(r["account_number"]))})
        elif rows is not None:
            ui.empty_state("No reviewed requests yet", "", "clipboard")


def _queue():
    c1, _ = st.columns([1.2, 2])
    rtype = c1.selectbox("Request type", TYPES, key="apv_type",
                         format_func=lambda t: "All types" if t == "All" else request_type_label(t))
    rows = svc.pending_requests(rtype)
    if rows is None:
        return
    if not rows:
        with ui.card("apv_empty"):
            ui.empty_state("All caught up", "No requests are waiting for review.", "check-circle")
        return
    by_id = {r["request_id"]: r for r in rows}
    sel = st.session_state.get("sel_request")
    if sel not in by_id:
        sel = rows[0]["request_id"]
        st.session_state["sel_request"] = sel

    left, right = st.columns([1.15, 1], gap="medium")
    with left, ui.card("apv_list"):
        ui.section(f"{len(rows)} pending", "Oldest first")
        for r in rows:
            c = st.columns([3.4, 1], vertical_alignment="center")
            on = r["request_id"] == sel
            amount = money(r["amount"]) if r["amount"] is not None else "-"
            with c[0]:
                ui.html(f'<div style="padding:6px 8px;border-radius:8px;{"background:#E0F2F1;" if on else ""}">'
                        f'<div style="display:flex;justify-content:space-between;gap:8px">'
                        f'<b style="font-size:.86rem">{h(request_type_label(r["request_type"]))}</b>'
                        f'<b style="font-size:.86rem">{h(amount)}</b></div>'
                        f'<div class="lc-muted" style="font-size:.74rem">#{r["request_id"]} · {h(r["customer"])} · '
                        f'{h(mask(r["account_number"]))} · {h(time_ago(r["requested_at"]))}</div></div>')
            c[1].button("Review", key=f"link_apv_{r['request_id']}", on_click=S.set_state,
                        args=("sel_request", r["request_id"]))
    r = by_id[sel]
    acct = svc.account(r["account_id"])
    with right, ui.card("apv_detail"):
        ui.html(f'<div class="lc-label">Request #{r["request_id"]}</div>'
                f'<div class="lc-h2" style="font-size:1.1rem">{h(request_type_label(r["request_type"]))}</div>'
                + (f'<div style="font-size:1.6rem;font-weight:700;margin:4px 0">{h(money(r["amount"]))}</div>'
                   if r["amount"] is not None else "")
                + f'<div class="lc-sub">Submitted {h(dt(r["requested_at"]))}</div>')
        ui.spacer(6)
        pairs = [("Customer", f"{r['customer']} ({r['email']})"), ("Account", spaced(r["account_number"])),
                 ("Bank", r["bank_name"]), ("Type", title_case(r["type_name"])),
                 ("Account status", ui.badge(r["account_status"]), True), ("Current balance", money(r["balance"]))]
        if r["request_type"] in ("DEPOSIT", "WITHDRAWAL"):
            after = r["balance"] + r["amount"] if r["request_type"] == "DEPOSIT" else r["balance"] - r["amount"]
            pairs.append(("Balance after approval", money(after)))
        ui.details(pairs)
        ui.spacer(8)
        ui.section("Pre-checks")
        ui.html("".join(
            f'<div style="display:flex;gap:8px;align-items:center;font-size:.84rem;padding:3px 0">'
            f'{icon("check-circle" if ok else "x-circle", 16, "#16A34A" if ok else "#DC2626")}{h(text)}</div>'
            for ok, text in _checks(r, acct)))
        ui.spacer(10)
        c1, c2 = st.columns(2)
        if c1.button("Reject", key="apv_reject", icon=M["close"]):
            _reject(r)
        if c2.button("Approve", key="apv_approve", type="primary", icon=M["check"]):
            _approve(r)
