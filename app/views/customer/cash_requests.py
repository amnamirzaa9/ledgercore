"""Deposit and withdrawal requests (sp_submit_deposit_request /
sp_submit_withdrawal_request). Submitting never moves money: an admin
approves the request, and approval posts it through the ledger."""

from datetime import datetime

import streamlit as st

from core import session as S
from core.fmt import mask, money, spaced, title_case, to_amount
from services import customer as svc
from ui import components as ui
from ui.icons import M
from views.customer.transfer import account_picker

STEPS = ["Details", "Review", "Submitted"]

TEXT = {
    "deposit": {
        "title": "Deposit request", "sub": "Ask the bank to credit cash to your account.",
        "verb": "deposit", "icon": M["deposit"],
        "note": "Your balance changes only after the bank approves the request.",
    },
    "withdraw": {
        "title": "Withdrawal request", "sub": "Ask the bank to pay out cash from your account.",
        "verb": "withdrawal", "icon": M["withdraw"],
        "note": "Submitting does not reserve funds. The balance and the daily withdrawal limit "
                "are checked again when the bank approves it.",
    },
}


def render(user, kind):
    t = TEXT[kind]
    ui.page_header(t["title"], t["sub"])
    state_key = f"cash_{kind}"
    stage = st.session_state.get(state_key)

    if stage and stage.get("done"):
        ui.stepper(STEPS, 4)
        _, mid, _ = st.columns([0.6, 2, 0.6])
        with mid, ui.card(f"cr_done_{kind}"):
            ui.result("pending", "Request submitted", amount=stage["amount"],
                      text=f"Your {t['verb']} request is waiting for bank approval.")
            ui.details([("Request #", f"#{stage['request_id']}"), ("Account", stage["account_label"]),
                        ("Status", ui.badge("PENDING"), True),
                        ("Submitted", datetime.now().strftime("%d %b %Y, %H:%M"))])
            c1, c2 = st.columns(2)
            c1.button("View my requests", key=f"cr_view_{kind}", on_click=S.go, args=("c_requests",))
            c2.button("New request", key=f"cr_new_{kind}", type="primary", on_click=S.pop_state, args=(state_key,))
        return

    if stage:
        _review(kind, stage, state_key)
        return

    ui.stepper(STEPS, 1)
    left, right = st.columns([1.55, 1], gap="medium")
    with left, ui.card(f"cr_form_{kind}"):
        account = account_picker("Account", f"cr_acc_{kind}", default_id=st.session_state.pop("cash_account", None))
        if not account:
            return
        with st.form(f"cr_details_{kind}", border=False):
            amount = st.text_input("Amount (PKR)", key=f"cr_amt_{kind}", placeholder="0.00", max_chars=16, help="Up to two decimals, e.g. 1,000.50")
            go_next = st.form_submit_button("Continue to review", type="primary")
    types = {x["type_name"]: x for x in (svc.account_types() or [])}
    limit = types.get(account["type_name"], {}).get("daily_limit")
    with right, ui.card(f"cr_side_{kind}"):
        ui.section("Account")
        pairs = [("Account", f"{account['bank_name']} · {mask(account['account_number'])}"),
                 ("Current balance", money(account["balance"]))]
        if kind == "withdraw":
            pairs.append(("Daily withdrawal limit", money(limit) if limit else "No limit"))
        ui.details(pairs)
        ui.alert("info", "Bank approval required", t["note"])
    if not go_next:
        return
    amt = to_amount(amount)
    if amt is None or amt <= 0:
        st.error("Enter an amount greater than zero, with at most two decimals (max PKR 1,000,000,000).")
        return
    if kind == "withdraw" and amt > account["balance"]:
        st.error(f"Insufficient funds: this account has {money(account['balance'])}.")
        return
    if kind == "withdraw" and limit and amt > limit:
        st.error(f"That is above this account's daily withdrawal limit of {money(limit)}.")
        return
    st.session_state[state_key] = {"account_id": account["account_id"], "amount": amt,
                                   "account_label": f"{account['bank_name']} · {spaced(account['account_number'])}",
                                   "balance": account["balance"]}
    st.rerun()


def _review(kind, s, state_key):
    t = TEXT[kind]
    ui.stepper(STEPS, 2)
    _, mid, _ = st.columns([0.6, 2, 0.6])
    with mid, ui.card(f"cr_review_{kind}"):
        ui.html(f'<div class="lc-label">{title_case(t["verb"])} amount</div>'
                f'<div style="font-size:2rem;font-weight:700;margin:2px 0 10px">{money(s["amount"])}</div>')
        ui.details([("Account", s["account_label"]), ("Current balance", money(s["balance"])),
                    ("After approval", money(s["balance"] + s["amount"] if kind == "deposit"
                                             else s["balance"] - s["amount"]))])
        ui.alert("info", "Nothing moves yet", t["note"])
        c1, c2 = st.columns(2)
        c1.button("Edit", key=f"cr_back_{kind}", icon=M["back"], on_click=S.pop_state, args=(state_key,))
        submit = c2.button("Submit request", key=f"cr_submit_{kind}", type="primary", icon=t["icon"])
        if submit:
            row = svc.submit_cash_request(kind, s["account_id"], s["amount"], S.form_key(f"cash_{kind}"))
            if row is not None:
                S.renew_key(f"cash_{kind}")
                s.update(done=True, request_id=row.get("request_id", "-"))
                S.toast("Request submitted for review", ":material/assignment:")
                st.rerun()
