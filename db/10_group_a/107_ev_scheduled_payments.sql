
USE ledgercore;

DROP EVENT IF EXISTS ev_scheduled_payments;
DROP PROCEDURE IF EXISTS sp_run_scheduled_payments;

DELIMITER $$

CREATE PROCEDURE sp_run_scheduled_payments()
BEGIN
    DECLARE v_done   BOOLEAN DEFAULT FALSE;
    DECLARE v_id     INT;
    DECLARE v_from   INT;
    DECLARE v_to     INT;
    DECLARE v_amount DECIMAL(18,2);
    DECLARE v_freq   VARCHAR(10);
    DECLARE v_next   DATETIME;
    DECLARE v_txn_id BIGINT;

    DECLARE cur CURSOR FOR
        SELECT schedule_id, from_account_id, to_account_id, amount, frequency, next_run_at
        FROM SCHEDULED_PAYMENT
        WHERE is_active = TRUE
          AND next_run_at <= NOW()
        ORDER BY schedule_id;

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = TRUE;

    OPEN cur;

    pay_loop: LOOP
        FETCH cur INTO v_id, v_from, v_to, v_amount, v_freq, v_next;

        IF v_done THEN
            LEAVE pay_loop;
        END IF;

        -- One payment per block: if it fails, undo only that payment.
        BEGIN
            DECLARE EXIT HANDLER FOR SQLEXCEPTION
            BEGIN
                ROLLBACK;
            END;

            -- Validate that both accounts are CUSTOMER accounts
            -- belonging to the same bank.
            IF (
                SELECT COUNT(*)
                FROM ACCOUNT a
                JOIN ACCOUNT b ON b.bank_id = a.bank_id
                WHERE a.account_id = v_from
                  AND b.account_id = v_to
                  AND a.account_kind = 'CUSTOMER'
                  AND b.account_kind = 'CUSTOMER'
            ) = 0 THEN

                SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT =
                'Scheduled payment must be between customer accounts in the same bank';

            END IF;

            START TRANSACTION;

            CALL sp_post_entries(
                'INTRA_TRANSFER', v_from, v_to, v_amount,
                CONCAT('SCHED-', v_id, '-', DATE_FORMAT(v_next, '%Y%m%d%H%i%s')),
                v_txn_id
            );

            UPDATE SCHEDULED_PAYMENT
            SET next_run_at = CASE v_freq
                                  WHEN 'DAILY'   THEN DATE_ADD(v_next, INTERVAL 1 DAY)
                                  WHEN 'WEEKLY'  THEN DATE_ADD(v_next, INTERVAL 1 WEEK)
                                  WHEN 'MONTHLY' THEN DATE_ADD(v_next, INTERVAL 1 MONTH)
                              END
            WHERE schedule_id = v_id;

            COMMIT;
        END;
    END LOOP;

    CLOSE cur;
END$$

CREATE EVENT ev_scheduled_payments
ON SCHEDULE EVERY 1 DAY
STARTS (CURRENT_TIMESTAMP + INTERVAL 1 DAY)
DO
    CALL sp_run_scheduled_payments()$$

DELIMITER ;
