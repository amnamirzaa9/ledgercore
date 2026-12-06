
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_close_account;

DELIMITER //

CREATE PROCEDURE sp_close_account(
    IN p_account_id INT
)
BEGIN
    DECLARE v_status VARCHAR(20) DEFAULT NULL;
    DECLARE v_account_kind VARCHAR(20) DEFAULT NULL;
    DECLARE v_ledger_balance DECIMAL(18,2) DEFAULT 0.00;
    DECLARE v_not_found BOOLEAN DEFAULT FALSE;

    -- Handle missing account
    DECLARE CONTINUE HANDLER FOR NOT FOUND
        SET v_not_found = TRUE;

    -- Roll back if any SQL error occurs
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- 1. Lock account row
    SELECT status, account_kind
    INTO v_status, v_account_kind
    FROM ACCOUNT
    WHERE account_id = p_account_id
    FOR UPDATE;

    -- 2. Verify account exists
    IF v_not_found THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account does not exist';
    END IF;

    -- 3. Only customer accounts can be closed
    IF v_account_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only customer accounts can be closed';
    END IF;

    -- 4. Prevent closing an already closed account
    IF v_status = 'CLOSED' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account is already closed';
    END IF;

    -- 5. Calculate actual ledger balance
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
    INTO v_ledger_balance
    FROM LEDGER_ENTRY
    WHERE account_id = p_account_id;

    -- 6. Only close accounts with zero balance
    IF v_ledger_balance <> 0.00 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT =
            'Cannot close account: balance is not zero';
    END IF;

    -- 7. Close account
    UPDATE ACCOUNT
    SET status = 'CLOSED'
    WHERE account_id = p_account_id;

    COMMIT;

END //

DELIMITER ;
