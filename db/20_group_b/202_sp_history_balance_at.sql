-- =====================================================================
-- 203_sp_history_balance_at.sql      Owner: B1    UC14, UC16 (Phase 2)
-- ---------------------------------------------------------------------
--   sp_account_history  UC14: ledger lines of one account in a date
--                       range, 20 per page, newest first
--   fn_balance_at       balance of an account at the end of a day
--                       (B2 can use it for statement opening balance)
--   sp_balance_at       UC16: balance at the end of any past day
--
-- Both only READ the ledger. Balance = credits - debits.
-- Both check fn_can_see_account (201), so a customer can only look at
-- their own accounts.
-- =====================================================================
USE ledgercore;

DROP FUNCTION  IF EXISTS fn_balance_at;
DROP PROCEDURE IF EXISTS sp_account_history;
DROP PROCEDURE IF EXISTS sp_balance_at;

DELIMITER $$

-- ---------------------------------------------------------------------
-- fn_balance_at(account_id, date) -> balance at the END of that day
--   Example: SELECT fn_balance_at(5, '2026-11-30');
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_balance_at(p_account_id INT, p_date DATE)
RETURNS DECIMAL(18,2)
READS SQL DATA
BEGIN
    DECLARE v_balance DECIMAL(18,2);

    SELECT COALESCE(SUM(IF(direction = 'C', amount, -amount)), 0.00)
      INTO v_balance
    FROM LEDGER_ENTRY
    WHERE account_id = p_account_id
      AND posted_at < p_date + INTERVAL 1 DAY;

    RETURN v_balance;
END$$

-- ---------------------------------------------------------------------
-- UC14  sp_account_history(account_id, from_date, to_date, page)
--   from_date and to_date are both included (whole days).
--   page starts at 1. 20 lines per page.
--   Result 1: the lines   (amount is + for money in, - for money out)
--   Result 2: total lines and total pages, for the "next page" button
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_account_history(
    IN p_account_id INT,
    IN p_from_date  DATE,
    IN p_to_date    DATE,
    IN p_page       INT
)
BEGIN
    DECLARE v_page_size INT DEFAULT 20;
    DECLARE v_offset    INT;
    DECLARE v_total     INT;

    -- 1. Check the inputs
    IF NOT EXISTS (SELECT 1 FROM ACCOUNT WHERE account_id = p_account_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account does not exist';
    END IF;

    IF NOT fn_can_see_account(p_account_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only see your own accounts';
    END IF;

    IF p_from_date IS NULL OR p_to_date IS NULL OR p_from_date > p_to_date THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'From date must be on or before to date';
    END IF;

    -- NULL means page 1; 0 or a negative page is refused (QA DB-07)
    IF p_page IS NOT NULL AND p_page < 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Page must be 1 or more';
    END IF;
    SET p_page   = COALESCE(p_page, 1);
    SET v_offset = (p_page - 1) * v_page_size;

    -- 2. The lines on this page
    SELECT l.entry_id,
           l.posted_at,
           l.txn_id,
           t.txn_type,
           t.status,
           l.direction,
           IF(l.direction = 'C', l.amount, -l.amount) AS amount
    FROM LEDGER_ENTRY l
    JOIN TRANSACTIONS t ON t.txn_id = l.txn_id
    WHERE l.account_id = p_account_id
      AND l.posted_at >= p_from_date
      AND l.posted_at <  p_to_date + INTERVAL 1 DAY
    ORDER BY l.posted_at DESC, l.entry_id DESC
    LIMIT v_page_size OFFSET v_offset;

    -- 3. Page info
    SELECT COUNT(*) INTO v_total
    FROM LEDGER_ENTRY
    WHERE account_id = p_account_id
      AND posted_at >= p_from_date
      AND posted_at <  p_to_date + INTERVAL 1 DAY;

    SELECT p_page                         AS page,
           v_total                        AS total_lines,
           CEIL(v_total / v_page_size)    AS total_pages;
END$$

-- ---------------------------------------------------------------------
-- UC16  sp_balance_at(account_id, date)
--   Adds up every ledger line up to the END of that day.
--   Returns: account_id, as_of_date, balance
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_balance_at(
    IN p_account_id INT,
    IN p_date       DATE
)
BEGIN
    IF NOT EXISTS (SELECT 1 FROM ACCOUNT WHERE account_id = p_account_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Account does not exist';
    END IF;

    IF NOT fn_can_see_account(p_account_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only see your own accounts';
    END IF;

    IF p_date IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date is required';
    END IF;

    SELECT p_account_id                       AS account_id,
           p_date                             AS as_of_date,
           fn_balance_at(p_account_id, p_date) AS balance;
END$$

DELIMITER ;
