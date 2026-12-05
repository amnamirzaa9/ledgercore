-- =====================================================================
-- 103_sp_transfer_intra.sql              Owner: A1     Use cases: UC8, UC12
-- ---------------------------------------------------------------------
-- sp_transfer_intra(from_id, to_id, amount, key)
--
--   Moves money between two CUSTOMER accounts in the SAME bank.
--   (Different banks: use A2's sp_transfer_inter.)
--
--   Steps:
--     0. security (UC18): only the owner (or an admin) may send from p_from_id
--     1. lock both accounts with SELECT ... FOR UPDATE, smaller id first
--     2. same idempotency_key seen before -> return the old result, move nothing
--     3. check both accounts and that the sender has enough money
--     4. move it with sp_post_entries (1 transaction + 2 ledger lines)
--
--   Returns one row:  txn_id | status | result
--     result = 'DONE'      the money was moved now
--     result = 'REPLAYED'  this key was already done; nothing moved again
--
--   Has its own START TRANSACTION / COMMIT, so call it on its own,
--   not inside another open transaction.
--
--   Example: CALL sp_transfer_intra(5, 8, 2000.00, 'app-req-000123');
-- =====================================================================
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_transfer_intra;

DELIMITER $$

CREATE PROCEDURE sp_transfer_intra(
    IN p_from_id INT,
    IN p_to_id   INT,
    IN p_amount  DECIMAL(18,2),
    IN p_key     VARCHAR(100)
)
main_block: BEGIN
    DECLARE v_txn_id       BIGINT        DEFAULT NULL;
    DECLARE v_no_row       BOOLEAN       DEFAULT FALSE;
    DECLARE v_msg          VARCHAR(128);

    DECLARE v_from_bank    INT           DEFAULT NULL;
    DECLARE v_from_kind    VARCHAR(10);
    DECLARE v_from_status  VARCHAR(10);
    DECLARE v_from_balance DECIMAL(18,2);
    DECLARE v_to_bank      INT           DEFAULT NULL;
    DECLARE v_to_kind      VARCHAR(10);
    DECLARE v_to_status    VARCHAR(10);

    DECLARE v_old_id       BIGINT        DEFAULT NULL;
    DECLARE v_old_type     VARCHAR(20);
    DECLARE v_old_from     INT;
    DECLARE v_old_to       INT;
    DECLARE v_old_amount   DECIMAL(18,2);
    DECLARE v_old_status   VARCHAR(10);

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_no_row = TRUE;

    -- Two calls with the same key at the same moment: the second one hits
    -- the UNIQUE idempotency_key (MySQL error 1062). Give back the
    -- first call's result instead of an error.
    DECLARE EXIT HANDLER FOR 1062
    BEGIN
        ROLLBACK;
        SET v_old_id = NULL;
        SELECT txn_id, txn_type, from_account_id, to_account_id, amount, status
          INTO v_old_id, v_old_type, v_old_from, v_old_to, v_old_amount, v_old_status
        FROM TRANSACTIONS
        WHERE idempotency_key = p_key;

        IF v_old_id IS NOT NULL
           AND v_old_type = 'INTRA_TRANSFER'
           AND v_old_from = p_from_id
           AND v_old_to = p_to_id
           AND v_old_amount = p_amount THEN
            SELECT v_old_id AS txn_id, v_old_status AS status, 'REPLAYED' AS result;
        ELSE
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'This idempotency key was already used for a different transaction';
        END IF;
    END;

    -- Any other error: undo everything, then pass the error on.
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    -- Security (UC18): a customer may only send from their OWN account.
    -- fn_can_see_account is B1's (db/20_group_b/201_sp_sign_up_log_in.sql):
    -- ADMIN -> any account, CUSTOMER -> own accounts, developer login
    -- (root) with nobody logged in -> allowed, so the tests still work.
    -- COALESCE: if the answer is ever NULL, treat it as "no".
    IF NOT COALESCE(fn_can_see_account(p_from_id), FALSE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only use your own accounts';
    END IF;

    -- 0. Check the inputs --------------------------------------------------
    IF p_amount IS NULL OR p_amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be more than 0';
    END IF;

    IF p_from_id IS NULL OR p_to_id IS NULL OR p_from_id = p_to_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'From and to must be two different accounts';
    END IF;

    IF p_key IS NULL OR TRIM(p_key) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Idempotency key is required';
    END IF;

    START TRANSACTION;

    -- 1. Lock both accounts, smaller id first ------------------------------
    IF p_from_id < p_to_id THEN
        SELECT bank_id, account_kind, status, balance
          INTO v_from_bank, v_from_kind, v_from_status, v_from_balance
        FROM ACCOUNT WHERE account_id = p_from_id
        FOR UPDATE;

        SELECT bank_id, account_kind, status
          INTO v_to_bank, v_to_kind, v_to_status
        FROM ACCOUNT WHERE account_id = p_to_id
        FOR UPDATE;
    ELSE
        SELECT bank_id, account_kind, status
          INTO v_to_bank, v_to_kind, v_to_status
        FROM ACCOUNT WHERE account_id = p_to_id
        FOR UPDATE;

        SELECT bank_id, account_kind, status, balance
          INTO v_from_bank, v_from_kind, v_from_status, v_from_balance
        FROM ACCOUNT WHERE account_id = p_from_id
        FOR UPDATE;
    END IF;

    -- 2. Safe retry ----------------------------------------------------------
    --    Checked AFTER the locks: a retry that had to wait for the first
    --    call will now see the first call's saved row.
    SELECT txn_id, txn_type, from_account_id, to_account_id, amount, status
      INTO v_old_id, v_old_type, v_old_from, v_old_to, v_old_amount, v_old_status
    FROM TRANSACTIONS
    WHERE idempotency_key = p_key;

    IF v_old_id IS NOT NULL THEN
        COMMIT;                                   -- nothing changed, just release the locks
        IF v_old_type = 'INTRA_TRANSFER'
           AND v_old_from = p_from_id
           AND v_old_to = p_to_id
           AND v_old_amount = p_amount THEN
            SELECT v_old_id AS txn_id, v_old_status AS status, 'REPLAYED' AS result;
            LEAVE main_block;
        END IF;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'This idempotency key was already used for a different transaction';
    END IF;

    -- 3. Check the accounts and the money ---------------------------------
    IF v_from_bank IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender account does not exist';
    END IF;

    IF v_to_bank IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Receiver account does not exist';
    END IF;

    IF v_from_kind <> 'CUSTOMER' OR v_to_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Transfers are only allowed between customer accounts';
    END IF;

    IF v_from_bank <> v_to_bank THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Accounts are in different banks: use sp_transfer_inter';
    END IF;

    IF v_from_status <> 'ACTIVE' THEN
        SET v_msg = CONCAT('Sender account is ', v_from_status);
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
    END IF;

    IF v_to_status <> 'ACTIVE' THEN
        SET v_msg = CONCAT('Receiver account is ', v_to_status);
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
    END IF;

    IF v_from_balance < p_amount THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Not enough money in the account';
    END IF;

    -- 4. Move the money -------------------------------------------------------
    CALL sp_post_entries('INTRA_TRANSFER', p_from_id, p_to_id, p_amount, p_key, v_txn_id);

    COMMIT;

    SELECT v_txn_id AS txn_id, 'POSTED' AS status, 'DONE' AS result;
END main_block$$

DELIMITER ;
