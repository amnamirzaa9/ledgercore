-- =====================================================================
-- 109_sp_my_activity.sql                  Owner: A1        (interface)
-- ---------------------------------------------------------------------
-- For the app's activity feed and notifications ("Received Rs 2,000
-- from Sara K."), like a real banking app.
--
--   APP_ACTIVITY_SEEN      remembers, per customer, the last ledger line
--                          they have already seen (for "new" badges)
--   fn_short_name(name)    "Sara Khan" -> "Sara K."  (privacy)
--   sp_my_activity(limit)  the logged-in customer's money in / money out,
--                          newest first, with a friendly title
--   sp_mark_activity_seen() marks everything up to now as read
--
-- Both procedures use B1's fn_current_customer() (201), so a customer
-- only ever sees their OWN activity.
--
-- sp_my_activity returns one row per ledger line:
--   entry_id | posted_at | my_account_id | my_account | txn_id | txn_type |
--   status | direction | amount | is_new | title | state
--   title: 'Received from Sara K.', 'Sent to Ali T.', 'Cash deposit',
--          'Sent to 1234... (MCB)', 'Received from Ali T. (HBL)',
--          'Refund: transfer to ... failed', 'Scheduled payment to ...'
--   state: 'Completed', 'On its way', 'Delivered', 'Failed, refunded'
--
-- B1: please add 'sp_my_activity' and 'sp_mark_activity_seen' to the
-- customer procedure list in 299_security_roles.sql.
-- =====================================================================
USE ledgercore;

CREATE TABLE IF NOT EXISTS APP_ACTIVITY_SEEN (
    customer_id        INT    NOT NULL,
    last_seen_entry_id BIGINT NOT NULL DEFAULT 0,
    CONSTRAINT pk_activity_seen          PRIMARY KEY (customer_id),
    CONSTRAINT fk_activity_seen_customer FOREIGN KEY (customer_id) REFERENCES CUSTOMER (customer_id)
);

DROP FUNCTION  IF EXISTS fn_short_name;
DROP PROCEDURE IF EXISTS sp_my_activity;
DROP PROCEDURE IF EXISTS sp_mark_activity_seen;

DELIMITER $$

-- ---------------------------------------------------------------------
-- fn_short_name: first name + first letter of the last name
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_short_name(p_full_name VARCHAR(100))
RETURNS VARCHAR(110)
DETERMINISTIC
NO SQL
BEGIN
    DECLARE v_name VARCHAR(100);
    IF p_full_name IS NULL THEN
        RETURN NULL;
    END IF;
    SET v_name = TRIM(p_full_name);
    IF LOCATE(' ', v_name) = 0 THEN
        RETURN v_name;
    END IF;
    RETURN CONCAT(SUBSTRING_INDEX(v_name, ' ', 1), ' ',
                  LEFT(SUBSTRING_INDEX(v_name, ' ', -1), 1), '.');
END$$


-- ---------------------------------------------------------------------
-- sp_my_activity(limit)
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_my_activity(IN p_limit INT)
BEGIN
    DECLARE v_customer INT     DEFAULT NULL;
    DECLARE v_seen     BIGINT  DEFAULT NULL;
    DECLARE v_limit    INT;
    DECLARE v_no_row   BOOLEAN DEFAULT FALSE;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_no_row = TRUE;

    SET v_customer = fn_current_customer();
    IF v_customer IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Please log in first';
    END IF;

    -- NULL, 0 or a negative limit means the default 20; at most 200 (QA DB-06)
    SET v_limit = IF(p_limit IS NULL OR p_limit < 1, 20, LEAST(p_limit, 200));

    SELECT last_seen_entry_id INTO v_seen
    FROM APP_ACTIVITY_SEEN
    WHERE customer_id = v_customer;
    SET v_seen = COALESCE(v_seen, 0);

    SELECT l.entry_id,
           l.posted_at,
           a.account_id      AS my_account_id,
           a.account_number  AS my_account,
           t.txn_id,
           t.txn_type,
           t.status,
           l.direction,
           l.amount,
           (l.entry_id > v_seen) AS is_new,
           CASE
               WHEN t.txn_type = 'DEPOSIT'    THEN 'Cash deposit'
               WHEN t.txn_type = 'WITHDRAWAL' THEN 'Cash withdrawal'
               WHEN t.txn_type = 'INTRA_TRANSFER' AND l.direction = 'C'
                    THEN CONCAT('Received from ', COALESCE(fn_short_name(oc.full_name), 'a customer'))
               WHEN t.txn_type = 'INTRA_TRANSFER'
                    THEN CONCAT(IF(t.idempotency_key LIKE 'SCHED-%', 'Scheduled payment to ', 'Sent to '),
                                COALESCE(fn_short_name(oc.full_name), 'a customer'))
               WHEN t.txn_type = 'INTER_TRANSFER'
                    THEN CONCAT('Sent to ', COALESCE(ib.dest_account_number, 'another bank'),
                                IF(ibb.bank_code IS NULL, '', CONCAT(' (', ibb.bank_code, ')')))
               WHEN t.txn_type = 'SETTLEMENT' AND l.direction = 'C'
                    THEN CONCAT('Received from ', COALESCE(fn_short_name(origc.full_name), 'another bank'),
                                IF(origb.bank_code IS NULL, '', CONCAT(' (', origb.bank_code, ')')))
               WHEN t.txn_type = 'REVERSAL' AND l.direction = 'C'
                    THEN CONCAT('Refund: transfer to ', COALESCE(origib.dest_account_number, 'another bank'),
                                ' failed')
               ELSE CONCAT(t.txn_type, IF(l.direction = 'C', ' (in)', ' (out)'))
           END AS title,
           CASE
               WHEN t.txn_type = 'INTER_TRANSFER' AND t.status = 'PENDING' THEN 'On its way'
               WHEN t.txn_type = 'INTER_TRANSFER' AND t.status = 'SETTLED' THEN 'Delivered'
               WHEN t.txn_type = 'INTER_TRANSFER' AND t.status IN ('REVERSED', 'FAILED')
                    THEN 'Failed, refunded'
               ELSE 'Completed'
           END AS state
    FROM LEDGER_ENTRY l
    JOIN ACCOUNT a      ON a.account_id = l.account_id
    JOIN TRANSACTIONS t ON t.txn_id = l.txn_id
    -- the other side: for money IN it is the sender, for money OUT the receiver
    JOIN ACCOUNT oa     ON oa.account_id = IF(l.direction = 'C', t.from_account_id, t.to_account_id)
    LEFT JOIN CUSTOMER oc ON oc.customer_id = oa.customer_id
    -- inter-bank transfer I sent
    LEFT JOIN INTERBANK_TRANSFER ib ON ib.txn_id = t.txn_id
    LEFT JOIN BANK ibb              ON ibb.bank_id = ib.dest_bank_id
    -- receiver credit ('CREDIT-<txn>') or refund ('REV-<txn>'): the original transfer
    LEFT JOIN TRANSACTIONS orig
           ON orig.txn_id = IF(t.idempotency_key REGEXP '^(CREDIT|REV)-[0-9]+$',
                               CAST(SUBSTRING_INDEX(t.idempotency_key, '-', -1) AS UNSIGNED),
                               NULL)
    LEFT JOIN ACCOUNT origa             ON origa.account_id = orig.from_account_id
    LEFT JOIN CUSTOMER origc            ON origc.customer_id = origa.customer_id
    LEFT JOIN BANK origb                ON origb.bank_id = origa.bank_id
    LEFT JOIN INTERBANK_TRANSFER origib ON origib.txn_id = orig.txn_id
    WHERE a.customer_id = v_customer
      AND a.account_kind = 'CUSTOMER'
    ORDER BY l.entry_id DESC
    LIMIT v_limit;
END$$


-- ---------------------------------------------------------------------
-- sp_mark_activity_seen(): "mark all as read" for the logged-in customer
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_mark_activity_seen()
BEGIN
    DECLARE v_customer INT    DEFAULT NULL;
    DECLARE v_max      BIGINT DEFAULT 0;

    SET v_customer = fn_current_customer();
    IF v_customer IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Please log in first';
    END IF;

    SELECT COALESCE(MAX(l.entry_id), 0) INTO v_max
    FROM LEDGER_ENTRY l
    JOIN ACCOUNT a ON a.account_id = l.account_id
    WHERE a.customer_id = v_customer;

    INSERT INTO APP_ACTIVITY_SEEN (customer_id, last_seen_entry_id)
    VALUES (v_customer, v_max)
    ON DUPLICATE KEY UPDATE last_seen_entry_id = GREATEST(last_seen_entry_id, v_max);
END$$

DELIMITER ;
