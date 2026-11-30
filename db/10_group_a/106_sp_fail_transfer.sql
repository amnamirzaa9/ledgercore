-- =====================================================================
-- 106_sp_fail_transfer.sql                Owner: A2         UC11
-- ---------------------------------------------------------------------
--   sp_fail_transfer(txn_id, reason)
--   Refunds a PENDING inter-bank transfer: posts reverse lines
--   (sender's bank CLEARING -> customer), marks the original REVERSED
--   and saves the reason.
-- =====================================================================
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_fail_transfer;

DELIMITER $$

CREATE PROCEDURE sp_fail_transfer(
    IN p_txn_id INT,
    IN p_reason VARCHAR(255)
)
BEGIN
    DECLARE v_type      VARCHAR(20)   DEFAULT NULL;
    DECLARE v_status    VARCHAR(10)   DEFAULT NULL;
    DECLARE v_customer  INT           DEFAULT NULL;   -- original "from"
    DECLARE v_clearing  INT           DEFAULT NULL;   -- original "to"
    DECLARE v_amount    DECIMAL(18,2) DEFAULT NULL;
    DECLARE v_rev_id    BIGINT;
    DECLARE v_msg       VARCHAR(128);
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;

    IF p_reason IS NULL OR TRIM(p_reason) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A reason is required';
    END IF;

    START TRANSACTION;

    -- Lock the transaction row. sp_run_settlement cannot settle this
    -- transfer at the same moment, and this cannot run twice.
    SELECT txn_type, status, from_account_id, to_account_id, amount
      INTO v_type, v_status, v_customer, v_clearing, v_amount
    FROM TRANSACTIONS
    WHERE txn_id = p_txn_id
    FOR UPDATE;

    IF v_type IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Transaction does not exist';
    END IF;
    IF v_type <> 'INTER_TRANSFER' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only inter-bank transfers can be failed';
    END IF;
    IF v_status <> 'PENDING' THEN
        SET v_msg = CONCAT('Transfer is ', v_status, ': only PENDING transfers can be failed');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
    END IF;

    -- Reverse lines: CLEARING -> customer. The key is built from the txn id,
    -- so even a second call can never refund twice.
    CALL sp_post_entries('REVERSAL', v_clearing, v_customer, v_amount,
                         CONCAT('REV-', p_txn_id), v_rev_id);

    UPDATE TRANSACTIONS SET status = 'REVERSED' WHERE txn_id = p_txn_id;

    UPDATE INTERBANK_TRANSFER SET failure_reason = p_reason WHERE txn_id = p_txn_id;

    COMMIT;

    SELECT v_rev_id AS reversal_txn_id;
END$$

DELIMITER ;