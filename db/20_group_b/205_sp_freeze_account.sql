USE ledgercore;

DROP PROCEDURE IF EXISTS sp_freeze_account;

DELIMITER //

CREATE PROCEDURE sp_freeze_account(
    IN p_account_id INT
)
BEGIN
    DECLARE v_status VARCHAR(20);
    DECLARE v_account_kind VARCHAR(20);
    DECLARE v_role VARCHAR(10);
    DECLARE v_login VARCHAR(64);
    DECLARE v_owner INT;
    DECLARE v_not_found BOOLEAN DEFAULT FALSE;
    DECLARE v_customer_id INT;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_not_found = TRUE;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

    SET v_role = fn_current_role();
    SET v_login = USER();

    IF v_role = 'CUSTOMER' THEN
        SET v_customer_id = fn_current_customer();
        IF v_customer_id IS NULL THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Authenticated customer session is required';
        END IF;
        IF NOT COALESCE(fn_can_see_account(p_account_id), FALSE) THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'You can only freeze your own account';
        END IF;
    ELSEIF v_role = 'ADMIN' THEN
        SET v_owner = NULL;
    ELSEIF v_role IS NULL AND v_login IN ('root@localhost','root@127.0.0.1','ledger_dev@localhost') THEN
        SET v_owner = NULL;
    ELSE
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid or unauthenticated session role';
    END IF;

    START TRANSACTION;

    SELECT status, account_kind
    INTO v_status, v_account_kind
    FROM ACCOUNT
    WHERE account_id = p_account_id
    FOR UPDATE;

    IF v_not_found THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account does not exist';
    END IF;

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
    COMMIT;

END //

DELIMITER ;