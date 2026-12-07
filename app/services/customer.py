"""Customer data access. Row-level security is enforced by MySQL:
v_my_* views and the procedures filter by the session from sp_log_in."""

import db
from core import session as S

ACTIVITY_LIMIT = 200   # sp_my_activity caps its limit at 200


# ---------------------------------------------------------------- reads
def accounts(active_only=False):
    rows = S.cached("accounts", lambda: S.read(
        "SELECT account_id, account_number, bank_name, type_name, balance, status, opened_at "
        "FROM v_my_accounts ORDER BY account_id") or [])
    return [r for r in rows if r["status"] == "ACTIVE"] if active_only else rows


def account(account_id):
    return next((a for a in accounts() if a["account_id"] == account_id), None)


def activity():
    """sp_my_activity rows (newest first), or None if the procedure failed.
    The error text is kept in the run cache under 'activity_error'."""
    def load():
        try:
            res = db.call(S.conn(), "sp_my_activity", ACTIVITY_LIMIT)
            return res[0] if res else []
        except db.Error as error:
            if db.code(error) in db.CONNECTION_LOST:
                S.handle_error(error)
            S.run_cache()["activity_error"] = S.friendly_error(error)
            return None
    return S.cached("activity", load)


INCOMING_TYPES = {"INTRA_TRANSFER", "SETTLEMENT", "REVERSAL", "DEPOSIT"}


def new_incoming(rows=None):
    rows = activity() if rows is None else rows
    return [r for r in (rows or [])
            if r.get("is_new") and r["direction"] == "C" and r["txn_type"] in INCOMING_TYPES]


def requests():
    """The customer's own requests. v_my_account_requests already filters by
    the logged-in customer (customers may not call fn_current_customer)."""
    return S.cached("requests", lambda: S.read(
        "SELECT request_id, account_id, account_number, request_type, amount, status, reason, "
        "requested_at, reviewed_at, txn_id, cancelled_at "
        "FROM v_my_account_requests ORDER BY requested_at DESC, request_id DESC LIMIT 200"))


def banks():
    return S.cached("banks", lambda: S.read(
        "SELECT bank_id, bank_name, bank_code FROM BANK ORDER BY bank_id",
        quiet_if_no_permission=True))


def account_types():
    return S.cached("types", lambda: S.read(
        "SELECT account_type_id, type_name, daily_limit FROM ACCOUNT_TYPE "
        "WHERE type_name <> 'SYSTEM' ORDER BY account_type_id",
        quiet_if_no_permission=True))


def history(account_id, from_date, to_date, page):
    """sp_account_history -> (lines, page_info) or None."""
    res = S.call("sp_account_history", account_id, from_date, to_date, int(page))
    if res is None:
        return None
    lines = res[0] if res else []
    info = res[1][0] if len(res) > 1 and res[1] else None
    return lines, info


def balance_at(account_id, on_date):
    res = S.call("sp_balance_at", account_id, on_date)
    if res and res[0]:
        return res[0][0]["balance"]
    return None


def find_account(number):
    res = S.call("sp_find_account", number)
    return res[0][0] if res and res[0] else None


# --------------------------------------------------------------- writes
def mark_seen():
    try:
        db.call(S.conn(), "sp_mark_activity_seen")
        return None
    except db.Error as error:
        return S.friendly_error(error)


def open_account(customer_id, bank_id, type_id):
    res = S.call("sp_open_account", customer_id, int(bank_id), int(type_id))
    if res is None:
        return None
    return res[0][0] if res and res[0] else {}


def transfer(preview, key):
    """Same bank -> sp_transfer_intra, otherwise sp_transfer_inter."""
    if preview["same_bank"]:
        res = S.call("sp_transfer_intra", preview["from_id"], preview["to_id"], preview["amount"], key)
    else:
        res = S.call("sp_transfer_inter", preview["from_id"], preview["to_bank_id"],
                     preview["to_number"], preview["amount"], key)
    if res is None:
        return None
    return res[0][0] if res and res[0] else {}


def submit_cash_request(kind, account_id, amount, key):
    proc = "sp_submit_deposit_request" if kind == "deposit" else "sp_submit_withdrawal_request"
    res = S.call(proc, account_id, amount, key)
    if res is None:
        return None
    return res[0][0] if res and res[0] else {}


def freeze(account_id):
    return S.call("sp_freeze_account", account_id) is not None


def request_unfreeze(account_id, key):
    return S.call("sp_request_account_unfreeze", account_id, key) is not None


def request_closure(account_id, key):
    return S.call("sp_request_account_closure", account_id, key) is not None


def cancel_request(request_id):
    return S.call("sp_cancel_account_request", int(request_id)) is not None


def generate_statement(account_id, start, end):
    """sp_generate_statement persists a statement and returns (header, lines)."""
    res = S.call("sp_generate_statement", account_id, start, end)
    if not res:
        return None
    head = res[0][0] if res[0] else None
    lines = res[1] if len(res) > 1 else []
    return head, lines
