
-- ================================================================
-- File: 204_v_account_balance.sql
-- Owner: B2
-- Project: LedgerCore
-- Phase: 1 - Account Management
-- Purpose: Calculate account balances from ledger entries
-- ================================================================

USE ledgercore;

DROP VIEW IF EXISTS v_account_balance;

CREATE VIEW v_account_balance AS
SELECT
    a.account_id,

    -- Balance stored in ACCOUNT table
    a.balance AS cached_balance,

    -- Actual balance calculated from ledger entries
    COALESCE(
        SUM(
            CASE
                WHEN le.direction = 'C' THEN le.amount
                WHEN le.direction = 'D' THEN -le.amount
                ELSE 0
            END
        ),
        0.00
    ) AS ledger_balance

FROM ACCOUNT a

LEFT JOIN LEDGER_ENTRY le
    ON a.account_id = le.account_id

GROUP BY
    a.account_id,
    a.balance;

-- ================================================================
-- END OF FILE
-- ================================================================
