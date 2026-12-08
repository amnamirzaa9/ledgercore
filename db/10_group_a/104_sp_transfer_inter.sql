-- =====================================================================
-- 104_sp_transfer_inter.sql               Owner: A2         UC9
-- ---------------------------------------------------------------------
--   sp_transfer_inter(from_id, dest_bank_id, dest_acc_no, amount, key)
--   Sender -> sender's bank CLEARING account. Status stays PENDING until
--   A1's sp_run_settlement settles it (or sp_fail_transfer reverses it).
-- =====================================================================
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_transfer_inter;

DELIMITER $$

CREATE PROCEDURE sp_transfer_inter(
    IN p_from_id      INT,
    IN p_dest_bank_id INT,
    IN p_dest_acc_no  VARCHAR(30),
    IN p_amount       DECIMAL(18,2),
    IN p_key          VARCHAR(100)
)
main_block: BEGIN
    DECLARE v_src_bank  INT DEFAULT NULL;
    DECLARE v_kind      VARCHAR(10) DEFAULT NULL;
    DECLARE v_clearing  INT DEFAULT NULL;
    DECLARE v_dest_bank INT DEFAULT NULL;
    DECLARE v_dest_acc  INT DEFAULT NULL;
    DECLARE v_txn_id    BIGINT;
    DECLARE v_old_id BIGINT DEFAULT NULL;
    DECLARE v_old_type VARCHAR(20);
    DECLARE v_old_from INT;
    DECLARE v_old_amount DECIMAL(18,2);
    DECLARE v_old_status VARCHAR(10);
    DECLARE v_old_source_bank INT;
    DECLARE v_old_dest_bank INT;
    DECLARE v_old_dest_account VARCHAR(30);
    DECLARE v_no_row BOOLEAN DEFAULT FALSE;
    DECLARE v_lock_acquired INT DEFAULT 0;
    DECLARE v_lock_name VARCHAR(180);
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_no_row = TRUE;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        IF v_lock_acquired = 1 THEN
            DO RELEASE_LOCK(v_lock_name);
        END IF;
        RESIGNAL;
    END;

    IF NOT COALESCE(fn_can_see_account(p_from_id), FALSE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only use your own accounts';
    END IF;


    IF p_amount IS NULL OR p_amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be more than 0';
    END IF;
    IF p_amount > 1000000000 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount is too large: the most per transaction is PKR 1,000,000,000.00';
    END IF;

    -- Sender must exist and be a customer account
    SELECT bank_id, account_kind INTO v_src_bank, v_kind
    FROM ACCOUNT WHERE account_id = p_from_id;

    IF v_src_bank IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender account does not exist';
    END IF;
    IF v_kind <> 'CUSTOMER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only customer accounts can send transfers';
    END IF;

    SET v_lock_name = CONCAT('ledgercore:interbank:', p_key);
    SELECT GET_LOCK(v_lock_name, 10) INTO v_lock_acquired;
    IF v_lock_acquired <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Could not obtain inter-bank idempotency lock';
    END IF;

    START TRANSACTION;

    -- Replay comparison is deliberately checked before destination-account
    -- validation. This ensures a mismatched destination is reported even if
    -- the replayed destination account is otherwise invalid or not owned.
    SELECT t.txn_id, t.txn_type, t.from_account_id, t.amount, t.status
      INTO v_old_id, v_old_type, v_old_from, v_old_amount, v_old_status
    FROM TRANSACTIONS t
    WHERE t.idempotency_key = p_key
    FOR UPDATE;

    IF v_old_id IS NOT NULL THEN
        SELECT i.source_bank_id, i.dest_bank_id, i.dest_account_number
          INTO v_old_source_bank, v_old_dest_bank, v_old_dest_account
        FROM INTERBANK_TRANSFER i
        WHERE i.txn_id = v_old_id
        FOR UPDATE;

        IF v_old_type <> 'INTER_TRANSFER'
           OR v_old_from <> p_from_id
           OR v_old_amount <> p_amount
           OR v_old_source_bank <> v_src_bank
           OR v_old_dest_bank <> p_dest_bank_id
           OR NOT (v_old_dest_account <=> p_dest_acc_no) THEN
            ROLLBACK;
            IF v_old_from <> p_from_id THEN
                SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'Idempotency key reused with a different sender';
            END IF;
            IF v_old_amount <> p_amount THEN
                SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'Idempotency key reused with a different amount';
            END IF;
            IF v_old_source_bank <> v_src_bank
               OR v_old_dest_bank <> p_dest_bank_id
               OR NOT (v_old_dest_account <=> p_dest_acc_no) THEN
                SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'Idempotency key reused with a different destination';
            END IF;
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Idempotency key reused with different transaction details';
        END IF;

        COMMIT;
        DO RELEASE_LOCK(v_lock_name);
        SET v_lock_acquired = 0;
        SELECT v_old_id AS txn_id, v_old_status AS status, 'REPLAYED' AS result;
        LEAVE main_block;
    END IF;

    -- Validate new-request destination inputs only after replay comparison.
    IF p_dest_bank_id IS NULL OR p_dest_bank_id = v_src_bank THEN
        ROLLBACK;
        DO RELEASE_LOCK(v_lock_name);
        SET v_lock_acquired = 0;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Destination bank must be a different bank: use sp_transfer_intra instead';
    END IF;

    SELECT bank_id INTO v_dest_bank FROM BANK WHERE bank_id = p_dest_bank_id;
    IF v_dest_bank IS NULL THEN
        ROLLBACK;
        DO RELEASE_LOCK(v_lock_name);
        SET v_lock_acquired = 0;
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Destination bank does not exist';
    END IF;

    SELECT account_id INTO v_dest_acc
    FROM ACCOUNT
    WHERE bank_id = p_dest_bank_id
      AND account_number = p_dest_acc_no
      AND account_kind = 'CUSTOMER';
    IF v_dest_acc IS NULL THEN
        ROLLBACK;
        DO RELEASE_LOCK(v_lock_name);
        SET v_lock_acquired = 0;
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Destination account not found at that bank';
    END IF;

    -- QA DB-01: a frozen or closed receiver is refused now, instead of the
    -- money waiting in CLEARING until an admin refunds it.
    IF (SELECT status FROM ACCOUNT WHERE account_id = v_dest_acc) <> 'ACTIVE' THEN
        ROLLBACK;
        DO RELEASE_LOCK(v_lock_name);
        SET v_lock_acquired = 0;
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Receiver account is not active (frozen or closed)';
    END IF;

    SET v_clearing = fn_bank_account(v_src_bank, 'CLEARING');
    IF v_clearing IS NULL THEN
        ROLLBACK;
        DO RELEASE_LOCK(v_lock_name);
        SET v_lock_acquired = 0;
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender bank has no CLEARING account';
    END IF;

    -- Takes money from the sender, puts it in CLEARING, status PENDING.
    -- Same key again: gives back the old txn_id and posts nothing.
    CALL sp_post_entries('INTER_TRANSFER', p_from_id, v_clearing, p_amount, p_key, v_txn_id);

    -- Save the detail row (only once, so a retry does not insert twice)
    IF NOT EXISTS (SELECT 1 FROM INTERBANK_TRANSFER WHERE txn_id = v_txn_id) THEN
        INSERT INTO INTERBANK_TRANSFER
            (txn_id, source_bank_id, dest_bank_id, dest_account_number)
        VALUES
            (v_txn_id, v_src_bank, p_dest_bank_id, p_dest_acc_no);
    END IF;

    COMMIT;
    DO RELEASE_LOCK(v_lock_name);
    SET v_lock_acquired = 0;

    SELECT v_txn_id AS txn_id;
END main_block$$

DELIMITER ;