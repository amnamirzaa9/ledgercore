"""Admin data access (ledger_admin MySQL login).

Reads use the tables/views granted to ledger_admin_role. CUSTOMER is read
only through its granted columns (never password_hash). All changes go
through existing procedures: sp_deposit, sp_withdraw, sp_freeze_account,
sp_close_account, sp_review_account_request, sp_run_settlement,
sp_fail_transfer, sp_run_reconciliation, sp_run_scheduled_payments.
"""

from datetime import date, timedelta
from decimal import Decimal

from core import session as S

# Shared SQL fragments --------------------------------------------------------
_TXN_SELECT = """
    SELECT t.txn_id, t.created_at, t.txn_type, t.status, t.amount, t.idempotency_key,
           t.from_account_id, fa.account_number AS from_account, fa.account_kind AS from_kind,
           fb.bank_code AS from_bank, fc.full_name AS from_owner,
           t.to_account_id, ta.account_number AS to_account, ta.account_kind AS to_kind,
           tb.bank_code AS to_bank, tc.full_name AS to_owner,
           i.dest_account_number, db2.bank_code AS dest_bank, i.failure_reason, i.settled_at
    FROM TRANSACTIONS t
    JOIN ACCOUNT fa ON fa.account_id = t.from_account_id
    JOIN BANK fb    ON fb.bank_id = fa.bank_id
    LEFT JOIN CUSTOMER fc ON fc.customer_id = fa.customer_id
    JOIN ACCOUNT ta ON ta.account_id = t.to_account_id
    JOIN BANK tb    ON tb.bank_id = ta.bank_id
    LEFT JOIN CUSTOMER tc ON tc.customer_id = ta.customer_id
    LEFT JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id
    LEFT JOIN BANK db2 ON db2.bank_id = i.dest_bank_id
"""

_REQUEST_SELECT = """
    SELECT r.request_id, r.requested_at, r.reviewed_at, r.customer_id, c.full_name AS customer,
           c.email, r.account_id, a.account_number, a.status AS account_status, a.balance,
           b.bank_code, b.bank_name, t.type_name, t.daily_limit,
           r.request_type, r.amount, r.status, r.reason, r.txn_id, r.reviewed_by,
           rv.full_name AS reviewer, r.cancelled_at
    FROM ACCOUNT_REQUEST r
    JOIN CUSTOMER c ON c.customer_id = r.customer_id
    JOIN ACCOUNT a  ON a.account_id = r.account_id
    JOIN BANK b     ON b.bank_id = a.bank_id
    JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
    LEFT JOIN CUSTOMER rv ON rv.customer_id = r.reviewed_by
"""


# ------------------------------------------------------------- dashboard
def overview():
    rows = S.cached("overview", lambda: S.read("""
        SELECT (SELECT COUNT(*) FROM CUSTOMER WHERE role = 'CUSTOMER') AS customers,
               (SELECT COUNT(*) FROM ACCOUNT WHERE account_kind = 'CUSTOMER' AND status <> 'CLOSED') AS accounts,
               (SELECT COUNT(*) FROM ACCOUNT WHERE account_kind = 'CUSTOMER' AND status = 'FROZEN') AS frozen,
               (SELECT COALESCE(SUM(balance), 0) FROM ACCOUNT WHERE account_kind = 'CUSTOMER') AS customer_money,
               (SELECT COUNT(*) FROM TRANSACTIONS WHERE txn_type = 'INTER_TRANSFER' AND status = 'PENDING') AS pending,
               (SELECT COALESCE(SUM(amount), 0) FROM TRANSACTIONS
                 WHERE txn_type = 'INTER_TRANSFER' AND status = 'PENDING') AS pending_amount,
               (SELECT COUNT(*) FROM ACCOUNT_REQUEST WHERE status = 'PENDING') AS pending_requests,
               (SELECT COUNT(*) FROM TRANSACTIONS WHERE created_at >= CURDATE()) AS today,
               (SELECT COALESCE(SUM(amount), 0) FROM TRANSACTIONS
                 WHERE created_at >= CURDATE() AND txn_type <> 'SETTLEMENT') AS today_amount
    """))
    return rows[0] if rows else None


def badge_counts():
    """Small counts for the sidebar badges. Quiet on errors."""
    def load():
        rows = S.read("""
            SELECT (SELECT COUNT(*) FROM ACCOUNT_REQUEST WHERE status = 'PENDING') AS requests,
                   (SELECT COUNT(*) FROM TRANSACTIONS
                     WHERE txn_type = 'INTER_TRANSFER' AND status = 'PENDING') AS settlement
        """, quiet_if_no_permission=True)
        return rows[0] if rows else {"requests": 0, "settlement": 0}
    return S.cached("badges", load)


def last_recon():
    rows = S.cached("last_recon", lambda: S.read(
        "SELECT recon_id, run_at, status, "
        "(SELECT COUNT(*) FROM RECON_DISCREPANCY d WHERE d.recon_id = r.recon_id) AS discrepancies "
        "FROM RECON_RUN r ORDER BY recon_id DESC LIMIT 1"))
    return rows[0] if rows else None


def volume_by_day(days=7):
    """Transaction count and amount per day for the last N days (settlement legs excluded)."""
    start = date.today() - timedelta(days=days - 1)
    rows = S.read("""
        SELECT DATE(created_at) AS day, COUNT(*) AS n, COALESCE(SUM(amount), 0) AS amount
        FROM TRANSACTIONS
        WHERE created_at >= %s AND txn_type <> 'SETTLEMENT'
        GROUP BY DATE(created_at)""", (start,))
    if rows is None:
        return None
    by_day = {r["day"]: r for r in rows}
    out = []
    for i in range(days):
        day = start + timedelta(days=i)
        r = by_day.get(day)
        out.append({"day": day, "n": int(r["n"]) if r else 0,
                    "amount": r["amount"] if r else Decimal("0")})
    return out


def by_type(start, end):
    return S.read("""
        SELECT txn_type, COUNT(*) AS n, COALESCE(SUM(amount), 0) AS amount
        FROM TRANSACTIONS
        WHERE created_at >= %s AND created_at < %s + INTERVAL 1 DAY
        GROUP BY txn_type ORDER BY amount DESC""", (start, end))


def latest_transactions(limit=8):
    return S.read(_TXN_SELECT + " ORDER BY t.txn_id DESC LIMIT %s", (int(limit),))


def activity_feed(limit=20, start=None, end=None, kinds=None):
    """Operational activity derived from existing records. There is no
    dedicated audit-log table in the schema, so this lists what the data
    already records: request submissions/reviews/cancellations, settlements,
    reversals and reconciliation runs. (STATEMENT has no timestamp column and
    logins are not recorded, so neither can appear here.)"""
    start = start or (date.today() - timedelta(days=3650))
    end = end or date.today()
    rows = S.read("""
        SELECT * FROM (
            SELECT r.requested_at AS at, 'REQUEST_SUBMITTED' AS kind,
                   CONCAT(c.full_name, ' submitted ', LOWER(REPLACE(r.request_type, '_', ' ')), ' request #', r.request_id) AS text,
                   c.full_name AS actor, r.amount
            FROM ACCOUNT_REQUEST r JOIN CUSTOMER c ON c.customer_id = r.customer_id
            UNION ALL
            SELECT r.reviewed_at, CONCAT('REQUEST_', r.status),
                   CONCAT('Request #', r.request_id, ' ', LOWER(r.status)), rv.full_name, r.amount
            FROM ACCOUNT_REQUEST r LEFT JOIN CUSTOMER rv ON rv.customer_id = r.reviewed_by
            WHERE r.reviewed_at IS NOT NULL
            UNION ALL
            SELECT r.cancelled_at, 'REQUEST_CANCELLED',
                   CONCAT('Request #', r.request_id, ' cancelled by customer'), c.full_name, r.amount
            FROM ACCOUNT_REQUEST r JOIN CUSTOMER c ON c.customer_id = r.customer_id
            WHERE r.cancelled_at IS NOT NULL
            UNION ALL
            SELECT i.settled_at, 'SETTLED',
                   CONCAT('Inter-bank transfer #', i.txn_id, ' settled'), NULL, t.amount
            FROM INTERBANK_TRANSFER i JOIN TRANSACTIONS t ON t.txn_id = i.txn_id
            WHERE i.settled_at IS NOT NULL
            UNION ALL
            SELECT t.created_at, 'REVERSAL', CONCAT('Reversal #', t.txn_id, ' posted (refund)'), NULL, t.amount
            FROM TRANSACTIONS t WHERE t.txn_type = 'REVERSAL'
            UNION ALL
            SELECT run_at, CONCAT('RECON_', status), CONCAT('Reconciliation run #', recon_id, ': ', LOWER(status)),
                   NULL, NULL
            FROM RECON_RUN
        ) x
        WHERE at >= %s AND at < %s + INTERVAL 1 DAY
        ORDER BY at DESC
        LIMIT %s""", (start, end, int(limit)))
    if rows is None:
        return None
    if kinds:
        rows = [r for r in rows if any(str(r["kind"]).startswith(k) for k in kinds)]
    return rows


# --------------------------------------------------------------- customers
def customers(search=""):
    like = f"%{search.strip()}%"
    return S.read("""
        SELECT c.customer_id, c.full_name, c.email, c.phone, c.created_at,
               COUNT(a.account_id) AS accounts,
               SUM(a.status = 'ACTIVE') AS active_accounts,
               SUM(a.status = 'FROZEN') AS frozen_accounts,
               COALESCE(SUM(a.balance), 0) AS total_balance,
               (SELECT COUNT(*) FROM ACCOUNT_REQUEST r
                 WHERE r.customer_id = c.customer_id AND r.status = 'PENDING') AS pending_requests
        FROM CUSTOMER c
        LEFT JOIN ACCOUNT a ON a.customer_id = c.customer_id AND a.account_kind = 'CUSTOMER'
        WHERE c.role = 'CUSTOMER'
          AND (%s = '' OR c.full_name LIKE %s OR c.email LIKE %s OR c.phone LIKE %s)
        GROUP BY c.customer_id, c.full_name, c.email, c.phone, c.created_at
        ORDER BY c.customer_id DESC""", (search.strip(), like, like, like))


def customer(customer_id):
    rows = S.read("SELECT customer_id, full_name, email, phone, role, created_at "
                  "FROM CUSTOMER WHERE customer_id = %s", (int(customer_id),))
    return rows[0] if rows else None


def customer_requests(customer_id, limit=20):
    return S.read(_REQUEST_SELECT + " WHERE r.customer_id = %s ORDER BY r.requested_at DESC LIMIT %s",
                  (int(customer_id), int(limit)))


# ---------------------------------------------------------------- accounts
def accounts(search="", status="All", bank="All", kind="CUSTOMER", customer_id=None):
    like = f"%{search.strip()}%"
    sql = """
        SELECT a.account_id, a.account_number, a.customer_id,
               COALESCE(c.full_name, CONCAT(b.bank_code, ' ', a.account_kind)) AS owner,
               b.bank_code, b.bank_name, a.account_kind, t.type_name, t.daily_limit,
               a.balance, a.status, a.opened_at
        FROM ACCOUNT a
        JOIN BANK b ON b.bank_id = a.bank_id
        JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
        LEFT JOIN CUSTOMER c ON c.customer_id = a.customer_id
        WHERE (%s = '' OR c.full_name LIKE %s OR a.account_number LIKE %s OR c.email LIKE %s)
          AND (%s = 'All' OR a.status = %s)
          AND (%s = 'All' OR b.bank_code = %s)
          AND (%s = 'All' OR a.account_kind = %s)
          AND (%s IS NULL OR a.customer_id = %s)
        ORDER BY a.account_kind = 'CUSTOMER' DESC, a.account_id DESC"""
    return S.read(sql, (search.strip(), like, like, like, status, status, bank, bank,
                        kind, kind, customer_id, customer_id))


def account(account_id):
    rows = S.read("""
        SELECT a.account_id, a.account_number, a.customer_id, c.full_name AS owner, c.email,
               b.bank_code, b.bank_name, a.account_kind, t.type_name, t.daily_limit,
               a.balance, a.status, a.opened_at, v.ledger_balance,
               (SELECT COUNT(*) FROM TRANSACTIONS x WHERE (x.from_account_id = a.account_id
                  OR x.to_account_id = a.account_id) AND x.status = 'PENDING') AS pending_txns,
               (SELECT COUNT(*) FROM ACCOUNT_REQUEST r WHERE r.account_id = a.account_id
                  AND r.status = 'PENDING') AS pending_requests,
               (SELECT COALESCE(SUM(x.amount), 0) FROM TRANSACTIONS x WHERE x.from_account_id = a.account_id
                  AND x.txn_type = 'WITHDRAWAL' AND x.status = 'POSTED' AND x.created_at >= CURDATE()) AS withdrawn_today
        FROM ACCOUNT a
        JOIN BANK b ON b.bank_id = a.bank_id
        JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
        LEFT JOIN CUSTOMER c ON c.customer_id = a.customer_id
        LEFT JOIN v_account_balance v ON v.account_id = a.account_id
        WHERE a.account_id = %s""", (int(account_id),))
    return rows[0] if rows else None


def account_ledger(account_id, limit=25):
    return S.read("""
        SELECT l.entry_id, l.posted_at, l.txn_id, t.txn_type, t.status, l.direction,
               IF(l.direction = 'C', l.amount, -l.amount) AS amount
        FROM LEDGER_ENTRY l JOIN TRANSACTIONS t ON t.txn_id = l.txn_id
        WHERE l.account_id = %s
        ORDER BY l.entry_id DESC LIMIT %s""", (int(account_id), int(limit)))


def bank_codes():
    rows = S.cached("bank_codes", lambda: S.read("SELECT bank_code FROM BANK ORDER BY bank_id"))
    return [r["bank_code"] for r in (rows or [])]


def bank_map():
    rows = S.cached("bank_map", lambda: S.read("SELECT bank_id, bank_code FROM BANK"))
    return {r["bank_id"]: r["bank_code"] for r in (rows or [])}


def banks_overview():
    return S.read("""
        SELECT b.bank_id, b.bank_code, b.bank_name,
               SUM(a.account_kind = 'CUSTOMER') AS customer_accounts,
               COALESCE(SUM(IF(a.account_kind = 'CUSTOMER', a.balance, 0)), 0) AS customer_balance,
               COALESCE(SUM(IF(a.account_kind = 'CASH', a.balance, 0)), 0) AS cash_balance,
               COALESCE(SUM(IF(a.account_kind = 'CLEARING', a.balance, 0)), 0) AS clearing_balance
        FROM BANK b LEFT JOIN ACCOUNT a ON a.bank_id = b.bank_id
        GROUP BY b.bank_id, b.bank_code, b.bank_name ORDER BY b.bank_id""")


def account_types():
    return S.read("SELECT account_type_id, type_name, daily_limit FROM ACCOUNT_TYPE ORDER BY account_type_id")


def freeze(account_id):
    return S.call("sp_freeze_account", int(account_id)) is not None


def close(account_id):
    return S.call("sp_close_account", int(account_id)) is not None


# ------------------------------------------------------------ transactions
PAGE_SIZE = 25


def transactions(search="", txn_type="All", status="All", start=None, end=None, page=1):
    like = f"%{search.strip()}%"
    start = start or date(2000, 1, 1)
    end = end or date.today()
    where = """
        WHERE (%s = '' OR CAST(t.txn_id AS CHAR) = %s OR fa.account_number LIKE %s OR ta.account_number LIKE %s
               OR fc.full_name LIKE %s OR tc.full_name LIKE %s OR i.dest_account_number LIKE %s)
          AND (%s = 'All' OR t.txn_type = %s)
          AND (%s = 'All' OR t.status = %s)
          AND t.created_at >= %s AND t.created_at < %s + INTERVAL 1 DAY"""
    args = (search.strip(), search.strip(), like, like, like, like, like,
            txn_type, txn_type, status, status, start, end)
    count = S.read("SELECT COUNT(*) AS n, COALESCE(SUM(t.amount), 0) AS amount FROM TRANSACTIONS t "
                   "JOIN ACCOUNT fa ON fa.account_id = t.from_account_id "
                   "LEFT JOIN CUSTOMER fc ON fc.customer_id = fa.customer_id "
                   "JOIN ACCOUNT ta ON ta.account_id = t.to_account_id "
                   "LEFT JOIN CUSTOMER tc ON tc.customer_id = ta.customer_id "
                   "LEFT JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id " + where, args)
    if count is None:
        return None
    page = max(int(page), 1)
    rows = S.read(_TXN_SELECT + where + " ORDER BY t.txn_id DESC LIMIT %s OFFSET %s",
                  args + (PAGE_SIZE, (page - 1) * PAGE_SIZE))
    if rows is None:
        return None
    return rows, int(count[0]["n"]), count[0]["amount"]


def transaction(txn_id):
    rows = S.read(_TXN_SELECT + " WHERE t.txn_id = %s", (int(txn_id),))
    return rows[0] if rows else None


def transaction_lines(txn_id):
    return S.read("""
        SELECT l.entry_id, l.posted_at, l.direction, l.amount, a.account_number, a.account_kind,
               b.bank_code, c.full_name AS owner
        FROM LEDGER_ENTRY l
        JOIN ACCOUNT a ON a.account_id = l.account_id
        JOIN BANK b ON b.bank_id = a.bank_id
        LEFT JOIN CUSTOMER c ON c.customer_id = a.customer_id
        WHERE l.txn_id = %s ORDER BY l.entry_id""", (int(txn_id),))


# ---------------------------------------------------------------- requests
def pending_requests(request_type="All"):
    return S.read(_REQUEST_SELECT + """
        WHERE r.status = 'PENDING' AND (%s = 'All' OR r.request_type = %s)
        ORDER BY r.requested_at, r.request_id""", (request_type, request_type))


def request_history(limit=50):
    return S.read(_REQUEST_SELECT + " WHERE r.status <> 'PENDING' "
                  "ORDER BY COALESCE(r.reviewed_at, r.cancelled_at, r.requested_at) DESC LIMIT %s", (int(limit),))


def review_request(request_id, action, reason):
    """sp_review_account_request(request_id, 'APPROVE'|'REJECT', reason).
    Returns the result row, or None (error already shown)."""
    res = S.call("sp_review_account_request", int(request_id), action, reason or None)
    if res is None:
        return None
    return res[0][0] if res and res[0] else {}


# -------------------------------------------------------------- settlement
def pending_settlement():
    return S.read("""
        SELECT t.txn_id, t.created_at, t.amount,
               fa.account_number AS from_account, fc.full_name AS sender, sb.bank_code AS from_bank,
               i.dest_account_number AS to_account, dbk.bank_code AS to_bank,
               da.account_id AS dest_account_id, da.status AS dest_status, da.account_kind AS dest_kind
        FROM TRANSACTIONS t
        JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id
        JOIN ACCOUNT fa ON fa.account_id = t.from_account_id
        LEFT JOIN CUSTOMER fc ON fc.customer_id = fa.customer_id
        JOIN BANK sb  ON sb.bank_id = i.source_bank_id
        JOIN BANK dbk ON dbk.bank_id = i.dest_bank_id
        LEFT JOIN ACCOUNT da ON da.bank_id = i.dest_bank_id AND da.account_number = i.dest_account_number
        WHERE t.txn_type = 'INTER_TRANSFER' AND t.status = 'PENDING'
        ORDER BY t.txn_id""")


def settlement_history(limit=15):
    return S.read("""
        SELECT t.txn_id, t.created_at, i.settled_at, t.amount, t.status,
               fa.account_number AS from_account, sb.bank_code AS from_bank,
               i.dest_account_number AS to_account, dbk.bank_code AS to_bank, i.failure_reason
        FROM TRANSACTIONS t
        JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id
        JOIN ACCOUNT fa ON fa.account_id = t.from_account_id
        JOIN BANK sb  ON sb.bank_id = i.source_bank_id
        JOIN BANK dbk ON dbk.bank_id = i.dest_bank_id
        WHERE t.txn_type = 'INTER_TRANSFER' AND t.status <> 'PENDING'
        ORDER BY COALESCE(i.settled_at, t.created_at) DESC LIMIT %s""", (int(limit),))


def run_settlement():
    return S.call("sp_run_settlement")


def fail_transfer(txn_id, reason):
    res = S.call("sp_fail_transfer", int(txn_id), reason)
    if res is None:
        return None
    return res[0][0] if res and res[0] else {}


# ---------------------------------------------------------- reconciliation
def run_reconciliation():
    return S.call("sp_run_reconciliation")


def recon_runs(limit=15):
    return S.read("""
        SELECT r.recon_id, r.run_at, r.status,
               (SELECT COUNT(*) FROM RECON_DISCREPANCY d WHERE d.recon_id = r.recon_id) AS discrepancies
        FROM RECON_RUN r ORDER BY r.recon_id DESC LIMIT %s""", (int(limit),))


def recon_discrepancies(recon_id):
    return S.read("""
        SELECT d.account_id, a.account_number, a.account_kind, b.bank_code,
               d.cached_balance, d.ledger_balance, d.difference
        FROM RECON_DISCREPANCY d
        JOIN ACCOUNT a ON a.account_id = d.account_id
        JOIN BANK b ON b.bank_id = a.bank_id
        WHERE d.recon_id = %s ORDER BY d.account_id""", (int(recon_id),))


def ledger_totals():
    rows = S.read("""
        SELECT COALESCE(SUM(IF(direction = 'D', amount, 0)), 0) AS debits,
               COALESCE(SUM(IF(direction = 'C', amount, 0)), 0) AS credits,
               COUNT(*) AS line_count
        FROM LEDGER_ENTRY""")
    return rows[0] if rows else None


# ------------------------------------------------------------------ reports
def report_daily(start, end):
    return S.read("""
        SELECT DATE(created_at) AS day,
               COUNT(*) AS n,
               COALESCE(SUM(IF(txn_type = 'DEPOSIT', amount, 0)), 0) AS deposits,
               COALESCE(SUM(IF(txn_type = 'WITHDRAWAL', amount, 0)), 0) AS withdrawals,
               COALESCE(SUM(IF(txn_type = 'INTRA_TRANSFER', amount, 0)), 0) AS intra,
               COALESCE(SUM(IF(txn_type = 'INTER_TRANSFER', amount, 0)), 0) AS inter,
               COALESCE(SUM(IF(txn_type = 'REVERSAL', amount, 0)), 0) AS reversals
        FROM TRANSACTIONS
        WHERE created_at >= %s AND created_at < %s + INTERVAL 1 DAY
        GROUP BY DATE(created_at) ORDER BY day""", (start, end))


def report_by_bank(start, end):
    return S.read("""
        SELECT b.bank_code, b.bank_name, COUNT(t.txn_id) AS n, COALESCE(SUM(t.amount), 0) AS amount
        FROM BANK b
        LEFT JOIN ACCOUNT a ON a.bank_id = b.bank_id
        LEFT JOIN TRANSACTIONS t ON t.from_account_id = a.account_id
             AND t.created_at >= %s AND t.created_at < %s + INTERVAL 1 DAY
             AND t.txn_type IN ('WITHDRAWAL', 'INTRA_TRANSFER', 'INTER_TRANSFER')
        GROUP BY b.bank_id, b.bank_code, b.bank_name ORDER BY b.bank_id""", (start, end))


# --------------------------------------------------------------- cash desk
def desk_find(number):
    res = S.call("sp_find_account", number)
    if not res or not res[0]:
        return None
    found = dict(res[0][0])
    bal = S.read("SELECT balance, status FROM ACCOUNT WHERE account_id = %s", (found["account_id"],))
    found["balance"] = bal[0]["balance"] if bal else None
    return found


def desk_post(kind, account_id, amount, key):
    proc = "sp_deposit" if kind == "deposit" else "sp_withdraw"
    res = S.call(proc, int(account_id), amount, key)
    if res is None:
        return None
    return res[0][0] if res and res[0] else {}


# -------------------------------------------------------- scheduled payments
def scheduled_payments():
    return S.read("""
        SELECT s.schedule_id, fa.account_number AS from_account, fc.full_name AS payer,
               ta.account_number AS to_account, tc.full_name AS payee,
               s.amount, s.frequency, s.next_run_at, s.is_active
        FROM SCHEDULED_PAYMENT s
        JOIN ACCOUNT fa ON fa.account_id = s.from_account_id
        LEFT JOIN CUSTOMER fc ON fc.customer_id = fa.customer_id
        JOIN ACCOUNT ta ON ta.account_id = s.to_account_id
        LEFT JOIN CUSTOMER tc ON tc.customer_id = ta.customer_id
        ORDER BY s.next_run_at""")


def run_scheduled():
    return S.call("sp_run_scheduled_payments") is not None


# ------------------------------------------------------------ global search
def search_everything(text):
    text = text.strip()
    if not text:
        return [], []
    like = f"%{text}%"
    custs = S.read("SELECT customer_id, full_name, email FROM CUSTOMER WHERE role = 'CUSTOMER' "
                   "AND (full_name LIKE %s OR email LIKE %s) ORDER BY full_name LIMIT 6", (like, like)) or []
    accs = S.read("""SELECT a.account_id, a.account_number, a.status, b.bank_code, c.full_name AS owner
                     FROM ACCOUNT a JOIN BANK b ON b.bank_id = a.bank_id
                     LEFT JOIN CUSTOMER c ON c.customer_id = a.customer_id
                     WHERE a.account_number LIKE %s ORDER BY a.account_id LIMIT 6""", (like,)) or []
    return custs, accs
