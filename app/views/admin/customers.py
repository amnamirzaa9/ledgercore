"""Customer management: searchable customer list and a customer profile
with accounts and requests. (Read-only: the schema has no procedures for
editing customer profiles.)"""

import streamlit as st

from core import session as S
from core.fmt import d, h, initials, mask, money, request_type_label, spaced, title_case
from services import admin as svc
from ui import components as ui
from ui.icons import M

PAGE = 15


def render(user):
    cid = st.session_state.get("sel_customer")
    if cid:
        _detail(cid)
        return
    ui.page_header("Customers", "Everyone registered with LedgerCore and their account summary.")
    with ui.card("cu_filters"):
        search = st.text_input("Search", key="cu_search", placeholder="Search by name, email or phone",
                               label_visibility="collapsed")
    rows = svc.customers(search)
    if rows is None:
        return
    ui.kpi_row([("Customers", f"{len(rows):,}", "matching search", "users", "navy"),
                ("With accounts", f"{sum(1 for r in rows if r['accounts']):,}", "at least one account", "wallet", "blue"),
                ("With frozen accounts", f"{sum(1 for r in rows if r['frozen_accounts']):,}", "need attention",
                 "snowflake", "amber"),
                ("Pending requests", f"{sum(int(r['pending_requests']) for r in rows):,}", "across customers",
                 "clipboard", "teal")])
    with ui.card("cu_list"):
        if not rows:
            ui.empty_state("No customers found", "Try a different search.", "search")
            return
        pages = max((len(rows) + PAGE - 1) // PAGE, 1)
        page = min(st.session_state.get("cu_page", 1), pages)
        hdr = st.columns([3, 1.1, 1.6, 1, 1.3, 0.9])
        for col, label in zip(hdr, ["Customer", "Accounts", "Total balance", "Pending", "Joined", ""]):
            with col:
                ui.html(f'<div class="lc-label">{label}</div>')
        for r in rows[(page - 1) * PAGE: page * PAGE]:
            c = st.columns([3, 1.1, 1.6, 1, 1.3, 0.9], vertical_alignment="center")
            with c[0]:
                ui.html(f'<div style="display:flex;gap:10px;align-items:center">{ui.avatar(r["full_name"])}'
                        f'<div><div style="font-weight:600;font-size:.88rem">{h(r["full_name"])}</div>'
                        f'<div class="lc-muted" style="font-size:.75rem">{h(r["email"])}</div></div></div>')
            c[1].markdown(f"{int(r['accounts'])}" + (f" · {int(r['frozen_accounts'])} frozen" if r["frozen_accounts"] else ""))
            c[2].markdown(money(r["total_balance"]))
            with c[3]:
                ui.html(ui.badge(f"{int(r['pending_requests'])} pending", "amber") if r["pending_requests"] else '<span class="lc-muted">–</span>')
            c[4].markdown(d(r["created_at"]))
            c[5].button("View", key=f"link_cu_{r['customer_id']}", on_click=S.set_state,
                        args=("sel_customer", r["customer_id"]))
        p1, p2, p3 = st.columns([1, 2, 1], vertical_alignment="center")
        p1.button("Previous", key="cu_prev", disabled=page <= 1, on_click=S.set_state, args=("cu_page", page - 1))
        p2.caption(f"Page {page} of {pages}")
        p3.button("Next", key="cu_next", disabled=page >= pages, on_click=S.set_state, args=("cu_page", page + 1))


def _detail(cid):
    st.button("Back to customers", key="link_cu_back", icon=M["back"], on_click=S.pop_state, args=("sel_customer",))
    c = svc.customer(cid)
    if not c:
        ui.alert("warning", "Customer not found")
        return
    accounts = svc.accounts(kind="CUSTOMER", customer_id=cid) or []
    total = sum((a["balance"] for a in accounts), 0)
    ui.html(f'<div style="display:flex;gap:14px;align-items:center;margin:.2rem 0 1rem">'
            f'<div class="lc-avatar" style="width:52px;height:52px;font-size:1.05rem">{h(initials(c["full_name"]))}</div>'
            f'<div><div class="lc-h1">{h(c["full_name"])}</div><div class="lc-sub">Customer #{c["customer_id"]} · '
            f'joined {h(d(c["created_at"]))}</div></div></div>')
    left, right = st.columns([1, 2], gap="medium")
    with left, ui.card("cu_profile"):
        ui.section("Profile")
        ui.details([("Email", c["email"]), ("Phone", c["phone"] or "-"), ("Role", title_case(c["role"])),
                    ("Accounts", str(len(accounts))), ("Total balance", money(total))])
    with right, ui.card("cu_accounts"):
        ui.section("Accounts")
        if accounts:
            for a in accounts:
                k = st.columns([2.4, 1, 1.4, 1, 0.9], vertical_alignment="center")
                with k[0]:
                    ui.html(f'<div class="lc-mono" style="font-size:.85rem">{h(spaced(a["account_number"]))}</div>'
                            f'<div class="lc-muted" style="font-size:.74rem">{h(a["bank_name"])} · '
                            f'{h(title_case(a["type_name"]))}</div>')
                with k[1]:
                    ui.html(ui.badge(a["status"]))
                k[2].markdown(f"**{money(a['balance'])}**")
                k[3].caption(d(a["opened_at"]))
                k[4].button("Open", key=f"link_cu_acc_{a['account_id']}", on_click=S.go, args=("a_accounts",),
                            kwargs={"sel_account_admin": a["account_id"]})
        else:
            ui.empty_state("No accounts", "This customer has not opened an account yet.", "wallet")
    with ui.card("cu_reqs"):
        ui.section("Requests")
        reqs = svc.customer_requests(cid)
        if reqs:
            ui.table(reqs, [("request_id", "#", "text"), ("request_type", "Type", "text"),
                            ("account_number", "Account", "text"), ("amount", "Amount", "money"),
                            ("status", "Status", "badge"), ("requested_at", "Submitted", "datetime"),
                            ("reviewer", "Reviewed by", "text"), ("reason", "Reason", "text")],
                     raw={"request_type": lambda r: h(request_type_label(r["request_type"])),
                          "account_number": lambda r: h(mask(r["account_number"]))})
        elif reqs is not None:
            ui.empty_state("No requests", "", "clipboard")
