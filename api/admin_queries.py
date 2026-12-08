"""Read-only SQL for the admin screens. Copied from app/services/admin.py so
both frontends show the same numbers. Everything that changes data goes
through the existing stored procedures (see main.py)."""

TXN_SELECT = """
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

TXN_WHERE = """
    WHERE (%s = '' OR CAST(t.txn_id AS CHAR) = %s OR fa.account_number LIKE %s OR ta.account_number LIKE %s
           OR fc.full_name LIKE %s OR tc.full_name LIKE %s OR i.dest_account_number LIKE %s)
      AND (%s = 'All' OR t.txn_type = %s)
      AND (%s = 'All' OR t.status = %s)
      AND t.created_at >= %s AND t.created_at < %s + INTERVAL 1 DAY"""

TXN_COUNT = """SELECT COUNT(*) AS n FROM TRANSACTIONS t
    JOIN ACCOUNT fa ON fa.account_id = t.from_account_id
    LEFT JOIN CUSTOMER fc ON fc.customer_id = fa.customer_id
    JOIN ACCOUNT ta ON ta.account_id = t.to_account_id
    LEFT JOIN CUSTOMER tc ON tc.customer_id = ta.customer_id
    LEFT JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id """

TXN_LINES = """
    SELECT l.entry_id, l.posted_at, l.direction, l.amount, a.account_number, a.account_kind,
           b.bank_code, c.full_name AS owner
    FROM LEDGER_ENTRY l
    JOIN ACCOUNT a ON a.account_id = l.account_id
    JOIN BANK b ON b.bank_id = a.bank_id
    LEFT JOIN CUSTOMER c ON c.customer_id = a.customer_id
    WHERE l.txn_id = %s ORDER BY l.entry_id"""

REQUEST_SELECT = """
    SELECT r.request_id, r.requested_at, r.reviewed_at, r.customer_id, c.full_name AS customer,
           c.email, r.account_id, a.account_number, a.status AS account_status, a.balance,
           b.bank_code, b.bank_name, t.type_name, t.daily_limit,
           r.request_type, r.amount, r.status, r.reason, r.txn_id, r.reviewed_by,
           rv.full_name AS reviewer, r.cancelled_at,
           (SELECT COALESCE(SUM(x.amount), 0) FROM TRANSACTIONS x WHERE x.from_account_id = a.account_id
              AND x.txn_type = 'WITHDRAWAL' AND x.status = 'POSTED' AND x.created_at >= CURDATE()) AS withdrawn_today
    FROM ACCOUNT_REQUEST r
    JOIN CUSTOMER c ON c.customer_id = r.customer_id
    JOIN ACCOUNT a  ON a.account_id = r.account_id
    JOIN BANK b     ON b.bank_id = a.bank_id
    JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
    LEFT JOIN CUSTOMER rv ON rv.customer_id = r.reviewed_by
"""

OVERVIEW = """
    SELECT (SELECT COUNT(*) FROM CUSTOMER WHERE role = 'CUSTOMER') AS customers,
           (SELECT COUNT(*) FROM ACCOUNT WHERE account_kind = 'CUSTOMER' AND status <> 'CLOSED') AS accounts,
           (SELECT COUNT(*) FROM ACCOUNT WHERE account_kind = 'CUSTOMER' AND status = 'FROZEN') AS frozen,
           (SELECT COALESCE(SUM(balance), 0) FROM ACCOUNT WHERE account_kind = 'CUSTOMER') AS customer_balances,
           (SELECT COUNT(*) FROM TRANSACTIONS WHERE txn_type = 'INTER_TRANSFER' AND status = 'PENDING') AS pending_transfers,
           (SELECT COALESCE(SUM(amount), 0) FROM TRANSACTIONS WHERE txn_type = 'INTER_TRANSFER' AND status = 'PENDING') AS pending_amount,
           (SELECT COUNT(*) FROM ACCOUNT_REQUEST WHERE status = 'PENDING') AS pending_requests,
           (SELECT MIN(requested_at) FROM ACCOUNT_REQUEST WHERE status = 'PENDING') AS oldest_request,
           (SELECT COUNT(*) FROM TRANSACTIONS WHERE created_at >= CURDATE() AND txn_type <> 'SETTLEMENT') AS today,
           (SELECT COALESCE(SUM(amount), 0) FROM TRANSACTIONS WHERE created_at >= CURDATE() AND txn_type <> 'SETTLEMENT') AS today_amount
"""

VOLUME = """
    SELECT DATE(created_at) AS day, COUNT(*) AS n, COALESCE(SUM(amount), 0) AS amount
    FROM TRANSACTIONS
    WHERE created_at >= CURDATE() - INTERVAL %s DAY AND txn_type <> 'SETTLEMENT'
    GROUP BY DATE(created_at) ORDER BY day"""

# Settlement legs excluded so inter-bank money is not counted twice (QA UI-07)
BY_TYPE = """
    SELECT txn_type, COUNT(*) AS n, COALESCE(SUM(amount), 0) AS amount
    FROM TRANSACTIONS
    WHERE created_at >= CURDATE() - INTERVAL %s DAY AND txn_type <> 'SETTLEMENT'
    GROUP BY txn_type ORDER BY amount DESC"""

LAST_RECON = """SELECT recon_id, run_at, status,
    (SELECT COUNT(*) FROM RECON_DISCREPANCY d WHERE d.recon_id = r.recon_id) AS discrepancies
    FROM RECON_RUN r ORDER BY recon_id DESC LIMIT %s"""

CUSTOMERS = """
    SELECT c.customer_id, c.full_name, c.email, c.phone, c.created_at,
           COUNT(a.account_id) AS accounts,
           COALESCE(SUM(a.status = 'FROZEN'), 0) AS frozen_accounts,
           COALESCE(SUM(a.balance), 0) AS total_balance,
           (SELECT COUNT(*) FROM ACCOUNT_REQUEST r WHERE r.customer_id = c.customer_id AND r.status = 'PENDING') AS pending_requests
    FROM CUSTOMER c
    LEFT JOIN ACCOUNT a ON a.customer_id = c.customer_id AND a.account_kind = 'CUSTOMER'
    WHERE c.role = 'CUSTOMER'
      AND (%s = '' OR c.full_name LIKE %s OR c.email LIKE %s OR c.phone LIKE %s)
    GROUP BY c.customer_id, c.full_name, c.email, c.phone, c.created_at
    ORDER BY c.customer_id DESC LIMIT 200"""

ACCOUNTS = """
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
      AND (%s = 'All' OR a.account_kind = %s)
      AND (%s IS NULL OR a.customer_id = %s)
    ORDER BY a.account_kind = 'CUSTOMER' DESC, a.account_id DESC LIMIT 300"""

ACCOUNT = """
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
    WHERE a.account_id = %s"""

ACCOUNT_LEDGER = """
    SELECT l.entry_id, l.posted_at, l.txn_id, t.txn_type, t.status, l.direction, l.amount
    FROM LEDGER_ENTRY l JOIN TRANSACTIONS t ON t.txn_id = l.txn_id
    WHERE l.account_id = %s ORDER BY l.entry_id DESC LIMIT 25"""

PENDING_SETTLEMENT = """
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
    ORDER BY t.txn_id"""

SETTLEMENT_HISTORY = """
    SELECT t.txn_id, t.created_at, i.settled_at, t.amount, t.status,
           fa.account_number AS from_account, sb.bank_code AS from_bank,
           i.dest_account_number AS to_account, dbk.bank_code AS to_bank, i.failure_reason
    FROM TRANSACTIONS t
    JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id
    JOIN ACCOUNT fa ON fa.account_id = t.from_account_id
    JOIN BANK sb  ON sb.bank_id = i.source_bank_id
    JOIN BANK dbk ON dbk.bank_id = i.dest_bank_id
    WHERE t.txn_type = 'INTER_TRANSFER' AND t.status <> 'PENDING'
    ORDER BY COALESCE(i.settled_at, t.created_at) DESC LIMIT 15"""

DISCREPANCIES = """
    SELECT d.account_id, a.account_number, a.account_kind, b.bank_code,
           d.cached_balance, d.ledger_balance, d.difference
    FROM RECON_DISCREPANCY d
    JOIN ACCOUNT a ON a.account_id = d.account_id
    JOIN BANK b ON b.bank_id = a.bank_id
    WHERE d.recon_id = %s ORDER BY d.account_id"""

LEDGER_TOTALS = """SELECT COALESCE(SUM(IF(direction = 'D', amount, 0)), 0) AS debits,
    COALESCE(SUM(IF(direction = 'C', amount, 0)), 0) AS credits, COUNT(*) AS line_count FROM LEDGER_ENTRY"""

REPORT_DAILY = """
    SELECT DATE(created_at) AS day, COUNT(*) AS n,
           COALESCE(SUM(IF(txn_type = 'DEPOSIT', amount, 0)), 0) AS deposits,
           COALESCE(SUM(IF(txn_type = 'WITHDRAWAL', amount, 0)), 0) AS withdrawals,
           COALESCE(SUM(IF(txn_type = 'INTRA_TRANSFER', amount, 0)), 0) AS intra,
           COALESCE(SUM(IF(txn_type = 'INTER_TRANSFER', amount, 0)), 0) AS inter,
           COALESCE(SUM(IF(txn_type = 'REVERSAL', amount, 0)), 0) AS reversals
    FROM TRANSACTIONS
    WHERE created_at >= CURDATE() - INTERVAL %s DAY AND txn_type <> 'SETTLEMENT'
    GROUP BY DATE(created_at) ORDER BY day"""

REPORT_BY_BANK = """
    SELECT b.bank_code, b.bank_name, COUNT(t.txn_id) AS n, COALESCE(SUM(t.amount), 0) AS amount
    FROM BANK b
    LEFT JOIN ACCOUNT a ON a.bank_id = b.bank_id
    LEFT JOIN TRANSACTIONS t ON t.from_account_id = a.account_id
         AND t.created_at >= CURDATE() - INTERVAL %s DAY
         AND t.txn_type IN ('WITHDRAWAL', 'INTRA_TRANSFER', 'INTER_TRANSFER')
    GROUP BY b.bank_id, b.bank_code, b.bank_name ORDER BY b.bank_id"""

SCHEDULED = """
    SELECT s.schedule_id, fa.account_number AS from_account, fc.full_name AS payer,
           ta.account_number AS to_account, tc.full_name AS payee,
           s.amount, s.frequency, s.next_run_at, s.is_active,
           (s.is_active AND s.next_run_at <= NOW()) AS is_due
    FROM SCHEDULED_PAYMENT s
    JOIN ACCOUNT fa ON fa.account_id = s.from_account_id
    LEFT JOIN CUSTOMER fc ON fc.customer_id = fa.customer_id
    JOIN ACCOUNT ta ON ta.account_id = s.to_account_id
    LEFT JOIN CUSTOMER tc ON tc.customer_id = ta.customer_id
    ORDER BY s.next_run_at"""

BANKS_OVERVIEW = """
    SELECT b.bank_id, b.bank_code, b.bank_name,
           COALESCE(SUM(a.account_kind = 'CUSTOMER'), 0) AS customer_accounts,
           COALESCE(SUM(IF(a.account_kind = 'CUSTOMER', a.balance, 0)), 0) AS customer_balance,
           COALESCE(SUM(IF(a.account_kind = 'CASH', a.balance, 0)), 0) AS cash_balance,
           COALESCE(SUM(IF(a.account_kind = 'CLEARING', a.balance, 0)), 0) AS clearing_balance
    FROM BANK b LEFT JOIN ACCOUNT a ON a.bank_id = b.bank_id
    GROUP BY b.bank_id, b.bank_code, b.bank_name ORDER BY b.bank_id"""

ACTIVITY = """
    SELECT * FROM (
        SELECT r.requested_at AS at, 'REQUEST_SUBMITTED' AS kind,
               CONCAT(c.full_name, ' submitted ', LOWER(REPLACE(r.request_type, '_', ' ')), ' request #', r.request_id) AS text,
               r.amount
        FROM ACCOUNT_REQUEST r JOIN CUSTOMER c ON c.customer_id = r.customer_id
        UNION ALL
        SELECT r.reviewed_at, CONCAT('REQUEST_', r.status), CONCAT('Request #', r.request_id, ' ', LOWER(r.status)), r.amount
        FROM ACCOUNT_REQUEST r WHERE r.reviewed_at IS NOT NULL
        UNION ALL
        SELECT r.cancelled_at, 'REQUEST_CANCELLED', CONCAT('Request #', r.request_id, ' cancelled by the customer'), r.amount
        FROM ACCOUNT_REQUEST r WHERE r.cancelled_at IS NOT NULL
        UNION ALL
        SELECT i.settled_at, 'SETTLED', CONCAT('Inter-bank transfer #', i.txn_id, ' settled'), t.amount
        FROM INTERBANK_TRANSFER i JOIN TRANSACTIONS t ON t.txn_id = i.txn_id WHERE i.settled_at IS NOT NULL
        UNION ALL
        SELECT t.created_at, 'REVERSAL', CONCAT('Reversal #', t.txn_id, ' posted (refund)'), t.amount
        FROM TRANSACTIONS t WHERE t.txn_type = 'REVERSAL'
        UNION ALL
        SELECT run_at, CONCAT('RECON_', status), CONCAT('Reconciliation run #', recon_id, ': ', LOWER(status)), NULL
        FROM RECON_RUN
    ) x ORDER BY at DESC LIMIT %s"""
