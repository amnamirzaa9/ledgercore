-- =====================================================================
-- 102_sp_deposit_withdraw.sql             Owner: A2         UC6, UC7
-- ---------------------------------------------------------------------
--   sp_deposit(account_id, amount, key)    bank CASH -> customer
--   sp_withdraw(account_id, amount, key)   customer  -> bank CASH
-- Both move money only through A1's sp_post_entries.
-- =====================================================================
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_deposit;
DROP PROCEDURE IF EXISTS sp_withdraw;

DELIMITER $$

-- ---------------------------------------------------------------------
-- sp_deposit
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_deposit(
    IN p_account_id INT,
    IN p_amount     DECIMAL(18,2),
    IN p_key        VARCHAR(100)
)
BEGIN
    DECLARE v_bank_id INT DEFAULT NULL;
    DECLARE v_kind    VARCHAR(10) DEFAULT NULL;
    DECLARE v_status  VARCHAR(10) DEFAULT NULL;
    DECLARE v_cash    INT DEFAULT NULL;
    DECLARE v_txn_id  BIGINT;
    DECLARE v_role VARCHAR(10);
    DECLARE v_login VARCHAR(64);
    DECLARE v_dummy INT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

    SET v_role = fn_current_role();
    SET v_login = USER();

    IF v_role = 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Customers must submit a deposit request';
    ELSEIF v_role = 'ADMIN' THEN
        SET v_role = 'ADMIN';
    ELSEIF v_role IS NULL AND v_login IN ('root@localhost','root@127.0.0.1','ledger_dev@localhost') THEN
        SET v_role = NULL;
    ELSE
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid or unauthenticated session role';
    END IF;

    IF NOT COALESCE(fn_can_see_account(p_account_id), FALSE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only use your own accounts';
    END IF;
    IF p_amount IS NULL OR p_amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be more than 0';
    END IF;

    SELECT bank_id, account_kind INTO v_bank_id, v_kind
    FROM ACCOUNT WHERE account_id = p_account_id;
    IF v_bank_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account does not exist';
    END IF;
    IF v_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Deposits are only for customer accounts';
    END IF;
    SET v_cash = fn_bank_account(v_bank_id, 'CASH');
    IF v_cash IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Bank has no CASH account';
    END IF;

    START TRANSACTION;
    IF v_cash < p_account_id THEN
        SELECT account_id INTO v_dummy FROM ACCOUNT WHERE account_id = v_cash FOR UPDATE;
        SELECT bank_id, account_kind, status
          INTO v_bank_id, v_kind, v_status
        FROM ACCOUNT WHERE account_id = p_account_id FOR UPDATE;
    ELSE
        SELECT bank_id, account_kind, status
          INTO v_bank_id, v_kind, v_status
        FROM ACCOUNT WHERE account_id = p_account_id FOR UPDATE;
        SELECT account_id INTO v_dummy FROM ACCOUNT WHERE account_id = v_cash FOR UPDATE;
    END IF;
    IF v_status <> 'ACTIVE' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account is not ACTIVE: deposit blocked';
    END IF;
    CALL sp_post_entries('DEPOSIT', v_cash, p_account_id, p_amount, p_key, v_txn_id);
    COMMIT;

    SELECT v_txn_id AS txn_id;
END$$


CREATE PROCEDURE sp_withdraw(
    IN p_account_id INT,
    IN p_amount     DECIMAL(18,2),
    IN p_key        VARCHAR(100)
)
BEGIN
    DECLARE v_bank_id    INT DEFAULT NULL;
    DECLARE v_kind       VARCHAR(10) DEFAULT NULL;
    DECLARE v_status     VARCHAR(10) DEFAULT NULL;
    DECLARE v_balance    DECIMAL(18,2) DEFAULT NULL;
    DECLARE v_limit      DECIMAL(18,2) DEFAULT NULL;
    DECLARE v_today      DECIMAL(18,2) DEFAULT 0;
    DECLARE v_cash       INT DEFAULT NULL;
    DECLARE v_old_id     BIGINT DEFAULT NULL;
    DECLARE v_dummy      INT;
    DECLARE v_txn_id     BIGINT;
    DECLARE v_role       VARCHAR(10);
    DECLARE v_login      VARCHAR(64);
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

    SET v_role = fn_current_role();
    SET v_login = USER();

    IF v_role = 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Customers must submit a withdrawal request';
    ELSEIF v_role = 'ADMIN' THEN
        SET v_role = 'ADMIN';
    ELSEIF v_role IS NULL AND v_login IN ('root@localhost','root@127.0.0.1','ledger_dev@localhost') THEN
        SET v_role = NULL;
    ELSE
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid or unauthenticated session role';
    END IF;

    IF p_amount IS NULL OR p_amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be more than 0';
    END IF;
    IF p_key IS NULL OR TRIM(p_key) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Idempotency key is required';
    END IF;

    SELECT bank_id, account_kind INTO v_bank_id, v_kind
    FROM ACCOUNT WHERE account_id = p_account_id;

    IF v_bank_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account does not exist';
    END IF;
    IF v_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Withdrawals are only for customer accounts';
    END IF;

    SET v_cash = fn_bank_account(v_bank_id, 'CASH');
    IF v_cash IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Bank has no CASH account';
    END IF;

    START TRANSACTION;

    -- Lock both accounts, smaller id first (same order as sp_post_entries,
    -- so a deposit and a withdrawal at the same time cannot deadlock).
    IF v_cash < p_account_id THEN
        SELECT account_id INTO v_dummy FROM ACCOUNT WHERE account_id = v_cash FOR UPDATE;
        SELECT status, balance INTO v_status, v_balance
        FROM ACCOUNT WHERE account_id = p_account_id FOR UPDATE;
    ELSE
        SELECT status, balance INTO v_status, v_balance
        FROM ACCOUNT WHERE account_id = p_account_id FOR UPDATE;
        SELECT account_id INTO v_dummy FROM ACCOUNT WHERE account_id = v_cash FOR UPDATE;
    END IF;

    -- 1. Idempotency key first
    SELECT txn_id INTO v_old_id FROM TRANSACTIONS WHERE idempotency_key = p_key;

    IF v_old_id IS NULL THEN
        -- 2. Enough money?
        IF v_status <> 'ACTIVE' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account is not ACTIVE: withdrawal blocked';
        END IF;
        IF v_balance < p_amount THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Not enough money in the account';
        END IF;

        -- 3. Daily limit (NULL limit = no limit)
        SELECT t.daily_limit INTO v_limit
        FROM ACCOUNT a
        JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
        WHERE a.account_id = p_account_id;

        IF v_limit IS NOT NULL THEN
            SELECT COALESCE(SUM(amount), 0) INTO v_today
            FROM TRANSACTIONS
            WHERE from_account_id = p_account_id
              AND txn_type = 'WITHDRAWAL'
              AND status = 'POSTED'
              AND created_at >= CURDATE();

            IF v_today + p_amount > v_limit THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Daily withdrawal limit exceeded';
            END IF;
        END IF;
    END IF;

    -- 4. Post. If the key was already used, sp_post_entries gives back the
    --    old txn_id (same details) or raises an error (different details).
    CALL sp_post_entries('WITHDRAWAL', p_account_id, v_cash, p_amount, p_key, v_txn_id);
    COMMIT;

    SELECT v_txn_id AS txn_id;
END$$

DELIMITER ;