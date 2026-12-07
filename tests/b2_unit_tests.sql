
-- =====================================================================
-- tests/b2_unit_tests.sql
-- B2 account management, balances, statements, reconciliation
--
-- SAFETY: this suite writes committed data and cannot remove all of it:
-- statement/reconciliation runs are persistent and LEDGER_ENTRY is
-- append-only. Run only against a fresh, disposable `ledgercore`
-- database. Before running this file, in the SAME MySQL connection:
--
--     SET @b2_test_confirm_disposable = 1;
--
-- The guard below also requires the normal seed data and no existing
-- customer accounts, transactions, statements, or reconciliation runs.
-- Rebuild the disposable database before running the suite again.
--
-- Run as a developer account (for example root), not as either app login.
-- Requires shared schema + starting data, A1's sp_post_entries and
-- fn_bank_account, B1's fn_can_see_account and sp_dev_login_as, and all
-- current B2 tables, view, and procedures.
-- =====================================================================
USE ledgercore;

DELIMITER $$

CREATE PROCEDURE b2t_guard()
BEGIN
    DECLARE v_first_bank_id INT DEFAULT NULL;
    DECLARE v_cash_count INT DEFAULT 0;

    IF COALESCE(@b2_test_confirm_disposable, 0) <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety stop: first set @b2_test_confirm_disposable = 1 in this connection after confirming this is a disposable database';
    END IF;

    IF DATABASE() <> 'ledgercore' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety stop: this suite expects the ledgercore schema';
    END IF;

    IF SUBSTRING_INDEX(USER(), '@', 1) IN ('ledger_customer', 'ledger_admin') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety stop: run as a developer database login, not an application login';
    END IF;

    IF EXISTS (
        SELECT 1 FROM APP_SESSION
        WHERE connection_id = CONNECTION_ID()
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety stop: clear the application session on this connection before testing';
    END IF;

    IF EXISTS (SELECT 1 FROM ACCOUNT WHERE account_kind = 'CUSTOMER')
       OR EXISTS (SELECT 1 FROM TRANSACTIONS)
       OR EXISTS (SELECT 1 FROM STATEMENT)
       OR EXISTS (SELECT 1 FROM RECON_RUN) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety stop: database is not pristine; customer accounts, transactions, statements, or reconciliation runs already exist';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM BANK)
       OR NOT EXISTS (
           SELECT 1
           FROM ACCOUNT a
           JOIN BANK b ON b.bank_id = a.bank_id
           WHERE a.account_kind = 'CASH'
       )
       OR NOT EXISTS (
           SELECT 1 FROM ACCOUNT_TYPE WHERE type_name = 'SYSTEM'
       )
       OR NOT EXISTS (
           SELECT 1 FROM ACCOUNT_TYPE WHERE type_name <> 'SYSTEM'
       ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety stop: shared starting data is incomplete';
    END IF;

    SELECT MIN(bank_id) INTO v_first_bank_id FROM BANK;
    SELECT COUNT(*) INTO v_cash_count
    FROM ACCOUNT
    WHERE bank_id = v_first_bank_id
      AND account_kind = 'CASH'
      AND status = 'ACTIVE';

    IF v_cash_count <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety stop: the first seeded bank must have exactly one active CASH account';
    END IF;

    IF (SELECT COALESCE(SUM(IF(direction = 'D', amount, 0)), 0)
        FROM LEDGER_ENTRY)
       <>
       (SELECT COALESCE(SUM(IF(direction = 'C', amount, 0)), 0)
        FROM LEDGER_ENTRY)
       OR EXISTS (
           SELECT 1
           FROM ACCOUNT a
           LEFT JOIN LEDGER_ENTRY le ON le.account_id = a.account_id
           GROUP BY a.account_id, a.balance
           HAVING a.balance <> COALESCE(
               SUM(IF(le.direction = 'C', le.amount, -le.amount)), 0
           )
       ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety stop: the seeded ledger and cached balances are not consistent';
    END IF;
END$$

DELIMITER ;

CALL b2t_guard();
DROP PROCEDURE b2t_guard;

DROP TEMPORARY TABLE IF EXISTS b2_test_results;
CREATE TEMPORARY TABLE b2_test_results (
    check_no   INT AUTO_INCREMENT PRIMARY KEY,
    check_name VARCHAR(180) NOT NULL,
    result     VARCHAR(4) NOT NULL,
    detail     VARCHAR(255)
);

DROP PROCEDURE IF EXISTS b2t_assert;
DROP PROCEDURE IF EXISTS b2t_expect_error;
DROP PROCEDURE IF EXISTS b2t_luhn_valid;

DELIMITER $$

CREATE PROCEDURE b2t_assert(
    IN p_name VARCHAR(180),
    IN p_ok BOOLEAN,
    IN p_detail TEXT
)
BEGIN
    INSERT INTO b2_test_results (check_name, result, detail)
    VALUES (p_name, IF(COALESCE(p_ok, FALSE), 'PASS', 'FAIL'),
            LEFT(COALESCE(p_detail, ''), 255));
END$$

CREATE PROCEDURE b2t_expect_error(
    IN p_name VARCHAR(180),
    IN p_sql TEXT,
    IN p_expected VARCHAR(180)
)
BEGIN
    DECLARE v_error TEXT DEFAULT NULL;

    SET @b2t_sql = p_sql;
    PREPARE b2t_stmt FROM @b2t_sql;
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
            GET DIAGNOSTICS CONDITION 1 v_error = MESSAGE_TEXT;
        EXECUTE b2t_stmt;
    END;
    DEALLOCATE PREPARE b2t_stmt;

    CALL b2t_assert(
        p_name,
        v_error IS NOT NULL AND LOCATE(p_expected, v_error) > 0,
        CONCAT('expected "', p_expected, '"; actual error: ',
               COALESCE(v_error, 'statement unexpectedly succeeded'))
    );
END$$

CREATE PROCEDURE b2t_luhn_valid(
    IN p_number CHAR(16),
    OUT p_valid BOOLEAN
)
luhn_block: BEGIN
    DECLARE v_i INT DEFAULT 16;
    DECLARE v_digit INT;
    DECLARE v_sum INT DEFAULT 0;

    SET p_valid = FALSE;
    IF p_number IS NULL OR p_number NOT REGEXP '^[0-9]{16}$' THEN
        LEAVE luhn_block;
    END IF;

    WHILE v_i >= 1 DO
        SET v_digit = CAST(SUBSTRING(p_number, v_i, 1) AS UNSIGNED);
        IF MOD(16 - v_i, 2) = 1 THEN
            SET v_digit = v_digit * 2;
            IF v_digit > 9 THEN
                SET v_digit = v_digit - 9;
            END IF;
        END IF;
        SET v_sum = v_sum + v_digit;
        SET v_i = v_i - 1;
    END WHILE;

    SET p_valid = MOD(v_sum, 10) = 0;
END$$

DELIMITER ;

-- Deterministic fixtures: use seeded bank/type rows rather than assumed IDs.
SET @b2t_tag = REPLACE(UUID(), '-', '');
SET @b2t_bank_id = (SELECT MIN(bank_id) FROM BANK);
SET @b2t_cash_id = (
    SELECT account_id FROM ACCOUNT
    WHERE bank_id = @b2t_bank_id AND account_kind = 'CASH'
    ORDER BY account_id LIMIT 1
);
SET @b2t_customer_type_id = (
    SELECT account_type_id FROM ACCOUNT_TYPE
    WHERE type_name <> 'SYSTEM'
    ORDER BY account_type_id LIMIT 1
);
SET @b2t_system_type_id = (
    SELECT account_type_id FROM ACCOUNT_TYPE
    WHERE type_name = 'SYSTEM'
    LIMIT 1
);

INSERT INTO CUSTOMER (full_name, email, password_hash, role)
VALUES (CONCAT('B2 Test A ', @b2t_tag),
        CONCAT('b2a-', @b2t_tag, '@test.invalid'),
        SHA2(CONCAT(@b2t_tag, 'a'), 256), 'CUSTOMER'),
       (CONCAT('B2 Test B ', @b2t_tag),
        CONCAT('b2b-', @b2t_tag, '@test.invalid'),
        SHA2(CONCAT(@b2t_tag, 'b'), 256), 'CUSTOMER');
        SET @b2t_customer_a = (
            SELECT customer_id FROM CUSTOMER
            WHERE email = CONCAT('b2a-', @b2t_tag, '@test.invalid')
        );
        SET @b2t_customer_b = (
            SELECT customer_id FROM CUSTOMER
            WHERE email = CONCAT('b2b-', @b2t_tag, '@test.invalid')
        );

-- 1. Account opening
CALL sp_open_account(@b2t_customer_a, @b2t_bank_id, @b2t_customer_type_id);
SELECT account_id, account_number
INTO @b2t_account_a, @b2t_number_a
FROM ACCOUNT
WHERE customer_id = @b2t_customer_a
ORDER BY account_id DESC LIMIT 1;
CALL b2t_luhn_valid(@b2t_number_a, @b2t_luhn_ok);
CALL b2t_assert(
    'open_account: valid customer account is ACTIVE with zero balance and a 16-digit Luhn number',
    EXISTS (
        SELECT 1 FROM ACCOUNT
        WHERE account_id = @b2t_account_a
          AND account_kind = 'CUSTOMER'
          AND status = 'ACTIVE'
          AND balance = 0.00
          AND CHAR_LENGTH(account_number) = 16
    ) AND @b2t_luhn_ok,
    CONCAT('account_id=', @b2t_account_a, '; number=', @b2t_number_a,
           '; Luhn valid=', @b2t_luhn_ok)
);

CALL sp_open_account(@b2t_customer_b, @b2t_bank_id, @b2t_customer_type_id);
SET @b2t_account_b = (
    SELECT account_id FROM ACCOUNT
    WHERE customer_id = @b2t_customer_b
    ORDER BY account_id DESC LIMIT 1
);
CALL sp_open_account(@b2t_customer_a, @b2t_bank_id, @b2t_customer_type_id);
SET @b2t_account_c = (
    SELECT account_id FROM ACCOUNT
    WHERE customer_id = @b2t_customer_a
    ORDER BY account_id DESC LIMIT 1
);
CALL sp_open_account(@b2t_customer_a, @b2t_bank_id, @b2t_customer_type_id);
SET @b2t_account_d = (
    SELECT account_id FROM ACCOUNT
    WHERE customer_id = @b2t_customer_a
    ORDER BY account_id DESC LIMIT 1
);

CALL b2t_expect_error(
    'open_account: nonexistent account type is rejected',
    'CALL sp_open_account(@b2t_customer_a, @b2t_bank_id, -2147483648)',
    'Account type does not exist'
);
CALL b2t_expect_error(
    'open_account: SYSTEM account type is rejected',
    'CALL sp_open_account(@b2t_customer_a, @b2t_bank_id, @b2t_system_type_id)',
    'Customers cannot open a SYSTEM account'
);

SET @b2t_account_count_before = (
    SELECT COUNT(*) FROM ACCOUNT
    WHERE customer_id = @b2t_customer_b
);
CALL sp_dev_login_as(@b2t_customer_a);
CALL b2t_expect_error(
    'open_account: customer cannot open an account for another customer',
    'CALL sp_open_account(@b2t_customer_b, @b2t_bank_id, @b2t_customer_type_id)',
    'You can only open accounts for yourself'
);
CALL sp_dev_login_as(NULL);
CALL b2t_assert(
    'open_account: rejected unauthorized request creates no account',
    (SELECT COUNT(*) FROM ACCOUNT WHERE customer_id = @b2t_customer_b)
        = @b2t_account_count_before,
    'target customer account count is unchanged'
);

-- 2. Freeze account
CALL sp_freeze_account(@b2t_account_d);
CALL b2t_assert(
    'freeze_account: active customer account becomes FROZEN',
    (SELECT status FROM ACCOUNT WHERE account_id = @b2t_account_d) = 'FROZEN',
    CONCAT('status=', (SELECT status FROM ACCOUNT WHERE account_id = @b2t_account_d))
);
CALL b2t_expect_error(
    'freeze_account: already-frozen account is rejected',
    'CALL sp_freeze_account(@b2t_account_d)',
    'Account is already frozen'
);
CALL b2t_expect_error(
    'freeze_account: non-customer CASH account is rejected',
    'CALL sp_freeze_account(@b2t_cash_id)',
    'Only customer accounts can be frozen'
);

-- 3. Close account
CALL sp_close_account(@b2t_account_c);
CALL b2t_assert(
    'close_account: zero-balance customer account becomes CLOSED',
    (SELECT status FROM ACCOUNT WHERE account_id = @b2t_account_c) = 'CLOSED'
        AND (SELECT balance FROM ACCOUNT WHERE account_id = @b2t_account_c) = 0.00,
    CONCAT('status=', (SELECT status FROM ACCOUNT WHERE account_id = @b2t_account_c))
);
CALL b2t_expect_error(
    'freeze_account: closed account is rejected',
    'CALL sp_freeze_account(@b2t_account_c)',
    'Cannot freeze a closed account'
);
CALL b2t_expect_error(
    'close_account: already-closed account is rejected',
    'CALL sp_close_account(@b2t_account_c)',
    'Account is already closed'
);
CALL b2t_expect_error(
    'close_account: non-customer CASH account is rejected',
    'CALL sp_close_account(@b2t_cash_id)',
    'Only customer accounts can be closed'
);

-- Create a balanced ledger history for balance, closure, statement, and
-- reconciliation checks. sp_post_entries does not commit; keep each
-- operation atomic and explicitly commit its transaction here.
START TRANSACTION;
CALL sp_post_entries(
    'DEPOSIT', @b2t_cash_id, @b2t_account_a, 100.00,
    CONCAT('B2TEST-', @b2t_tag, '-deposit'), @b2t_txn_deposit
);
COMMIT;

START TRANSACTION;
CALL sp_post_entries(
    'WITHDRAWAL', @b2t_account_a, @b2t_cash_id, 25.00,
    CONCAT('B2TEST-', @b2t_tag, '-withdrawal'), @b2t_txn_withdrawal
);
COMMIT;

CALL b2t_expect_error(
    'close_account: nonzero ledger balance is rejected',
    'CALL sp_close_account(@b2t_account_a)',
    'Cannot close account: balance is not zero'
);

-- 4. Ledger-derived account balance view
CALL b2t_assert(
    'v_account_balance: credits minus debits equals 75.00 for account with entries',
    (SELECT cached_balance = 75.00 AND ledger_balance = 75.00
     FROM v_account_balance WHERE account_id = @b2t_account_a),
    CONCAT('cached=', (SELECT cached_balance FROM v_account_balance
                       WHERE account_id = @b2t_account_a),
           '; ledger=', (SELECT ledger_balance FROM v_account_balance
                         WHERE account_id = @b2t_account_a))
);
CALL b2t_assert(
    'v_account_balance: account without entries has zero ledger and cached balance',
    (SELECT cached_balance = 0.00 AND ledger_balance = 0.00
     FROM v_account_balance WHERE account_id = @b2t_account_b),
    CONCAT('cached=', (SELECT cached_balance FROM v_account_balance
                       WHERE account_id = @b2t_account_b),
           '; ledger=', (SELECT ledger_balance FROM v_account_balance
                         WHERE account_id = @b2t_account_b))
);

-- 5. Statement: validate persisted header, entries, directions, and running
-- balances. The procedure commits internally, so these rows persist.
CALL sp_dev_login_as(@b2t_customer_a);
CALL sp_generate_statement(
    @b2t_account_a,
    DATE_SUB(CURDATE(), INTERVAL 1 DAY),
    DATE_ADD(CURDATE(), INTERVAL 1 DAY)
);
CALL sp_dev_login_as(NULL);

SET @b2t_statement_id = (
    SELECT MAX(statement_id) FROM STATEMENT
    WHERE account_id = @b2t_account_a
);
SET @b2t_first_balance = (
    SELECT sl.running_balance
    FROM STATEMENT_LINE sl
    JOIN LEDGER_ENTRY le ON le.entry_id = sl.entry_id
    WHERE sl.statement_id = @b2t_statement_id
    ORDER BY le.posted_at, le.entry_id LIMIT 1
);
SET @b2t_last_balance = (
    SELECT sl.running_balance
    FROM STATEMENT_LINE sl
    JOIN LEDGER_ENTRY le ON le.entry_id = sl.entry_id
    WHERE sl.statement_id = @b2t_statement_id
    ORDER BY le.posted_at DESC, le.entry_id DESC LIMIT 1
);
CALL b2t_assert(
    'generate_statement: header has zero opening balance and 75.00 closing balance',
    EXISTS (
        SELECT 1 FROM STATEMENT
        WHERE statement_id = @b2t_statement_id
          AND opening_balance = 0.00
          AND closing_balance = 75.00
          AND period_start = DATE_SUB(CURDATE(), INTERVAL 1 DAY)
          AND period_end = DATE_ADD(CURDATE(), INTERVAL 1 DAY)
    ),
    CONCAT('statement_id=', @b2t_statement_id)
);
CALL b2t_assert(
    'generate_statement: two lines are persisted with correct directions, amounts, and running balances',
    (SELECT COUNT(*) FROM STATEMENT_LINE
     WHERE statement_id = @b2t_statement_id) = 2
    AND EXISTS (
        SELECT 1
        FROM STATEMENT_LINE sl
        JOIN LEDGER_ENTRY le ON le.entry_id = sl.entry_id
        WHERE sl.statement_id = @b2t_statement_id
          AND le.direction = 'C'
          AND sl.direction = 'C'
          AND sl.amount = 100.00
          AND sl.running_balance = 100.00
    )
    AND EXISTS (
        SELECT 1
        FROM STATEMENT_LINE sl
        JOIN LEDGER_ENTRY le ON le.entry_id = sl.entry_id
        WHERE sl.statement_id = @b2t_statement_id
          AND le.direction = 'D'
          AND sl.direction = 'D'
          AND sl.amount = 25.00
          AND sl.running_balance = 75.00
    )
    AND @b2t_first_balance = 100.00
    AND @b2t_last_balance = 75.00,
    CONCAT('line count=',
           (SELECT COUNT(*) FROM STATEMENT_LINE
            WHERE statement_id = @b2t_statement_id),
           '; first running balance=', @b2t_first_balance,
           '; last running balance=', @b2t_last_balance)
);

SET @b2t_statement_count_before = (
    SELECT COUNT(*) FROM STATEMENT WHERE account_id = @b2t_account_a
);
CALL sp_dev_login_as(@b2t_customer_b);
CALL b2t_expect_error(
    'generate_statement: customer cannot access another customer account',
    'CALL sp_generate_statement(@b2t_account_a, CURDATE(), CURDATE())',
    'You can only use your own accounts'
);
CALL sp_dev_login_as(NULL);
CALL b2t_assert(
    'generate_statement: rejected unauthorized request creates no statement',
    (SELECT COUNT(*) FROM STATEMENT WHERE account_id = @b2t_account_a)
        = @b2t_statement_count_before,
    'statement count is unchanged'
);

-- 6. Reconciliation with correct balances
CALL sp_run_reconciliation();
SET @b2t_recon_id = (SELECT MAX(recon_id) FROM RECON_RUN);
CALL b2t_assert(
    'run_reconciliation: correct books are COMPLETED with no discrepancies',
    (SELECT status FROM RECON_RUN WHERE recon_id = @b2t_recon_id) = 'COMPLETED'
    AND (SELECT COUNT(*) FROM RECON_DISCREPANCY
         WHERE recon_id = @b2t_recon_id) = 0
    AND (SELECT COALESCE(SUM(IF(direction = 'D', amount, 0)), 0)
         FROM LEDGER_ENTRY)
        =
        (SELECT COALESCE(SUM(IF(direction = 'C', amount, 0)), 0)
         FROM LEDGER_ENTRY),
    CONCAT('recon_id=', @b2t_recon_id,
           '; status=', (SELECT status FROM RECON_RUN
                         WHERE recon_id = @b2t_recon_id))
);

-- Deliberately corrupt one cached balance, verify detection, then restore it.
SET @b2t_cached_before = (
    SELECT balance FROM ACCOUNT WHERE account_id = @b2t_account_a
);
UPDATE ACCOUNT
SET balance = balance + 1.00
WHERE account_id = @b2t_account_a;
CALL sp_run_reconciliation();
SET @b2t_recon_id = (SELECT MAX(recon_id) FROM RECON_RUN);
CALL b2t_assert(
    'run_reconciliation: incorrect cached balance is recorded as a discrepancy',
    (SELECT status FROM RECON_RUN WHERE recon_id = @b2t_recon_id) = 'UNBALANCED'
    AND EXISTS (
        SELECT 1 FROM RECON_DISCREPANCY
        WHERE recon_id = @b2t_recon_id
          AND account_id = @b2t_account_a
          AND cached_balance = @b2t_cached_before + 1.00
          AND ledger_balance = @b2t_cached_before
          AND difference = 1.00
    ),
    CONCAT('recon_id=', @b2t_recon_id,
           '; status=', (SELECT status FROM RECON_RUN
                         WHERE recon_id = @b2t_recon_id))
);
UPDATE ACCOUNT
SET balance = @b2t_cached_before
WHERE account_id = @b2t_account_a;

-- Verify that global debit/credit imbalance is detected. The test inserts
-- one controlled incomplete transaction/line, reconciles, then appends the
-- missing credit and adjusts cached balances. A regular reverse posting
-- returns both accounts to their pre-test balances. The transient incomplete
-- ledger exists only in this explicitly disposable database.
INSERT INTO TRANSACTIONS
    (from_account_id, to_account_id, txn_type, amount, status, idempotency_key)
VALUES
    (@b2t_cash_id, @b2t_account_b, 'DEPOSIT', 1.00, 'POSTED',
     CONCAT('B2TEST-', @b2t_tag, '-imbalance'));
SET @b2t_unbalanced_txn = LAST_INSERT_ID();
INSERT INTO LEDGER_ENTRY (txn_id, account_id, direction, amount)
VALUES (@b2t_unbalanced_txn, @b2t_cash_id, 'D', 1.00);

CALL sp_run_reconciliation();
SET @b2t_recon_id = (SELECT MAX(recon_id) FROM RECON_RUN);
CALL b2t_assert(
    'run_reconciliation: debit/credit imbalance is reported when present',
    (SELECT status FROM RECON_RUN WHERE recon_id = @b2t_recon_id) = 'UNBALANCED'
    AND (SELECT COALESCE(SUM(IF(direction = 'D', amount, 0)), 0)
         FROM LEDGER_ENTRY)
        <>
        (SELECT COALESCE(SUM(IF(direction = 'C', amount, 0)), 0)
         FROM LEDGER_ENTRY),
    CONCAT('recon_id=', @b2t_recon_id,
           '; status=', (SELECT status FROM RECON_RUN
                         WHERE recon_id = @b2t_recon_id))
);

INSERT INTO LEDGER_ENTRY (txn_id, account_id, direction, amount)
VALUES (@b2t_unbalanced_txn, @b2t_account_b, 'C', 1.00);
UPDATE ACCOUNT SET balance = balance - 1.00 WHERE account_id = @b2t_cash_id;
UPDATE ACCOUNT SET balance = balance + 1.00 WHERE account_id = @b2t_account_b;
START TRANSACTION;
CALL sp_post_entries(
    'WITHDRAWAL', @b2t_account_b, @b2t_cash_id, 1.00,
    CONCAT('B2TEST-', @b2t_tag, '-imbalance-reversal'), @b2t_txn_reversal
);
COMMIT;

CALL sp_run_reconciliation();
SET @b2t_recon_id = (SELECT MAX(recon_id) FROM RECON_RUN);
CALL b2t_assert(
    'run_reconciliation: books are clean after restoring test fixtures',
    (SELECT status FROM RECON_RUN WHERE recon_id = @b2t_recon_id) = 'COMPLETED'
    AND (SELECT COUNT(*) FROM RECON_DISCREPANCY
         WHERE recon_id = @b2t_recon_id) = 0
    AND (SELECT COALESCE(SUM(IF(direction = 'D', amount, 0)), 0)
         FROM LEDGER_ENTRY)
        =
        (SELECT COALESCE(SUM(IF(direction = 'C', amount, 0)), 0)
         FROM LEDGER_ENTRY),
    CONCAT('recon_id=', @b2t_recon_id,
           '; status=', (SELECT status FROM RECON_RUN
                         WHERE recon_id = @b2t_recon_id))
);

SET @b2_recorded_checks = (
    SELECT COUNT(*)
    FROM b2_test_results
);

CALL b2t_assert(
    'test harness: all 23 functional checks were recorded',
    @b2_recorded_checks = 23,
    CONCAT('recorded checks=', @b2_recorded_checks)
);

-- Results are retained in this connection's temporary table for review.
SELECT check_no, result, check_name, detail
FROM b2_test_results
ORDER BY check_no;

SELECT SUM(result = 'PASS') AS passed,
       SUM(result = 'FAIL') AS failed
FROM b2_test_results;

DROP PROCEDURE b2t_luhn_valid;
DROP PROCEDURE b2t_expect_error;
DROP PROCEDURE b2t_assert;
