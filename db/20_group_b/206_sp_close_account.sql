
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_close_account;

DELIMITER //

CREATE PROCEDURE sp_close_account(
    IN p_account_id INT
)
BEGIN
    DECLARE v_status VARCHAR(20) DEFAULT NULL;
    DECLARE v_account_kind VARCHAR(20) DEFAULT NULL;
    DECLARE v_cached_balance DECIMAL(18,2) DEFAULT 0.00;
    DECLARE v_ledger_balance DECIMAL(18,2) DEFAULT 0.00;
    DECLARE v_not_found BOOLEAN DEFAULT FALSE;
    DECLARE v_role VARCHAR(10);
    DECLARE v_login VARCHAR(64);

    -- Handle missing account
    DECLARE CONTINUE HANDLER FOR NOT FOUND
        SET v_not_found = TRUE;

    -- Roll back if any SQL error occurs
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET v_role = fn_current_role();
    SET v_login = USER();

    IF v_role = 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Customers must submit an account closure request';
    ELSEIF v_role = 'ADMIN' THEN
        SET v_role = 'ADMIN';
    ELSEIF v_role IS NULL AND v_login IN ('root@localhost','root@127.0.0.1','ledger_dev@localhost') THEN
        SET v_role = NULL;
    ELSE
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid or unauthenticated session role';
    END IF;

    START TRANSACTION;

    -- 1. Lock account row
    SELECT status, account_kind, balance
    INTO v_status, v_account_kind, v_cached_balance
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

    IF v_cached_balance <> 0.00 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT =
            'Cannot close account: cached balance is not zero';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM TRANSACTIONS
        WHERE (from_account_id = p_account_id OR to_account_id = p_account_id)
          AND status = 'PENDING'
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Cannot close account: pending activity exists';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM ACCOUNT_REQUEST
        WHERE account_id = p_account_id
          AND status = 'PENDING'
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Cannot close account: pending requests exist';
    END IF;

    -- 7. Close account
    UPDATE ACCOUNT
    SET status = 'CLOSED'
    WHERE account_id = p_account_id;

    COMMIT;

END //

DELIMITER ;
