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
BEGIN
    DECLARE v_src_bank  INT DEFAULT NULL;
    DECLARE v_kind      VARCHAR(10) DEFAULT NULL;
    DECLARE v_clearing  INT DEFAULT NULL;
    DECLARE v_dest_bank INT DEFAULT NULL;
    DECLARE v_dest_acc  INT DEFAULT NULL;
    DECLARE v_txn_id    BIGINT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

    IF NOT COALESCE(fn_can_see_account(p_from_id), FALSE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only use your own accounts';
    END IF;

    IF p_amount IS NULL OR p_amount <= 0 THEN

    IF p_amount IS NULL OR p_amount <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Amount must be more than 0';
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

    -- Must be a different bank
    IF p_dest_bank_id IS NULL OR p_dest_bank_id = v_src_bank THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Destination bank must be a different bank: use sp_transfer_intra instead';
    END IF;

    SELECT bank_id INTO v_dest_bank FROM BANK WHERE bank_id = p_dest_bank_id;
    IF v_dest_bank IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Destination bank does not exist';
    END IF;

    -- Receiver must exist at that bank (settlement will credit this account)
    SELECT account_id INTO v_dest_acc
    FROM ACCOUNT
    WHERE bank_id = p_dest_bank_id
      AND account_number = p_dest_acc_no
      AND account_kind = 'CUSTOMER';
    IF v_dest_acc IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Destination account not found at that bank';
    END IF;

    SET v_clearing = fn_bank_account(v_src_bank, 'CLEARING');
    IF v_clearing IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Sender bank has no CLEARING account';
    END IF;

    START TRANSACTION;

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

    SELECT v_txn_id AS txn_id;
END$$

DELIMITER ;