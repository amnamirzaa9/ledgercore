
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_generate_statement;

DELIMITER //

CREATE PROCEDURE sp_generate_statement(
    IN p_account_id INT,
    IN p_start_date DATE,
    IN p_end_date DATE
)
BEGIN
    DECLARE v_account_count INT DEFAULT 0;
    DECLARE v_opening_balance DECIMAL(18,2) DEFAULT 0.00;
    DECLARE v_closing_balance DECIMAL(18,2) DEFAULT 0.00;
    DECLARE v_statement_id BIGINT;
    DECLARE v_existing_id  BIGINT DEFAULT NULL;
    DECLARE v_line_count   INT DEFAULT 0;

    -- Roll back the complete operation if any SQL error occurs
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

        -- Verify that the current user can access this account
    IF NOT COALESCE(
        fn_can_see_account(p_account_id),
        FALSE
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'You can only use your own accounts';
    END IF;

    START TRANSACTION;

    -- 1. Validate the date range
    IF p_start_date IS NULL
       OR p_end_date IS NULL
       OR p_end_date < p_start_date THEN

        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid statement date range';
    END IF;

    -- 2. Validate account existence
    SELECT COUNT(*)
    INTO v_account_count
    FROM ACCOUNT
    WHERE account_id = p_account_id;

    IF v_account_count = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account does not exist';
    END IF;

    -- Lock the account row during statement generation
    SELECT account_id
    INTO v_account_count
    FROM ACCOUNT
    WHERE account_id = p_account_id
    FOR UPDATE;

    -- 3. Calculate opening balance
    -- Include all entries before the starting date
    SELECT COALESCE(
        SUM(
            CASE
                WHEN direction = 'C' THEN amount
                WHEN direction = 'D' THEN -amount
                ELSE 0
            END
        ),
        0.00
    )
    INTO v_opening_balance
    FROM LEDGER_ENTRY
    WHERE account_id = p_account_id
      AND posted_at < p_start_date;

    -- 4. Calculate closing balance
    -- Include all entries up to and including the end date
    SELECT COALESCE(
        SUM(
            CASE
                WHEN direction = 'C' THEN amount
                WHEN direction = 'D' THEN -amount
                ELSE 0
            END
        ),
        0.00
    )
    INTO v_closing_balance
    FROM LEDGER_ENTRY
    WHERE account_id = p_account_id
      AND posted_at < DATE_ADD(p_end_date, INTERVAL 1 DAY);

    -- QA DB-05: the ledger is append-only, so if a statement for the same
    -- account and period already has the same balances and the same number
    -- of lines, it is identical: return it instead of saving a copy.
    SELECT COUNT(*) INTO v_line_count
    FROM LEDGER_ENTRY
    WHERE account_id = p_account_id
      AND posted_at >= p_start_date
      AND posted_at < DATE_ADD(p_end_date, INTERVAL 1 DAY);

    SELECT s.statement_id INTO v_existing_id
    FROM STATEMENT s
    WHERE s.account_id = p_account_id
      AND s.period_start = p_start_date
      AND s.period_end = p_end_date
      AND s.opening_balance = v_opening_balance
      AND s.closing_balance = v_closing_balance
      AND (SELECT COUNT(*) FROM STATEMENT_LINE l WHERE l.statement_id = s.statement_id) = v_line_count
    ORDER BY s.statement_id DESC
    LIMIT 1;

    IF v_existing_id IS NOT NULL THEN
        SET v_statement_id = v_existing_id;
    ELSE
        -- 5. Create statement header
        INSERT INTO STATEMENT (
            account_id,
            period_start,
            period_end,
            opening_balance,
            closing_balance
        )
        VALUES (
            p_account_id,
            p_start_date,
            p_end_date,
            v_opening_balance,
            v_closing_balance
        );

        SET v_statement_id = LAST_INSERT_ID();

        -- 6. Insert statement lines with running balances
        INSERT INTO STATEMENT_LINE (
            statement_id,
            entry_id,
            direction,
            amount,
            running_balance,
            posted_at
        )
        SELECT
            v_statement_id,
            entries.entry_id,
            entries.direction,
            entries.amount,
            v_opening_balance + entries.cumulative_change,
            entries.posted_at
        FROM (
            SELECT
                le.entry_id,
                le.direction,
                le.amount,
                le.posted_at,

                SUM(
                    CASE
                        WHEN le.direction = 'C' THEN le.amount
                        WHEN le.direction = 'D' THEN -le.amount
                        ELSE 0
                    END
                ) OVER (
                    ORDER BY le.posted_at, le.entry_id
                    ROWS BETWEEN UNBOUNDED PRECEDING
                    AND CURRENT ROW
                ) AS cumulative_change

            FROM LEDGER_ENTRY le
            WHERE le.account_id = p_account_id
              AND le.posted_at >= p_start_date
              AND le.posted_at < DATE_ADD(
                  p_end_date,
                  INTERVAL 1 DAY
              )
        ) AS entries
        ORDER BY entries.posted_at, entries.entry_id;
    END IF;

    COMMIT;

    -- 7. Return generated statement information
    SELECT
        statement_id,
        account_id,
        period_start,
        period_end,
        opening_balance,
        closing_balance
    FROM STATEMENT
    WHERE statement_id = v_statement_id;

    -- 8. Return individual statement lines
    SELECT
        entry_id,
        direction,
        amount,
        running_balance,
        posted_at
    FROM STATEMENT_LINE
    WHERE statement_id = v_statement_id
    ORDER BY posted_at, entry_id;

END //

DELIMITER ;
