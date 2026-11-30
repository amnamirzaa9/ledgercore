-- =====================================================================
-- 105_sp_run_settlement.sql                Owner: A1        Use case: UC10
-- ---------------------------------------------------------------------
-- sp_run_settlement()
--
--   1. Takes every PENDING inter-bank transfer (made by A2's
--      sp_transfer_inter: sender -> source bank's CLEARING account).
--   2. Checks the receiver: dest_account_number must be an ACTIVE
--      CUSTOMER account at the destination bank. If not, the transfer
--      is NOT settled: it stays PENDING and is listed in the second
--      result, so an admin can refund it with A2's sp_fail_transfer.
--   3. For each bank pair (source bank -> destination bank) posts ONE
--      settlement for the total:
--        source bank's CLEARING  ->  destination bank's CLEARING
--   4. Credits each receiver with their own amount:
--        destination bank's CLEARING  ->  receiver's account
--      (type SETTLEMENT, idempotency key 'CREDIT-<txn_id>')
--   5. Marks each transfer SETTLED and saves settlement_txn_id and
--      settled_at in INTERBANK_TRANSFER.
--
--   Everything is one database transaction: either all of it is
--   settled or none of it is.
--
--   Returns two results:
--     1) one row per bank pair settled
--     2) transfers left PENDING because the receiver is not valid
--   Safe to run again: transfers that are already SETTLED are skipped.
--   Has its own START TRANSACTION / COMMIT, so call it on its own.
--
--   Example: CALL sp_run_settlement();
-- =====================================================================
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_run_settlement;

DELIMITER $$

CREATE PROCEDURE sp_run_settlement()
main_block: BEGIN
    DECLARE v_now          DATETIME;
    DECLARE v_no_row       BOOLEAN       DEFAULT FALSE;
    DECLARE v_msg          VARCHAR(128);
    DECLARE v_pending      INT           DEFAULT 0;

    DECLARE v_src          INT;
    DECLARE v_dst          INT;
    DECLARE v_prev_src     INT           DEFAULT 0;
    DECLARE v_prev_dst     INT           DEFAULT 0;
    DECLARE v_total        DECIMAL(18,2);
    DECLARE v_count        INT;
    DECLARE v_first_txn    BIGINT;
    DECLARE v_src_clearing INT;
    DECLARE v_dst_clearing INT;
    DECLARE v_settle_id    BIGINT;
    DECLARE v_key          VARCHAR(100);
    DECLARE v_last_txn     BIGINT;
    DECLARE v_next_txn     BIGINT;
    DECLARE v_receiver     INT;
    DECLARE v_amount       DECIMAL(18,2);
    DECLARE v_credit_id    BIGINT;

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_no_row = TRUE;

    -- Any error: undo everything, then pass the error on.
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET v_now = NOW();

    -- Work tables. TEMPORARY = only this connection can see them.
    DROP TEMPORARY TABLE IF EXISTS tmp_settle;
    CREATE TEMPORARY TABLE tmp_settle (
        txn_id          BIGINT        PRIMARY KEY,
        amount          DECIMAL(18,2) NOT NULL,
        source_bank_id  INT           NOT NULL,
        dest_bank_id    INT           NOT NULL,
        dest_account_id INT           NOT NULL,
        INDEX idx_pair (source_bank_id, dest_bank_id)
    );

    DROP TEMPORARY TABLE IF EXISTS tmp_settle_result;
    CREATE TEMPORARY TABLE tmp_settle_result (
        source_bank_id    INT,
        dest_bank_id      INT,
        transfers_settled INT,
        total_amount      DECIMAL(18,2),
        settlement_txn_id BIGINT
    );

    DROP TEMPORARY TABLE IF EXISTS tmp_settle_problem;
    CREATE TEMPORARY TABLE tmp_settle_problem (
        txn_id              BIGINT,
        amount              DECIMAL(18,2),
        dest_bank_id        INT,
        dest_account_number VARCHAR(50),
        reason              VARCHAR(100)
    );

    START TRANSACTION;

    -- 1. Lock every PENDING inter-bank transfer, so nothing else
    --    (for example sp_fail_transfer) can change them while we settle.
    SELECT COUNT(*) INTO v_pending
    FROM TRANSACTIONS
    WHERE txn_type = 'INTER_TRANSFER'
      AND status = 'PENDING'
    FOR UPDATE;

    IF v_pending = 0 THEN
        COMMIT;
        DROP TEMPORARY TABLE IF EXISTS tmp_settle;
        DROP TEMPORARY TABLE IF EXISTS tmp_settle_result;
        DROP TEMPORARY TABLE IF EXISTS tmp_settle_problem;
        SELECT 0 AS transfers_settled, 'Nothing to settle' AS result;
        LEAVE main_block;
    END IF;

    -- 2a. Transfers we CAN settle: the receiver is an ACTIVE customer
    --     account at the destination bank.
    INSERT INTO tmp_settle (txn_id, amount, source_bank_id, dest_bank_id, dest_account_id)
    SELECT t.txn_id, t.amount, i.source_bank_id, i.dest_bank_id, a.account_id
    FROM TRANSACTIONS t
    JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id
    JOIN ACCOUNT a            ON a.bank_id = i.dest_bank_id
                             AND a.account_number = i.dest_account_number
                             AND a.account_kind = 'CUSTOMER'
                             AND a.status = 'ACTIVE'
    WHERE t.txn_type = 'INTER_TRANSFER'
      AND t.status = 'PENDING';

    -- 2b. Transfers we can NOT settle: they stay PENDING and are listed.
    INSERT INTO tmp_settle_problem (txn_id, amount, dest_bank_id, dest_account_number, reason)
    SELECT t.txn_id, t.amount, i.dest_bank_id, i.dest_account_number,
           CASE
               WHEN a.account_id IS NULL         THEN 'Receiver account not found at destination bank'
               WHEN a.account_kind <> 'CUSTOMER' THEN 'Receiver is not a customer account'
               ELSE CONCAT('Receiver account is ', a.status)
           END
    FROM TRANSACTIONS t
    JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id
    LEFT JOIN ACCOUNT a       ON a.bank_id = i.dest_bank_id
                             AND a.account_number = i.dest_account_number
    WHERE t.txn_type = 'INTER_TRANSFER'
      AND t.status = 'PENDING'
      AND (a.account_id IS NULL OR a.account_kind <> 'CUSTOMER' OR a.status <> 'ACTIVE');

    -- 3. One settlement per bank pair ---------------------------------------
    pair_loop: LOOP
        -- next bank pair, in order
        SET v_src = NULL, v_dst = NULL;

        SELECT source_bank_id, dest_bank_id
          INTO v_src, v_dst
        FROM tmp_settle
        WHERE (source_bank_id, dest_bank_id) > (v_prev_src, v_prev_dst)
        ORDER BY source_bank_id, dest_bank_id
        LIMIT 1;

        IF v_src IS NULL THEN
            LEAVE pair_loop;
        END IF;

        SET v_prev_src = v_src, v_prev_dst = v_dst;

        IF v_src = v_dst THEN
            SET v_msg = CONCAT('Inter-bank transfer inside one bank (bank ', v_src, ') cannot be settled');
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
        END IF;

        -- total for this pair
        SELECT SUM(amount), COUNT(*), MIN(txn_id)
          INTO v_total, v_count, v_first_txn
        FROM tmp_settle
        WHERE source_bank_id = v_src
          AND dest_bank_id = v_dst;

        -- the two banks' CLEARING accounts
        SET v_src_clearing = fn_bank_account(v_src, 'CLEARING');
        SET v_dst_clearing = fn_bank_account(v_dst, 'CLEARING');

        IF v_src_clearing IS NULL OR v_dst_clearing IS NULL THEN
            SET v_msg = CONCAT('Bank ', IF(v_src_clearing IS NULL, v_src, v_dst),
                               ' has no CLEARING account');
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_msg;
        END IF;

        -- move the total bank to bank (1 transaction + 2 ledger lines)
        SET v_key = CONCAT('SETTLE-', v_src, '-', v_dst, '-', v_first_txn);
        CALL sp_post_entries('SETTLEMENT', v_src_clearing, v_dst_clearing, v_total, v_key, v_settle_id);

        -- 4 + 5. For each transfer of this pair: credit the receiver, then
        --        mark it SETTLED. One row at a time by primary key, so it
        --        also works with Workbench "safe updates" on.
        SET v_last_txn = 0;
        row_loop: LOOP
            SET v_next_txn = NULL;

            SELECT MIN(txn_id) INTO v_next_txn
            FROM tmp_settle
            WHERE source_bank_id = v_src
              AND dest_bank_id = v_dst
              AND txn_id > v_last_txn;

            IF v_next_txn IS NULL THEN
                LEAVE row_loop;
            END IF;

            SELECT dest_account_id, amount
              INTO v_receiver, v_amount
            FROM tmp_settle
            WHERE txn_id = v_next_txn;

            -- destination bank's CLEARING -> receiver's account
            CALL sp_post_entries('SETTLEMENT', v_dst_clearing, v_receiver, v_amount,
                                 CONCAT('CREDIT-', v_next_txn), v_credit_id);

            UPDATE INTERBANK_TRANSFER
               SET settlement_txn_id = v_settle_id,
                   settled_at = v_now
             WHERE txn_id = v_next_txn;

            UPDATE TRANSACTIONS
               SET status = 'SETTLED'
             WHERE txn_id = v_next_txn;

            SET v_last_txn = v_next_txn;
        END LOOP row_loop;

        INSERT INTO tmp_settle_result
            (source_bank_id, dest_bank_id, transfers_settled, total_amount, settlement_txn_id)
        VALUES
            (v_src, v_dst, v_count, v_total, v_settle_id);
    END LOOP pair_loop;

    COMMIT;

    -- Report ----------------------------------------------------------------
    -- 1) what was settled
    SELECT source_bank_id, dest_bank_id, transfers_settled, total_amount, settlement_txn_id
    FROM tmp_settle_result
    ORDER BY source_bank_id, dest_bank_id;

    -- 2) what was left PENDING (refund these with sp_fail_transfer)
    SELECT txn_id, amount, dest_bank_id, dest_account_number, reason
    FROM tmp_settle_problem
    ORDER BY txn_id;

    DROP TEMPORARY TABLE IF EXISTS tmp_settle;
    DROP TEMPORARY TABLE IF EXISTS tmp_settle_result;
    DROP TEMPORARY TABLE IF EXISTS tmp_settle_problem;
END main_block$$

DELIMITER ;
