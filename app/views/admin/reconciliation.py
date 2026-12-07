"""Reconciliation: run sp_run_reconciliation and review past runs and their
discrepancies (cached balance vs ledger-derived balance)."""

import streamlit as st

from core.fmt import money
from services import admin as svc
from ui import components as ui
from ui.icons import M


@st.dialog("Run reconciliation?")
def _run():
    st.write("Compares total debits with total credits and every account's cached balance with its "
             "ledger-derived balance. The run and any discrepancies are saved permanently.")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", key="rec_cancel"):
        st.rerun()
    if c2.button("Run now", key="rec_ok", type="primary", icon=M["play"]):
        res = svc.run_reconciliation()
        if res is not None:
            st.session_state["recon_result"] = res
            st.session_state["rec_run_pick"] = res[0][0]["recon_id"] if res and res[0] else None
            st.rerun()


def render(user):
    right = ui.page_header("Reconciliation", "Check that every rupee adds up: debits equal credits, and every "
                                             "saved balance matches its ledger lines.", actions=True)
    with right:
        _, b = st.columns([1, 1.4])
        if b.button("Run reconciliation", key="rec_run", type="primary", icon=M["recon"]):
            _run()
    ui.spacer(6)

    res = st.session_state.get("recon_result")
    if res and res[0]:
        s = res[0][0]
        problems = int(s["discrepancy_count"])
        if bool(s["ledger_is_balanced"]) and problems == 0:
            ui.alert("success", f"Run #{s['recon_id']}: the books are balanced.",
                     "Total debits equal total credits and every cached balance matches the ledger.")
        else:
            ui.alert("danger", f"Run #{s['recon_id']}: problems found.",
                     f"{problems} account(s) differ from the ledger"
                     + ("" if s["ledger_is_balanced"] else "; total debits and credits do not match") + ".")
        ui.kpi_row([("Total debits", money(s["total_debits"]), "all ledger lines", "arrow-out", "navy"),
                    ("Total credits", money(s["total_credits"]), "all ledger lines", "arrow-in", "teal"),
                    ("Difference", money(abs(s["total_debits"] - s["total_credits"])), "must be zero", "scale",
                     "green" if s["ledger_is_balanced"] else "red"),
                    ("Mismatched accounts", f"{problems}", "cached vs ledger", "alert", "green" if not problems else "red")])
    else:
        t = svc.ledger_totals()
        if t:
            ui.kpi_row([("Total debits", money(t["debits"]), "live", "arrow-out", "navy"),
                        ("Total credits", money(t["credits"]), "live", "arrow-in", "teal"),
                        ("Ledger lines", f"{int(t['line_count']):,}", "append-only", "file", "blue"),
                        ("Status", "Balanced" if t["debits"] == t["credits"] else "Unbalanced",
                         "live totals, not a saved run", "scale", "green" if t["debits"] == t["credits"] else "red")])

    left, right = st.columns([1, 1.5], gap="medium")
    runs = svc.recon_runs()
    with left, ui.card("rec_runs"):
        ui.section("Past runs")
        if runs:
            ui.table(runs, [("recon_id", "Run", "text"), ("run_at", "Run at", "datetime"),
                            ("status", "Result", "badge"), ("discrepancies", "Issues", "number")])
        elif runs is not None:
            ui.empty_state("No runs yet", "Run reconciliation to create the first record.", "scale")
    with right, ui.card("rec_disc"):
        ui.section("Discrepancies")
        if runs:
            ids = [r["recon_id"] for r in runs]
            if st.session_state.get("rec_run_pick") not in ids:
                st.session_state["rec_run_pick"] = ids[0]
            pick = st.selectbox("Run", ids, key="rec_run_pick", format_func=lambda i: f"Run #{i}")
            rows = svc.recon_discrepancies(pick)
            if rows:
                ui.table(rows, [("account_number", "Account", "mono"), ("account_kind", "Kind", "title"),
                                ("bank_code", "Bank", "text"), ("cached_balance", "Cached", "money"),
                                ("ledger_balance", "Ledger", "money"), ("difference", "Difference", "money")])
            elif rows is not None:
                ui.empty_state("No discrepancies in this run", "Every cached balance matched the ledger.",
                               "check-circle")
        else:
            ui.empty_state("Nothing to show yet", "", "inbox")
