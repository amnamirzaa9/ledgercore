"""Account requests: everything the customer submitted, with cancel for
PENDING ones (sp_cancel_account_request) and shortcuts to new requests."""

import streamlit as st

from core import session as S
from core.fmt import dt, h, mask, money, request_type_label, spaced
from services import customer as svc
from ui import components as ui
from ui.icons import M


@st.dialog("Cancel this request?")
def _cancel_dialog(r):
    ui.details([("Request", f"#{r['request_id']} · {request_type_label(r['request_type'])}"),
                ("Account", spaced(r["account_number"])),
                ("Amount", money(r["amount"]) if r["amount"] is not None else "-"),
                ("Submitted", dt(r["requested_at"]))])
    st.caption("A cancelled request can't be reopened; you can submit a new one any time.")
    c1, c2 = st.columns(2)
    if c1.button("Keep request", key="rq_keep"):
        st.rerun()
    if c2.button("Cancel request", key="danger_rq_cancel"):
        if svc.cancel_request(r["request_id"]):
            S.flash("success", f"Request #{r['request_id']} was cancelled.")
            st.rerun()


def render(user):
    right = ui.page_header("Account requests", "Cash and account-change requests reviewed by the bank.",
                           actions=True)
    with right:
        a, b = st.columns(2)
        a.button("Deposit", key="rq_dep", icon=M["deposit"], on_click=S.go, args=("c_deposit",))
        b.button("Withdrawal", key="rq_wd", icon=M["withdraw"], on_click=S.go, args=("c_withdraw",))
    S.show_flash()
    rows = svc.requests()
    if rows is None:
        return
    count = {s: sum(1 for r in rows if r["status"] == s) for s in ("PENDING", "APPROVED", "REJECTED", "CANCELLED")}
    ui.spacer(6)
    ui.kpi_row([("Pending", f"{count['PENDING']}", "awaiting review", "clock", "amber"),
                ("Approved", f"{count['APPROVED']}", "completed by the bank", "check-circle", "green"),
                ("Rejected", f"{count['REJECTED']}", "see the reason", "x-circle", "red"),
                ("Cancelled", f"{count['CANCELLED']}", "by you", "undo", "grey")])

    with ui.card("rq_list"):
        status = st.radio("Status", ["All", "Pending", "Approved", "Rejected", "Cancelled"],
                          horizontal=True, key="rq_status", label_visibility="collapsed")
        shown = [r for r in rows if status == "All" or r["status"] == status.upper()]
        if not shown:
            ui.empty_state("No requests here", "Requests you submit will appear in this list.", "clipboard")
        else:
            ui.table(shown, [("request_id", "Request #", "text"), ("request_type", "Type", "text"),
                             ("account_number", "Account", "text"), ("amount", "Amount", "money"),
                             ("status", "Status", "badge"), ("requested_at", "Submitted", "datetime"),
                             ("reviewed_at", "Reviewed", "datetime"), ("reason", "Bank note", "text")],
                     raw={"request_type": lambda r: h(request_type_label(r["request_type"])),
                          "account_number": lambda r: h(mask(r["account_number"]))})

    pending = [r for r in rows if r["status"] == "PENDING"]
    if pending:
        with ui.card("rq_cancel"):
            ui.section("Cancel a pending request")
            by_id = {r["request_id"]: r for r in pending}
            c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
            rid = c1.selectbox("Pending request", list(by_id), key="rq_pick", format_func=lambda i: (
                f"#{i} · {request_type_label(by_id[i]['request_type'])} · {mask(by_id[i]['account_number'])}"
                + (f" · {money(by_id[i]['amount'])}" if by_id[i]["amount"] is not None else "")))
            if c2.button("Cancel request", key="rq_cancel_btn", icon=M["close"]):
                _cancel_dialog(by_id[rid])
    st.caption("To unfreeze or close an account, open it from My accounts and use the actions panel.")
