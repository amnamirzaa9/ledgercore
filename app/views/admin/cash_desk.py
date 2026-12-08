"""Cash desk (kept from the original app): find a customer account and post
a counter deposit or withdrawal with sp_deposit / sp_withdraw."""

from datetime import datetime

import streamlit as st

from core import session as S
from core.fmt import clean_account_number, h, initials, mask, money, spaced, to_amount
from services import admin as svc
from ui import components as ui


def _reset():
    for key in ("desk_account", "desk_receipt"):
        st.session_state.pop(key, None)


def _form(kind, customer, cashier):
    verb = "Deposit cash" if kind == "deposit" else "Pay out cash"
    amount_key = f"desk_{kind}_amount"
    quick = st.columns(4)
    for col, value in zip(quick, (1000, 5000, 10000, 25000)):
        col.button(f"{value:,}", key=f"desk_q_{kind}_{value}", on_click=S.set_state, args=(amount_key, f"{value:,}"))
    with st.form(f"desk_{kind}_form", border=False):
        amount = st.text_input("Amount (PKR)", key=amount_key, placeholder="0.00", max_chars=16, help="Up to two decimals, e.g. 1,000.50")
        submitted = st.form_submit_button(verb, type="primary")
    if not submitted:
        return
    amt = to_amount(amount)
    if amt is None or amt <= 0:
        st.error("Enter an amount greater than zero, with at most two decimals (max PKR 1,000,000,000).")
        return
    row = svc.desk_post(kind, customer["account_id"], amt, S.form_key(f"desk_{kind}"))
    if row is None:
        return
    S.renew_key(f"desk_{kind}")
    fresh = svc.desk_find(customer["account_number"]) or customer
    st.session_state["desk_account"] = fresh
    st.session_state["desk_receipt"] = {
        "amount": amt, "title": "Cash deposited" if kind == "deposit" else "Cash paid out",
        "details": [("Customer", customer["holder_name"]),
                    ("Account", f"{customer['bank_name']} · {mask(customer['account_number'])}"),
                    ("New balance", money(fresh.get("balance"))),
                    ("Reference", f"#{row.get('txn_id', '-')}"),
                    ("Time", datetime.now().strftime("%d %b %Y, %H:%M")), ("Cashier", cashier)]}
    S.toast(f"{money(amt)} {'deposited' if kind == 'deposit' else 'paid out'}", ":material/payments:")
    st.rerun()


def render(user):
    ui.page_header("Cash desk", "Record cash a customer pays in or takes out at the counter.")
    done = st.session_state.get("desk_receipt")
    if done:
        _, mid, _ = st.columns([0.6, 2, 0.6])
        with mid, ui.card("desk_done"):
            ui.result("success", done["title"], amount=done["amount"])
            ui.details(done["details"])
            c1, c2 = st.columns(2)
            c1.button("Same customer", key="desk_same", on_click=S.pop_state, args=("desk_receipt",))
            c2.button("Next customer", key="desk_next", type="primary", on_click=_reset)
        return

    customer = st.session_state.get("desk_account")
    if not customer:
        _, mid, _ = st.columns([0.5, 2, 0.5])
        with mid, ui.card("desk_find"):
            ui.section("Find the customer's account")
            with st.form("desk_find_form", border=False):
                number = st.text_input("Account number", key="desk_number", placeholder="16-digit account number")
                find = st.form_submit_button("Find account", type="primary")
            st.caption("Only ACTIVE customer accounts can be found. Customers see their number on My accounts.")
            if find:
                n = clean_account_number(number)
                if not n:
                    st.error("Enter the customer's account number.")
                else:
                    found = svc.desk_find(n)
                    if found:
                        st.session_state["desk_account"] = found
                        st.rerun()
        return

    with ui.card("desk_cust"):
        c1, c2 = st.columns([4, 1], vertical_alignment="center")
        with c1:
            ui.html(f'<div style="display:flex;align-items:center;gap:14px">'
                    f'<div class="lc-avatar" style="width:46px;height:46px">{h(initials(customer["holder_name"]))}</div>'
                    f'<div style="flex:1"><div style="font-weight:700;font-size:1.05rem">{h(customer["holder_name"])}</div>'
                    f'<div class="lc-muted lc-mono" style="font-size:.84rem">{h(customer["bank_name"])} · '
                    f'{h(spaced(customer["account_number"]))}</div></div>'
                    f'<div style="text-align:right"><div class="lc-label">Balance</div>'
                    f'<div style="font-weight:700;font-size:1.25rem">{h(money(customer.get("balance")))}</div></div></div>')
        c2.button("Change", key="desk_change", on_click=_reset)
    tab_in, tab_out = st.tabs(["Cash in (deposit)", "Cash out (withdrawal)"])
    with tab_in:
        _form("deposit", customer, user["full_name"])
    with tab_out:
        _form("withdraw", customer, user["full_name"])
        st.caption("The database checks the balance and the account type's daily withdrawal limit.")
