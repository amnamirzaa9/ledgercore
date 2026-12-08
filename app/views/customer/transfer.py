"""Transfer money: details -> review -> result.
Same bank: sp_transfer_intra (instant). Other bank: sp_transfer_inter
(pending until the bank runs settlement)."""

from datetime import datetime

import streamlit as st

from core import session as S
from core.fmt import clean_account_number, h, mask, money, spaced, to_amount, title_case
from services import customer as svc
from ui import components as ui
from ui.icons import M

STEPS = ["Details", "Review", "Done"]


def account_picker(label, key, active_only=True, default_id=None):
    """Selectbox of the customer's own accounts. Returns the chosen row or None."""
    rows = svc.accounts(active_only)
    if not rows:
        ui.empty_state("No active account", "Open an account first, or ask the bank to unfreeze yours.", "wallet")
        st.button("Open an account", key=f"{key}_open", on_click=S.go, args=("c_open",))
        return None
    by_id = {r["account_id"]: r for r in rows}
    ids = list(by_id)
    if default_id in by_id:  # preselect once (e.g. coming from an account's details page)
        st.session_state[key] = default_id
    chosen = st.selectbox(label, ids, key=key, format_func=lambda i: (
        f"{by_id[i]['bank_name']} · {title_case(by_id[i]['type_name'])} {mask(by_id[i]['account_number'])}"
        f" · {money(by_id[i]['balance'])}"))
    return by_id[chosen]


def _summary(account):
    with ui.card("tf_side"):
        ui.section("From account")
        ui.details([("Account", f"{account['bank_name']} · {mask(account['account_number'])}"),
                    ("Available balance", money(account["balance"]))])
        ui.spacer(6)
        ui.section("How long it takes")
        ui.timeline([("check", "teal", "Same bank", "Arrives instantly"),
                     ("hourglass", "amber", "Another bank", "Arrives when the bank runs settlement"),
                     ("undo", "blue", "Invalid receiver at another bank", "The bank refunds you")])


def render(user):
    ui.page_header("Transfer money", "To any LedgerCore account number, at any partner bank.")
    done = st.session_state.get("send_receipt")
    preview = st.session_state.get("send_preview")

    if done:
        ui.stepper(STEPS, 4)
        _, mid, _ = st.columns([0.6, 2, 0.6])
        with mid, ui.card("tf_done"):
            ui.result(done["kind"], done["title"], amount=done["amount"], text=done["text"])
            ui.details(done["details"])
            c1, c2 = st.columns(2)
            c1.button("Back to dashboard", key="tf_home", on_click=S.go, args=("c_dashboard",))
            c2.button("New transfer", key="tf_again", type="primary",
                      on_click=S.pop_state, args=("send_receipt",))
        return

    if preview:
        _review(preview)
        return

    ui.stepper(STEPS, 1)
    left, right = st.columns([1.55, 1], gap="medium")
    with left, ui.card("tf_form"):
        account = account_picker("From account", "tf_from")
        if not account:
            return
        with st.form("tf_details", border=False):
            to_number = st.text_input("Receiver's account number", key="tf_to",
                                      placeholder="16-digit account number", max_chars=24)
            amount = st.text_input("Amount (PKR)", key="tf_amount", placeholder="0.00", max_chars=16, help="Up to two decimals, e.g. 1,000.50")
            go_next = st.form_submit_button("Continue to review", type="primary")
    with right:
        _summary(account)
    if not go_next:
        return

    number = clean_account_number(to_number)
    amt = to_amount(amount)
    if not number:
        st.error("Enter the receiver's account number.")
        return
    if not number.isdigit() or len(number) != 16:
        st.error("Account numbers are 16 digits.")
        return
    if number == account["account_number"]:
        st.error("You can't transfer to the same account you are sending from.")
        return
    if amt is None or amt <= 0:
        st.error("Enter an amount greater than zero, with at most two decimals (max PKR 1,000,000,000).")
        return
    if amt > account["balance"]:
        st.error(f"Insufficient funds: this account has {money(account['balance'])}.")
        return
    receiver = svc.find_account(number)
    sender = svc.find_account(account["account_number"])
    if not receiver or not sender:
        return
    st.session_state["send_preview"] = {
        "from_id": account["account_id"], "from_number": account["account_number"],
        "from_bank": account["bank_name"], "from_balance": account["balance"],
        "to_id": receiver["account_id"], "to_number": receiver["account_number"],
        "to_bank_id": receiver["bank_id"], "to_bank": receiver["bank_name"], "to_name": receiver["holder_name"],
        "same_bank": receiver["bank_id"] == sender["bank_id"], "amount": amt,
    }
    st.rerun()


def _review(p):
    ui.stepper(STEPS, 2)
    left, right = st.columns([1.55, 1], gap="medium")
    with left, ui.card("tf_review"):
        ui.html(f'<div class="lc-label">You are sending</div>'
                f'<div style="font-size:2rem;font-weight:700;margin:2px 0 10px">{h(money(p["amount"]))}</div>')
        ui.details([("To", p["to_name"]), ("Account number", spaced(p["to_number"])), ("Bank", p["to_bank"]),
                    ("From", f"{p['from_bank']} · {mask(p['from_number'])}"),
                    ("Transfer type", "Same-bank transfer" if p["same_bank"] else "Inter-bank transfer"),
                    ("Arrives", "Instantly" if p["same_bank"] else "After the bank runs settlement"),
                    ("Balance after", money(p["from_balance"] - p["amount"]))])
        if not p["same_bank"]:
            ui.alert("warning", "Inter-bank transfer",
                     "The amount leaves your account now and stays pending until settlement.")
        c1, c2 = st.columns(2)
        c1.button("Edit details", key="tf_back", icon=M["back"], on_click=S.pop_state, args=("send_preview",))
        confirm = c2.button("Confirm and send", key="tf_confirm", type="primary", icon=M["send"])
    with right, ui.card("tf_side2"):
        ui.section("Check before you send")
        st.caption("Make sure the receiver's name matches who you expect. Transfers cannot be cancelled "
                   "once sent. Pressing the button twice never sends twice.")
    if not confirm:
        return
    with st.spinner("Sending..."):
        row = svc.transfer(p, S.form_key("send"))
    if row is None:
        return  # error already shown; stay on review with the same idempotency key
    S.renew_key("send")
    replayed = row.get("result") == "REPLAYED"
    st.session_state.pop("send_preview", None)
    st.session_state["send_receipt"] = {
        "kind": "success" if (p["same_bank"] or replayed) else "pending",
        "title": ("Already sent" if replayed else "Transfer complete" if p["same_bank"] else "Transfer on its way"),
        "amount": p["amount"],
        "text": (f"This transfer to {p['to_name']} was already processed. Nothing was sent twice."
                 if replayed else f"Sent to {p['to_name']}" if p["same_bank"]
                 else f"{p['to_name']} receives it after inter-bank settlement."),
        "details": [("Reference", f"#{row.get('txn_id', '-')}"), ("To", f"{p['to_name']} · {mask(p['to_number'])}"),
                    ("Bank", p["to_bank"]), ("From", f"{p['from_bank']} · {mask(p['from_number'])}"),
                    ("Time", datetime.now().strftime("%d %b %Y, %H:%M")),
                    ("Status", ui.badge("POSTED" if p["same_bank"] else "PENDING"), True)],
    }
    S.toast(f"Sent {money(p['amount'])} to {p['to_name']}" if p["same_bank"]
            else f"{money(p['amount'])} to {p['to_name']} is on its way", ":material/send:")
    st.rerun()
