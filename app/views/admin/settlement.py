"""Settlement center: pending inter-bank transfers, run settlement
(sp_run_settlement, global) and refund unsettleable transfers
(sp_fail_transfer)."""

from decimal import Decimal

import streamlit as st

from core import session as S
from core.fmt import dt, h, money
from services import admin as svc
from ui import components as ui
from ui.icons import M


def _readiness(r):
    if r["dest_account_id"] is None:
        return False, "Receiver not found"
    if r["dest_kind"] != "CUSTOMER":
        return False, "Not a customer account"
    if r["dest_status"] != "ACTIVE":
        return False, f"Receiver {r['dest_status'].lower()}"
    return True, "Ready"


@st.dialog("Run settlement now?")
def _run(n, amount, ready):
    ui.alert("warning", "Settlement is global.",
             "Every pending inter-bank transfer in the database is processed, not only those you see filtered.")
    ui.details([("Pending transfers", str(n)), ("Total amount", money(amount)),
                ("Ready to settle", str(ready)), ("Will stay pending", str(n - ready))])
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="set_cancel"):
        st.rerun()
    if c2.button("Run settlement", key="set_ok", type="primary", icon=M["play"]):
        res = svc.run_settlement()
        if res is not None:
            st.session_state["settle_result"] = res
            S.toast("Settlement finished", ":material/sync_alt:")
            st.rerun()


@st.dialog("Refund transfer to sender?")
def _refund(r):
    ui.details([("Transfer", f"#{r['txn_id']}"), ("Amount", money(r["amount"])),
                ("Sender", f"{r['sender'] or '-'} · {r['from_account']}"),
                ("Destination", f"{r['to_account']} at {r['to_bank']}")])
    reason = st.text_input("Reason", value="Receiver account not found", key="refund_reason", max_chars=255)
    st.caption("Posts a REVERSAL that returns the money from the bank's CLEARING account to the sender.")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="ref_cancel"):
        st.rerun()
    if c2.button("Refund sender", key="danger_ref_ok"):
        if not reason.strip():
            st.error("A reason is required.")
        else:
            row = svc.fail_transfer(r["txn_id"], reason.strip())
            if row is not None:
                S.flash("success", f"Transfer #{r['txn_id']} refunded (reversal #{row.get('reversal_txn_id', '-')}).")
                st.rerun()


def render(user):
    right = ui.page_header("Settlement center", "Move pending inter-bank transfers bank to bank and credit receivers.",
                           actions=True)
    S.show_flash()
    pending = svc.pending_settlement()
    if pending is None:
        return
    amount = sum((r["amount"] for r in pending), Decimal("0"))
    ready = [r for r in pending if _readiness(r)[0]]
    with right:
        _, b = st.columns([1, 1.3])
        if b.button("Run settlement", key="set_run", type="primary", icon=M["play"], disabled=not pending):
            _run(len(pending), amount, len(ready))
    ui.spacer(6)
    ui.kpi_row([("Pending transfers", f"{len(pending)}", "inter-bank", "hourglass", "amber"),
                ("Pending amount", money(amount), "held in CLEARING", "banknote", "navy"),
                ("Ready to settle", f"{len(ready)}", "receiver active", "check-circle", "green"),
                ("Need attention", f"{len(pending) - len(ready)}", "refund or fix receiver", "alert", "red")])

    res = st.session_state.get("settle_result")
    if res:
        with ui.card("set_result"):
            ui.section("Last settlement run")
            first = res[0] if res else []
            if first and "result" in first[0]:
                ui.alert("info", str(first[0]["result"]))
            else:
                if first:
                    ui.alert("success", f"{len(first)} row(s) settled",
                             "One bank-to-bank posting per bank pair; every receiver credited.")
                    banks = svc.bank_map()
                    ui.table([{"route": f"{banks.get(r['source_bank_id'], r['source_bank_id'])} → "
                                        f"{banks.get(r['dest_bank_id'], r['dest_bank_id'])}",
                               "n": r["transfers_settled"], "total": r["total_amount"],
                               "txn": f"#{r['settlement_txn_id']}"} for r in first],
                             [("route", "Bank pair", "text"), ("n", "Transfers", "number"),
                              ("total", "Total", "money"), ("txn", "Settlement txn", "text")])
                problems = res[1] if len(res) > 1 else []
                if problems:
                    ui.alert("warning", f"{len(problems)} transfer(s) could not be settled",
                             "They stay pending. Refund them below if the receiver cannot be fixed.")

    with ui.card("set_pending"):
        ui.section("Pending inter-bank transfers")
        if not pending:
            ui.empty_state("Nothing to settle", "All inter-bank transfers are settled.", "check-circle")
        else:
            widths = [0.7, 1.4, 2, 2, 1.3, 1.4, 0.9]
            hdr = st.columns(widths)
            for col, label in zip(hdr, ["Ref", "Created", "Sender", "Receiver", "Amount", "Check", ""]):
                with col:
                    ui.html(f'<div class="lc-label">{label}</div>')
            for r in pending:
                ok, text = _readiness(r)
                c = st.columns(widths, vertical_alignment="center")
                c[0].markdown(f"#{r['txn_id']}")
                c[1].caption(dt(r["created_at"]))
                c[2].markdown(h(f"{r['sender'] or '-'} ({r['from_bank']})"))
                with c[3]:
                    ui.html(f'<span class="lc-mono" style="font-size:.82rem">{h(r["to_account"])}</span> '
                            f'<span class="lc-muted">({h(r["to_bank"])})</span>')
                c[4].markdown(f"**{money(r['amount'])}**")
                with c[5]:
                    ui.html(ui.badge(text, "green" if ok else "red"))
                if not ok:
                    if c[6].button("Refund", key=f"set_ref_{r['txn_id']}"):
                        _refund(r)

    with ui.card("set_hist"):
        ui.section("Recently settled or reversed")
        hist = svc.settlement_history()
        if hist:
            ui.table(hist, [("txn_id", "Ref", "text"), ("created_at", "Sent", "datetime"),
                            ("settled_at", "Settled", "datetime"), ("from_account", "From", "mono"),
                            ("to_account", "To", "mono"), ("to_bank", "Bank", "text"),
                            ("amount", "Amount", "money"), ("status", "Status", "badge"),
                            ("failure_reason", "Reason", "text")])
        elif hist is not None:
            ui.empty_state("No history yet", "", "clock")
