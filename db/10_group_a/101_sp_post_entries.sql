-- =====================================================================
-- 101_sp_post_entries.sql                 Owner: A1         Use case: Core
-- ---------------------------------------------------------------------
--   fn_bank_account  finds a bank's own CASH or CLEARING account
--   sp_post_entries  saves ONE transaction and its debit/credit lines
--
-- Every money movement in LedgerCore goes through sp_post_entries.
-- It is the only code that writes to TRANSACTIONS, LEDGER_ENTRY and
-- ACCOUNT.balance, so the money rules live in one place.
-- =====================================================================
USE ledgercore;

DROP FUNCTION  IF EXISTS fn_bank_account;
DROP PROCEDURE IF EXISTS sp_post_entries;

DELIMITER $$

-- ---------------------------------------------------------------------
-- fn_bank_account(bank_id, kind)
--   kind = 'CASH' or 'CLEARING'
--   Returns the account_id of that bank's own account, or NULL if the
--   bank has none. (B1's starting data makes one of each per bank.)
--
--   Example: SELECT fn_bank_account(1, 'CASH');
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_bank_account(p_bank_id INT, p_kind VARCHAR(10))
RETURNS INT
READS SQL DATA
BEGIN
    DECLARE v_account_id INT DEFAULT NULL;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_account_id = NULL;

    SELECT account_id INTO v_account_id
    FROM ACCOUNT
    WHERE bank_id = p_bank_id
      AND account_kind = p_kind
    ORDER BY account_id
    LIMIT 1;

    RETURN v_account_id;
END$$


-- ---------------------------------------------------------------------
-- sp_post_entries(type, from, to, amount, key, OUT txn_id)
--
--   Debits the FROM account and credits the TO account by the same
--   amount: one row in TRANSACTIONS + two rows in LEDGER_ENTRY.
--   Balance = credits - debits, so FROM goes down and TO goes up.
--
--   Call it between START TRANSACTION and COMMIT. It does not commit
--   by itself, so your own checks and the posting are saved together
--   or not at all. On any error it does ROLLBACK and raises the error.
--
--   It also:
--     - locks both accounts (smaller id first)
--     - blocks posting if either account is FROZEN or CLOSED
--     - stops a CUSTOMER account from going below 0
--       (the bank's own CASH and CLEARING accounts may go below 0)
--     - sets the status: INTER_TRANSFER -> PENDING, everything else -> POSTED
--     - same key again with the same details -> gives back the old
--       txn_id and posts nothing (safe retry)
--     - same key with different details -> error
--
--   Examples (A2):
--     START TRANSACTION;
--     CALL sp_post_entries('DEPOSIT',    v_cash_id,    p_account_id, p_amount, p_key, v_txn_id);
--     COMMIT;
--     ...
--     CALL sp_post_entries('WITHDRAWAL', p_account_id, v_cash_id,    p_amount, p_key, v_txn_id);
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_post_entries(
    IN  p_txn_type        VARCHAR(20),
    IN  p_from_account_id INT,
    IN  p_to_account_id   INT,
    IN  p_amount          DECIMAL(18,2),
    IN  p_idempotency_key VARCHAR(100),
    OUT p_txn_id          BIGINT
)
main_block: BEGIN
    DECLARE v_now          DATETIME;
    DECLARE v_status       VARCHAR(10);
    DECLARE v_msg          VARCHAR(128);
    DECLARE v_no_row       BOOLEAN       DEFAULT FALSE;

    DECLARE v_from_status  VARCHAR(10)   DEFAULT NULL;
    DECLARE v_from_kind    VARCHAR(10)   DEFAULT NULL;
    DECLARE v_from_balance DECIMAL(18,2) DEFAULT NULL;
    DECLARE v_to_status    VARCHAR(10)   DEFAULT NULL;

    DECLARE v_old_id       BIGINT        DEFAULT NULL;
    DECLARE v_old_type     VARCHAR(20);
    DECLARE v_old_from     INT;
    DECLARE v_old_to       INT;
    DECLARE v_old_amount   DECIMAL(18,2);

    DECLARE v_total_debit  DECIMAL(18,2);
    DECLARE v_total_credit DECIMAL(18,2);
    DECLARE v_line_count   INT;

    -- A SELECT ... INTO that finds no row just leaves the variable NULL.
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_no_row = TRUE;

    -- Any error: undo the whole transaction, then pass the error on.
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET p_txn_id   = NULL;
    SET p_txn_type = UPPER(TRIM(p_txn_type));
    SET v_now      = NOW();

    -- 1. Check the inputs ----------------------------------------------
    IF p_txn_type IS NULL OR p_txn_type NOT IN
       ('DEPOSIT', 'WITHDRAWAL', 'INTRA_TRANSFER', 'INTER_TRANSFER', 'SETTLEMENT', 'REVERSAL') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Unknown transaction type';
    END IF;

    IF p_amount IS NULL OR p_amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be more than 0';
    END IF;

    -- QA DB-02: one upper limit for every money movement, so a huge
    -- amount gets a clear message instead of MySQL error 1264.
    IF p_amount > 1000000000 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount is too large: the most per transaction is PKR 1,000,000,000.00';
    END IF;

    IF p_from_account_id IS NULL OR p_to_account_id IS NULL
       OR p_from_account_id = p_to_account_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'From and to must be two different accounts';
    END IF;

    IF p_idempotency_key IS NULL OR TRIM(p_idempotency_key) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Idempotency key is required';
    END IF;

    -- 2. Safe retry: was this key used before? ---------------------------
    SELECT txn_id, txn_type, from_account_id, to_account_id, amount
      INTO v_old_id, v_old_type, v_old_from, v_old_to, v_old_amount
    FROM TRANSACTIONS
    WHERE idempotency_key = p_idempotency_key;

    IF v_old_id IS NOT NULL THEN
        IF v_old_type = p_txn_type
           AND v_old_from = p_from_account_id
           AND v_old_to = p_to_account_id
           AND v_old_amount = p_amount THEN
            SET p_txn_id = v_old_id;          -- already done: give back the old id
            LEAVE main_block;
        END IF;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'This idempotency key was already used for a different transaction';
    END IF;

    -- 3. Lock both accounts, smaller id first ----------------------------
    --    Everyone locks in the same order, so two transactions never end
    --    up waiting for each other (no deadlock).
    IF p_from_account_id < p_to_account_id THEN
        SELECT status, account_kind, balance
          INTO v_from_status, v_from_kind, v_from_balance
        FROM ACCOUNT WHERE account_id = p_from_account_id
        FOR UPDATE;

        SELECT status INTO v_to_status
        FROM ACCOUNT WHERE account_id = p_to_account_id
        FOR UPDATE;
    ELSE
        SELECT status INTO v_to_status
        FROM ACCOUNT WHERE account_id = p_to_account_id
        FOR UPDATE;

        SELECT status, account_kind, balance
          INTO v_from_status, v_from_kind, v_from_balance
        FROM ACCOUNT WHERE account_id = p_from_account_id
        FOR UPDATE;
    END IF;

    -- 4. Check the accounts ----------------------------------------------
    IF v_from_status IS NULL THEN
        SET v_msg = CONCAT('Account ', p_from_account_id, ' does not exist');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
    END IF;

    IF v_to_status IS NULL THEN
        SET v_msg = CONCAT('Account ', p_to_account_id, ' does not exist');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
    END IF;

    IF v_from_status <> 'ACTIVE' THEN
        SET v_msg = CONCAT('Account ', p_from_account_id, ' is ', v_from_status, ': posting blocked');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
    END IF;

    IF v_to_status <> 'ACTIVE' THEN
        SET v_msg = CONCAT('Account ', p_to_account_id, ' is ', v_to_status, ': posting blocked');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
    END IF;

    IF v_from_kind = 'CUSTOMER' AND v_from_balance < p_amount THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Not enough money in the account';
    END IF;

    -- 5. Save the transaction --------------------------------------------
    SET v_status = IF(p_txn_type = 'INTER_TRANSFER', 'PENDING', 'POSTED');

    INSERT INTO TRANSACTIONS
        (from_account_id, to_account_id, txn_type, amount, status, idempotency_key, created_at)
    VALUES
        (p_from_account_id, p_to_account_id, p_txn_type, p_amount, v_status, p_idempotency_key, v_now);

    SET p_txn_id = LAST_INSERT_ID();

    -- 6. Save the two ledger lines: debit FROM, credit TO ----------------
    INSERT INTO LEDGER_ENTRY (txn_id, account_id, direction, amount, posted_at)
    VALUES (p_txn_id, p_from_account_id, 'D', p_amount, v_now),
           (p_txn_id, p_to_account_id,   'C', p_amount, v_now);

    -- 7. Debits must equal credits, else ROLLBACK -------------------------
    SELECT COALESCE(SUM(CASE WHEN direction = 'D' THEN amount END), 0),
           COALESCE(SUM(CASE WHEN direction = 'C' THEN amount END), 0),
           COUNT(*)
      INTO v_total_debit, v_total_credit, v_line_count
    FROM LEDGER_ENTRY
    WHERE txn_id = p_txn_id;

    IF v_line_count < 2 OR v_total_debit <> v_total_credit THEN
        ROLLBACK;
        SET p_txn_id = NULL;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Debits do not equal credits: transaction rolled back';
    END IF;

    -- 8. Update the saved balance column (balance = credits - debits) ----
    UPDATE ACCOUNT SET balance = balance - p_amount WHERE account_id = p_from_account_id;
    UPDATE ACCOUNT SET balance = balance + p_amount WHERE account_id = p_to_account_id;
END main_block$$

DELIMITER ;
