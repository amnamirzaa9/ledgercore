
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_run_reconciliation;

DELIMITER //

CREATE PROCEDURE sp_run_reconciliation()
BEGIN
    DECLARE v_recon_id BIGINT;
    DECLARE v_total_debits DECIMAL(18,2) DEFAULT 0.00;
    DECLARE v_total_credits DECIMAL(18,2) DEFAULT 0.00;
    DECLARE v_discrepancy_count INT DEFAULT 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- 1. Create a reconciliation run
    INSERT INTO RECON_RUN (run_at, status)
    VALUES (CURRENT_TIMESTAMP, 'RUNNING');

    SET v_recon_id = LAST_INSERT_ID();

    -- 2. Calculate total debits and credits
    SELECT
        COALESCE(
            SUM(CASE
                WHEN direction = 'D' THEN amount
                ELSE 0
            END),
            0.00
        ),
        COALESCE(
            SUM(CASE
                WHEN direction = 'C' THEN amount
                ELSE 0
            END),
            0.00
        )
    INTO
        v_total_debits,
        v_total_credits
    FROM LEDGER_ENTRY;

    -- 3. Compare cached balances with ledger balances
    -- Record only accounts with differences
    INSERT INTO RECON_DISCREPANCY (
        recon_id,
        account_id,
        cached_balance,
        ledger_balance,
        difference
    )
    SELECT
        v_recon_id,
        a.account_id,
        a.balance,
        COALESCE(
            SUM(
                CASE
                    WHEN le.direction = 'C' THEN le.amount
                    WHEN le.direction = 'D' THEN -le.amount
                    ELSE 0
                END
            ),
            0.00
        ),
        a.balance - COALESCE(
            SUM(
                CASE
                    WHEN le.direction = 'C' THEN le.amount
                    WHEN le.direction = 'D' THEN -le.amount
                    ELSE 0
                END
            ),
            0.00
        )
    FROM ACCOUNT a
    LEFT JOIN LEDGER_ENTRY le
        ON a.account_id = le.account_id
    GROUP BY a.account_id, a.balance
    HAVING ABS(
        a.balance - COALESCE(
            SUM(
                CASE
                    WHEN le.direction = 'C' THEN le.amount
                    WHEN le.direction = 'D' THEN -le.amount
                    ELSE 0
                END
            ),
            0.00
        )
    ) > 0.00;

    -- 4. Count recorded discrepancies
    SELECT COUNT(*)
    INTO v_discrepancy_count
    FROM RECON_DISCREPANCY
    WHERE recon_id = v_recon_id;

    -- 5. Update reconciliation status
    UPDATE RECON_RUN
    SET status = CASE
        WHEN v_total_debits = v_total_credits
             AND v_discrepancy_count = 0
            THEN 'COMPLETED'
        ELSE 'UNBALANCED'
    END
    WHERE recon_id = v_recon_id;

    COMMIT;

    -- 6. Return reconciliation summary
    SELECT
        v_recon_id AS recon_id,
        v_total_debits AS total_debits,
        v_total_credits AS total_credits,
        (v_total_debits = v_total_credits) AS ledger_is_balanced,
        v_discrepancy_count AS discrepancy_count;

    -- 7. Return account discrepancies
    SELECT
        discrepancy_id,
        account_id,
        cached_balance,
        ledger_balance,
        difference
    FROM RECON_DISCREPANCY
    WHERE recon_id = v_recon_id
    ORDER BY account_id;

END //

DELIMITER ;
