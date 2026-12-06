USE ledgercore;

DROP PROCEDURE IF EXISTS sp_freeze_account;

DELIMITER //

CREATE PROCEDURE sp_freeze_account(
    IN p_account_id INT
)
BEGIN
    DECLARE v_status VARCHAR(20);
    DECLARE v_account_count INT DEFAULT 0;
    DECLARE v_account_kind VARCHAR(20);

    -- Check whether the account exists
    SELECT COUNT(*)
    INTO v_account_count
    FROM ACCOUNT
    WHERE account_id = p_account_id;

    IF v_account_count = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account does not exist';
    END IF;

    -- Retrieve status and account kind
    SELECT status, account_kind
    INTO v_status, v_account_kind
    FROM ACCOUNT
    WHERE account_id = p_account_id;

    -- Only customer accounts can be frozen
    IF v_account_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only customer accounts can be frozen';
    END IF;

    -- Only active accounts can be frozen
    IF v_status = 'FROZEN' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account is already frozen';

    ELSEIF v_status = 'CLOSED' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Cannot freeze a closed account';

    ELSE
        UPDATE ACCOUNT
        SET status = 'FROZEN'
        WHERE account_id = p_account_id;
    END IF;

END //

DELIMITER ;