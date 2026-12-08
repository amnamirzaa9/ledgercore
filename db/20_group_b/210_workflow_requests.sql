-- =====================================================================
-- 210_workflow_requests.sql            LedgerCore workflow upgrade
-- =====================================================================
-- Safe to run on an existing LedgerCore database; creates only new
-- request objects and replaces the named request procedures/views.
-- It does not recreate the ledger or existing tables.
USE ledgercore;

CREATE TABLE IF NOT EXISTS ACCOUNT_REQUEST (
    request_id      BIGINT       NOT NULL AUTO_INCREMENT,
    customer_id     INT          NOT NULL,
    account_id      INT          NOT NULL,
    request_type    VARCHAR(20)  NOT NULL,
    amount          DECIMAL(18,2) NULL,
    status          VARCHAR(10)  NOT NULL DEFAULT 'PENDING',
    idempotency_key VARCHAR(100) NOT NULL,
    reason          VARCHAR(255) NULL,
    reviewed_by     INT          NULL,
    cancelled_by    INT          NULL,
    cancelled_at    DATETIME     NULL,
    requested_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at     DATETIME     NULL,
    txn_id          BIGINT       NULL,
    PRIMARY KEY (request_id),
    UNIQUE KEY uq_account_request_key (idempotency_key),
    INDEX ix_account_request_status (status, requested_at),
    INDEX ix_account_request_customer (customer_id, requested_at),
    CONSTRAINT fk_request_customer FOREIGN KEY (customer_id) REFERENCES CUSTOMER (customer_id),
    CONSTRAINT fk_request_account  FOREIGN KEY (account_id)  REFERENCES ACCOUNT (account_id),
    CONSTRAINT fk_request_reviewer FOREIGN KEY (reviewed_by) REFERENCES CUSTOMER (customer_id),
    CONSTRAINT fk_request_cancelled_by FOREIGN KEY (cancelled_by) REFERENCES CUSTOMER (customer_id),
    CONSTRAINT fk_request_txn      FOREIGN KEY (txn_id)      REFERENCES TRANSACTIONS (txn_id),
    CONSTRAINT ck_request_type     CHECK (request_type IN ('DEPOSIT','WITHDRAWAL','CLOSE_ACCOUNT','UNFREEZE_ACCOUNT')),
    CONSTRAINT ck_request_status   CHECK (status IN ('PENDING','APPROVED','REJECTED','CANCELLED')),
    CONSTRAINT ck_request_amount   CHECK (amount IS NULL OR amount > 0)
) ENGINE=InnoDB;

-- Safe independent column migration for databases created by an earlier version.
SET @lc_cancelled_by_count = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'ACCOUNT_REQUEST'
      AND COLUMN_NAME = 'cancelled_by'
);
SET @lc_cancelled_by_sql = IF(
    @lc_cancelled_by_count = 0,
    'ALTER TABLE ACCOUNT_REQUEST ADD COLUMN cancelled_by INT NULL',
    'SELECT 1'
);
PREPARE lc_cancelled_by_stmt FROM @lc_cancelled_by_sql;
EXECUTE lc_cancelled_by_stmt;
DEALLOCATE PREPARE lc_cancelled_by_stmt;

SET @lc_cancelled_at_count = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'ACCOUNT_REQUEST'
      AND COLUMN_NAME = 'cancelled_at'
);
SET @lc_cancelled_at_sql = IF(
    @lc_cancelled_at_count = 0,
    'ALTER TABLE ACCOUNT_REQUEST ADD COLUMN cancelled_at DATETIME NULL',
    'SELECT 1'
);
PREPARE lc_cancelled_at_stmt FROM @lc_cancelled_at_sql;
EXECUTE lc_cancelled_at_stmt;
DEALLOCATE PREPARE lc_cancelled_at_stmt;

SET @lc_cancelled_fk_count = (
    SELECT COUNT(*)
    FROM information_schema.KEY_COLUMN_USAGE
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'ACCOUNT_REQUEST'
      AND COLUMN_NAME = 'cancelled_by'
      AND REFERENCED_TABLE_SCHEMA = DATABASE()
      AND REFERENCED_TABLE_NAME = 'CUSTOMER'
      AND REFERENCED_COLUMN_NAME = 'customer_id'
);
SET @lc_cancelled_fk_sql = IF(
    @lc_cancelled_fk_count = 0,
    'ALTER TABLE ACCOUNT_REQUEST ADD CONSTRAINT fk_request_cancelled_by FOREIGN KEY (cancelled_by) REFERENCES CUSTOMER (customer_id)',
    'SELECT 1'
);
PREPARE lc_cancelled_fk_stmt FROM @lc_cancelled_fk_sql;
EXECUTE lc_cancelled_fk_stmt;
DEALLOCATE PREPARE lc_cancelled_fk_stmt;

CREATE OR REPLACE VIEW v_my_account_requests AS
SELECT r.request_id, r.customer_id, r.account_id, r.request_type, r.amount,
       r.status, r.reason, r.requested_at, r.reviewed_at, r.txn_id,
       r.cancelled_by, r.cancelled_at,
       a.account_number, c.full_name AS customer_name
FROM ACCOUNT_REQUEST r
JOIN ACCOUNT a ON a.account_id = r.account_id
JOIN CUSTOMER c ON c.customer_id = r.customer_id
WHERE r.customer_id = fn_current_customer()
   OR (fn_current_role() <=> 'ADMIN');

DROP PROCEDURE IF EXISTS sp_submit_deposit_request;
DROP PROCEDURE IF EXISTS sp_submit_withdrawal_request;
DROP PROCEDURE IF EXISTS sp_request_account_closure;
DROP PROCEDURE IF EXISTS sp_request_account_unfreeze;
DROP PROCEDURE IF EXISTS sp_cancel_account_request;
DROP PROCEDURE IF EXISTS sp_review_account_request;

DELIMITER $$

CREATE PROCEDURE sp_submit_deposit_request(
    IN p_account_id INT,
    IN p_amount DECIMAL(18,2),
    IN p_key VARCHAR(100)
)
BEGIN
    DECLARE v_owner INT;
    DECLARE v_status VARCHAR(10);
    DECLARE v_kind VARCHAR(10);
    DECLARE v_customer_id INT;
    DECLARE EXIT HANDLER FOR 1062
    BEGIN
        ROLLBACK;
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This request idempotency key was already used';
    END;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
    IF NOT (fn_current_role() <=> 'CUSTOMER') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only customers can submit cash requests';
    END IF;
    SET v_customer_id = fn_current_customer();
    IF v_customer_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Authenticated customer session is required';
    END IF;
    IF p_amount IS NULL OR p_amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be more than 0';
    END IF;
    IF p_amount > 1000000000 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount is too large: the most per transaction is PKR 1,000,000,000.00';
    END IF;
    IF p_key IS NULL OR TRIM(p_key) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Idempotency key is required';
    END IF;
    START TRANSACTION;
    SELECT customer_id, status, account_kind INTO v_owner, v_status, v_kind
    FROM ACCOUNT WHERE account_id = p_account_id FOR UPDATE;
    IF v_owner IS NULL OR NOT COALESCE(fn_can_see_account(p_account_id), FALSE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only use your own accounts';
    END IF;
    IF v_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Deposits are only for customer accounts';
    END IF;
    IF v_status <> 'ACTIVE' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account is not ACTIVE: deposit request blocked';
    END IF;
    INSERT INTO ACCOUNT_REQUEST
        (customer_id, account_id, request_type, amount, status, idempotency_key)
    VALUES
        (v_customer_id, p_account_id, 'DEPOSIT', p_amount, 'PENDING', p_key);
    COMMIT;
    SELECT LAST_INSERT_ID() AS request_id, 'PENDING' AS status;
END$$

CREATE PROCEDURE sp_submit_withdrawal_request(
    IN p_account_id INT,
    IN p_amount DECIMAL(18,2),
    IN p_key VARCHAR(100)
)
BEGIN
    DECLARE v_owner INT;
    DECLARE v_status VARCHAR(10);
    DECLARE v_kind VARCHAR(10);
    DECLARE v_customer_id INT;
    DECLARE EXIT HANDLER FOR 1062
    BEGIN
        ROLLBACK;
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This request idempotency key was already used';
    END;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
    IF NOT (fn_current_role() <=> 'CUSTOMER') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only customers can submit cash requests';
    END IF;
    SET v_customer_id = fn_current_customer();
    IF v_customer_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Authenticated customer session is required';
    END IF;
    IF p_amount IS NULL OR p_amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be more than 0';
    END IF;
    IF p_amount > 1000000000 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount is too large: the most per transaction is PKR 1,000,000,000.00';
    END IF;
    IF p_key IS NULL OR TRIM(p_key) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Idempotency key is required';
    END IF;
    START TRANSACTION;
    SELECT customer_id, status, account_kind
      INTO v_owner, v_status, v_kind
    FROM ACCOUNT WHERE account_id = p_account_id FOR UPDATE;
    IF v_owner IS NULL OR NOT COALESCE(fn_can_see_account(p_account_id), FALSE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only use your own accounts';
    END IF;
    IF v_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Withdrawals are only for customer accounts';
    END IF;
    IF v_status <> 'ACTIVE' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account is not ACTIVE: withdrawal request blocked';
    END IF;
    INSERT INTO ACCOUNT_REQUEST
        (customer_id, account_id, request_type, amount, status, idempotency_key)
    VALUES
        (v_customer_id, p_account_id, 'WITHDRAWAL', p_amount, 'PENDING', p_key);
    COMMIT;
    SELECT LAST_INSERT_ID() AS request_id, 'PENDING' AS status;
END$$

CREATE PROCEDURE sp_request_account_closure(
    IN p_account_id INT,
    IN p_key VARCHAR(100)
)
BEGIN
    DECLARE v_owner INT;
    DECLARE v_status VARCHAR(10);
    DECLARE v_kind VARCHAR(10);
    DECLARE v_ledger_balance DECIMAL(18,2);
    DECLARE v_cached_balance DECIMAL(18,2);
    DECLARE v_customer_id INT;
    DECLARE EXIT HANDLER FOR 1062
    BEGIN
        ROLLBACK;
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This request idempotency key was already used';
    END;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
    IF NOT (fn_current_role() <=> 'CUSTOMER') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only customers can submit closure requests';
    END IF;
    SET v_customer_id = fn_current_customer();
    IF v_customer_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Authenticated customer session is required';
    END IF;
    START TRANSACTION;
    SELECT customer_id, status, account_kind, balance
      INTO v_owner, v_status, v_kind, v_cached_balance
    FROM ACCOUNT WHERE account_id = p_account_id FOR UPDATE;
    IF v_kind IS NULL OR v_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only customer accounts can be closed';
    END IF;
    IF v_owner IS NULL OR NOT COALESCE(fn_can_see_account(p_account_id), FALSE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only request closure of your own account';
    END IF;
    IF v_status = 'CLOSED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account is already closed';
    END IF;
    SELECT COALESCE(SUM(IF(direction='C', amount, -amount)), 0)
      INTO v_ledger_balance FROM LEDGER_ENTRY WHERE account_id = p_account_id;
    IF v_ledger_balance <> 0 OR v_cached_balance <> 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot close account: balance is not zero';
    END IF;
    IF EXISTS (
        SELECT 1 FROM TRANSACTIONS
        WHERE (from_account_id=p_account_id OR to_account_id=p_account_id)
          AND status = 'PENDING'
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot close account: pending activity exists';
    END IF;
    IF EXISTS (
        SELECT 1 FROM ACCOUNT_REQUEST
        WHERE account_id=p_account_id
          AND status='PENDING'
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot close account: pending requests exist';
    END IF;
    IF p_key IS NULL OR TRIM(p_key) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Idempotency key is required';
    END IF;
    INSERT INTO ACCOUNT_REQUEST
        (customer_id, account_id, request_type, status, idempotency_key)
    VALUES
        (v_customer_id, p_account_id, 'CLOSE_ACCOUNT', 'PENDING', p_key);
    COMMIT;
    SELECT LAST_INSERT_ID() AS request_id, 'PENDING' AS status;
END$$

CREATE PROCEDURE sp_request_account_unfreeze(
    IN p_account_id INT,
    IN p_key VARCHAR(100)
)
BEGIN
    DECLARE v_owner INT;
    DECLARE v_status VARCHAR(10);
    DECLARE v_kind VARCHAR(10);
    DECLARE v_customer_id INT;
    DECLARE EXIT HANDLER FOR 1062
    BEGIN
        ROLLBACK;
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This request idempotency key was already used';
    END;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
    IF NOT (fn_current_role() <=> 'CUSTOMER') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only customers can submit unfreeze requests';
    END IF;
    SET v_customer_id = fn_current_customer();
    IF v_customer_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Authenticated customer session is required';
    END IF;
    START TRANSACTION;
    SELECT customer_id, status, account_kind INTO v_owner, v_status, v_kind
    FROM ACCOUNT WHERE account_id = p_account_id FOR UPDATE;
    IF v_kind IS NULL OR v_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only customer accounts can be unfrozen';
    END IF;
    IF v_owner IS NULL OR NOT COALESCE(fn_can_see_account(p_account_id), FALSE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only request unfreezing of your own account';
    END IF;
    IF v_status <> 'FROZEN' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only FROZEN accounts can be requested for unfreezing';
    END IF;
    IF p_key IS NULL OR TRIM(p_key) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Idempotency key is required';
    END IF;
    INSERT INTO ACCOUNT_REQUEST
        (customer_id, account_id, request_type, status, idempotency_key)
    VALUES
        (v_customer_id, p_account_id, 'UNFREEZE_ACCOUNT', 'PENDING', p_key);
    COMMIT;
    SELECT LAST_INSERT_ID() AS request_id, 'PENDING' AS status;
END$$

CREATE PROCEDURE sp_cancel_account_request(
    IN p_request_id BIGINT
)
BEGIN
    DECLARE v_customer INT;
    DECLARE v_status VARCHAR(10);
    DECLARE v_customer_id INT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
    IF NOT (fn_current_role() <=> 'CUSTOMER') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only customers can cancel their own requests';
    END IF;
    SET v_customer_id = fn_current_customer();
    IF v_customer_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Authenticated customer session is required';
    END IF;
    START TRANSACTION;
    SELECT customer_id, status INTO v_customer, v_status
    FROM ACCOUNT_REQUEST WHERE request_id = p_request_id FOR UPDATE;
    IF v_customer IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Request does not exist';
    END IF;
    IF v_customer IS NULL OR NOT (v_customer <=> v_customer_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only cancel your own requests';
    END IF;
    IF v_status <> 'PENDING' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only PENDING requests can be cancelled';
    END IF;
    UPDATE ACCOUNT_REQUEST
    SET status='CANCELLED',
        cancelled_by=v_customer_id,
        cancelled_at=NOW()
    WHERE request_id=p_request_id;
    COMMIT;
END$$

CREATE PROCEDURE sp_review_account_request(
    IN p_request_id BIGINT,
    IN p_action VARCHAR(10),
    IN p_reason VARCHAR(255)
)
main_block: BEGIN
    DECLARE v_customer INT;
    DECLARE v_account INT;
    DECLARE v_type VARCHAR(20);
    DECLARE v_amount DECIMAL(18,2);
    DECLARE v_status VARCHAR(10);
    DECLARE v_account_status VARCHAR(10);
    DECLARE v_kind VARCHAR(10);
    DECLARE v_cash_status VARCHAR(10);
    DECLARE v_cash_kind VARCHAR(10);
    DECLARE v_cash_bank_id INT;
    DECLARE v_request_owner INT;
    DECLARE v_balance DECIMAL(18,2);
    DECLARE v_bank_id INT;
    DECLARE v_cash_id INT;
    DECLARE v_limit DECIMAL(18,2);
    DECLARE v_today DECIMAL(18,2) DEFAULT 0;
    DECLARE v_ledger_balance DECIMAL(18,2);
    DECLARE v_action VARCHAR(10);
    DECLARE v_reviewer INT;
    DECLARE v_txn_id BIGINT DEFAULT NULL;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

    IF NOT (fn_current_role() <=> 'ADMIN') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Admin approval is required';
    END IF;
    SET v_reviewer = fn_current_customer();
    IF v_reviewer IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Authenticated admin session is required';
    END IF;
    SET v_action = UPPER(TRIM(p_action));
    IF v_action IS NULL OR v_action NOT IN ('APPROVE','REJECT') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Action must be APPROVE or REJECT';
    END IF;
    IF v_action = 'REJECT' AND (p_reason IS NULL OR TRIM(p_reason)='') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A rejection reason is required';
    END IF;
    START TRANSACTION;
    SELECT customer_id, account_id, request_type, amount, status
      INTO v_customer, v_account, v_type, v_amount, v_status
    FROM ACCOUNT_REQUEST WHERE request_id=p_request_id FOR UPDATE;
    IF v_customer IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Request does not exist';
    END IF;
    IF v_status <> 'PENDING' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Request is no longer PENDING';
    END IF;
    SELECT customer_id INTO v_request_owner
    FROM ACCOUNT
    WHERE account_id=v_account;
    IF v_request_owner IS NULL OR NOT (v_request_owner <=> v_customer) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Request account ownership is invalid';
    END IF;
    IF v_customer IS NULL OR (v_reviewer <=> v_customer) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'An administrator cannot approve or reject their own request';
    END IF;

    IF v_action = 'REJECT' THEN
        UPDATE ACCOUNT_REQUEST
        SET status='REJECTED', reason=p_reason, reviewed_by=v_reviewer, reviewed_at=NOW()
        WHERE request_id=p_request_id;
        SET v_txn_id=NULL;
        COMMIT;
        SELECT p_request_id AS request_id, 'REJECTED' AS status, NULL AS txn_id;
        LEAVE main_block;
    END IF;

    IF v_type IN ('DEPOSIT','WITHDRAWAL') THEN
        SELECT bank_id, account_kind
          INTO v_bank_id, v_kind
        FROM ACCOUNT WHERE account_id=v_account;
        SET v_cash_id=fn_bank_account(v_bank_id,'CASH');
        IF v_cash_id IS NULL THEN
            UPDATE ACCOUNT_REQUEST
            SET status='REJECTED',
                reason='Bank has no CASH account',
                reviewed_by=v_reviewer,
                reviewed_at=NOW()
            WHERE request_id=p_request_id;
            SET v_txn_id=NULL;
            COMMIT;
            SELECT p_request_id AS request_id, 'REJECTED' AS status, NULL AS txn_id;
            LEAVE main_block;
        END IF;

        IF v_cash_id < v_account THEN
            SELECT status, account_kind, bank_id
              INTO v_cash_status, v_cash_kind, v_cash_bank_id
            FROM ACCOUNT WHERE account_id=v_cash_id FOR UPDATE;
            SELECT status, account_kind, balance
              INTO v_account_status, v_kind, v_balance
            FROM ACCOUNT WHERE account_id=v_account FOR UPDATE;
        ELSE
            SELECT status, account_kind, balance
              INTO v_account_status, v_kind, v_balance
            FROM ACCOUNT WHERE account_id=v_account FOR UPDATE;
            SELECT status, account_kind, bank_id
              INTO v_cash_status, v_cash_kind, v_cash_bank_id
            FROM ACCOUNT WHERE account_id=v_cash_id FOR UPDATE;
        END IF;
        IF v_account_status IS NULL THEN
            UPDATE ACCOUNT_REQUEST
            SET status='REJECTED', reason='Account does not exist',
                reviewed_by=v_reviewer, reviewed_at=NOW()
            WHERE request_id=p_request_id;
            SET v_txn_id=NULL;
            COMMIT;
            SELECT p_request_id AS request_id, 'REJECTED' AS status, NULL AS txn_id;
            LEAVE main_block;
        END IF;
        IF v_cash_status IS NULL
           OR v_cash_kind <> 'CASH'
           OR NOT (v_cash_bank_id <=> v_bank_id)
           OR v_cash_status <> 'ACTIVE' THEN
            UPDATE ACCOUNT_REQUEST
            SET status='REJECTED',
                reason='Invalid or inactive CASH account',
                reviewed_by=v_reviewer,
                reviewed_at=NOW()
            WHERE request_id=p_request_id;
            SET v_txn_id=NULL;
            COMMIT;
            SELECT p_request_id AS request_id, 'REJECTED' AS status, NULL AS txn_id;
            LEAVE main_block;
        END IF;
        IF v_kind <> 'CUSTOMER' THEN
            UPDATE ACCOUNT_REQUEST
            SET status='REJECTED', reason='Cash requests are only for customer accounts',
                reviewed_by=v_reviewer, reviewed_at=NOW()
            WHERE request_id=p_request_id;
            SET v_txn_id=NULL;
            COMMIT;
            SELECT p_request_id AS request_id, 'REJECTED' AS status, NULL AS txn_id;
            LEAVE main_block;
        END IF;
        IF v_account_status <> 'ACTIVE' THEN
            UPDATE ACCOUNT_REQUEST
            SET status='REJECTED', reason=CONCAT('Account is ', v_account_status),
                reviewed_by=v_reviewer, reviewed_at=NOW()
            WHERE request_id=p_request_id;
            SET v_txn_id=NULL;
            COMMIT;
            SELECT p_request_id AS request_id, 'REJECTED' AS status, NULL AS txn_id;
            LEAVE main_block;
        END IF;
        IF v_type='WITHDRAWAL' THEN
            IF v_balance < v_amount THEN
                UPDATE ACCOUNT_REQUEST
                SET status='REJECTED', reason='Insufficient funds at approval',
                    reviewed_by=v_reviewer, reviewed_at=NOW()
                WHERE request_id=p_request_id;
                SET v_txn_id=NULL;
                COMMIT;
                SELECT p_request_id AS request_id, 'REJECTED' AS status, NULL AS txn_id;
                LEAVE main_block;
            END IF;
            SELECT t.daily_limit INTO v_limit
            FROM ACCOUNT a JOIN ACCOUNT_TYPE t ON t.account_type_id=a.account_type_id
            WHERE a.account_id=v_account;
            IF v_limit IS NOT NULL THEN
                SELECT COALESCE(SUM(amount),0) INTO v_today
                FROM TRANSACTIONS
                WHERE from_account_id=v_account
                  AND txn_type='WITHDRAWAL'
                  AND status='POSTED'
                  AND created_at>=CURDATE();
                IF v_today+v_amount>v_limit THEN
                    UPDATE ACCOUNT_REQUEST
                    SET status='REJECTED', reason='Daily withdrawal limit exceeded',
                        reviewed_by=v_reviewer, reviewed_at=NOW()
                    WHERE request_id=p_request_id;
                    SET v_txn_id=NULL;
                    COMMIT;
                    SELECT p_request_id AS request_id, 'REJECTED' AS status, NULL AS txn_id;
                    LEAVE main_block;
                END IF;
            END IF;
            CALL sp_post_entries('WITHDRAWAL',v_account,v_cash_id,v_amount,
                                 CONCAT('REQ-W-',p_request_id),v_txn_id);
        ELSE
            CALL sp_post_entries('DEPOSIT',v_cash_id,v_account,v_amount,
                                 CONCAT('REQ-D-',p_request_id),v_txn_id);
        END IF;
    ELSEIF v_type='CLOSE_ACCOUNT' THEN
        SELECT status, account_kind, balance INTO v_account_status, v_kind, v_balance
        FROM ACCOUNT WHERE account_id=v_account FOR UPDATE;
        IF v_kind IS NULL OR v_kind <> 'CUSTOMER' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Closure is only allowed for customer accounts';
        END IF;
        IF v_account_status='CLOSED' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account is already closed';
        END IF;
        SELECT COALESCE(SUM(IF(direction='C',amount,-amount)),0)
          INTO v_ledger_balance FROM LEDGER_ENTRY WHERE account_id=v_account;
        IF v_ledger_balance<>0 OR v_balance<>0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot close account: balance is not zero';
        END IF;
        IF EXISTS (
            SELECT 1 FROM TRANSACTIONS
            WHERE (from_account_id=v_account OR to_account_id=v_account)
              AND status = 'PENDING'
        ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot close account: pending activity exists';
        END IF;
        IF EXISTS (
            SELECT 1 FROM ACCOUNT_REQUEST
            WHERE account_id=v_account
              AND status='PENDING'
              AND request_id<>p_request_id
        ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot close account: pending requests exist';
        END IF;
        UPDATE ACCOUNT SET status='CLOSED' WHERE account_id=v_account;
        SET v_txn_id=NULL;
    ELSEIF v_type='UNFREEZE_ACCOUNT' THEN
        SELECT status, account_kind INTO v_account_status, v_kind
        FROM ACCOUNT WHERE account_id=v_account FOR UPDATE;
        IF v_kind IS NULL OR v_kind <> 'CUSTOMER' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Unfreezing is only allowed for customer accounts';
        END IF;
        IF v_account_status<> 'FROZEN' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account is not FROZEN';
        END IF;
        UPDATE ACCOUNT SET status='ACTIVE' WHERE account_id=v_account;
        SET v_txn_id=NULL;
    ELSE
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Unknown request type';
    END IF;

    UPDATE ACCOUNT_REQUEST
    SET status='APPROVED', reviewed_by=v_reviewer, reviewed_at=NOW(), txn_id=v_txn_id
    WHERE request_id=p_request_id;
    COMMIT;
    SELECT p_request_id AS request_id, 'APPROVED' AS status, v_txn_id AS txn_id;
END main_block$$

DELIMITER ;
