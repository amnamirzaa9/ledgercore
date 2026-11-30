USE ledgercore;

DROP PROCEDURE IF EXISTS sp_close_account;

DELIMITER //

CREATE PROCEDURE sp_close_account(
    IN p_account_id INT
)
BEGIN
    DECLARE v_status VARCHAR(20);
    DECLARE v_account_count INT DEFAULT 0;
    DECLARE v_ledger_balance DECIMAL(18,2) DEFAULT 0.00;

    -- Check whether the account exists
    SELECT COUNT(*)
    INTO v_account_count
    FROM ACCOUNT
    WHERE account_id = p_account_id;

    IF v_account_count = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account does not exist';
    END IF;

    -- Retrieve the current account status
    SELECT status
    INTO v_status
    FROM ACCOUNT
    WHERE account_id = p_account_id;

    -- Prevent closing an already closed account
    IF v_status = 'CLOSED' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account is already closed';
    END IF;

    -- Calculate the actual balance from ledger entries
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

    -- Close only if the ledger balance is zero
    IF v_ledger_balance <> 0.00 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Cannot close account: balance is not zero';
    END IF;

    UPDATE ACCOUNT
    SET status = 'CLOSED'
    WHERE account_id = p_account_id;

END //

DELIMITER ;