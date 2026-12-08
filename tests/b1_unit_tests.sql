-- =====================================================================
-- tests/b1_unit_tests.sql                                     Owner: B1
-- ---------------------------------------------------------------------
-- Tests everything B1 made:
--   Phase 0  tables + starting data      (001, 009)
--   Phase 1  sp_sign_up, sp_log_in        (201)
--   Phase 2  sp_account_history, sp_balance_at, fn_balance_at (203)
--   Phase 3  roles and views              (299)
--
-- A check shows SKIP when the file it needs is not loaded yet.
-- Phase 2 needs A2's tables and A1's sp_post_entries (101).
--
-- Makes its own test customers with a unique tag, so you can run it
-- many times. Run it as root (or your own admin login), not as
-- ledger_customer.
--
-- How to run (MySQL Workbench): open this file, click the lightning
-- icon. The last two result tabs show every check and the totals.
-- =====================================================================
USE ledgercore;

-- ---------------------------------------------------------------------
-- Test helpers
-- ---------------------------------------------------------------------
DROP TEMPORARY TABLE IF EXISTS t_results;
CREATE TEMPORARY TABLE t_results (
    check_no   INT AUTO_INCREMENT PRIMARY KEY,
    check_name VARCHAR(150),
    result     VARCHAR(4),
    detail     VARCHAR(255)
);

DROP PROCEDURE IF EXISTS t_check;
DROP PROCEDURE IF EXISTS t_check_if;
DROP PROCEDURE IF EXISTS t_try;
DROP PROCEDURE IF EXISTS t_post;

DELIMITER $$

CREATE PROCEDURE t_check(IN p_name VARCHAR(150), IN p_ok BOOLEAN, IN p_detail TEXT)
BEGIN
    INSERT INTO t_results (check_name, result, detail)
    VALUES (p_name, IF(p_ok, 'PASS', 'FAIL'), LEFT(p_detail, 255));
END$$

-- Same, but SKIP when p_ready is false (the needed file is not loaded)
CREATE PROCEDURE t_check_if(IN p_ready BOOLEAN, IN p_name VARCHAR(150), IN p_ok BOOLEAN, IN p_detail TEXT)
BEGIN
    INSERT INTO t_results (check_name, result, detail)
    VALUES (p_name, IF(NOT p_ready, 'SKIP', IF(p_ok, 'PASS', 'FAIL')),
            IF(NOT p_ready, 'needed file not loaded yet', LEFT(p_detail, 255)));
END$$

-- Runs one statement and catches any error so the script keeps going.
-- p_error = the error message, or NULL if it worked.
CREATE PROCEDURE t_try(IN p_sql TEXT, OUT p_error TEXT)
BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
        GET DIAGNOSTICS CONDITION 1 p_error = MESSAGE_TEXT;
    SET p_error = NULL;
    SET @t_sql = p_sql;
    PREPARE t_stmt FROM @t_sql;
    EXECUTE t_stmt;
    DEALLOCATE PREPARE t_stmt;
END$$

-- Posts money with A1's sp_post_entries inside a transaction
CREATE PROCEDURE t_post(IN p_type VARCHAR(20), IN p_from INT, IN p_to INT,
                        IN p_amount DECIMAL(18,2), IN p_key VARCHAR(100))
BEGIN
    DECLARE v_txn BIGINT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
    START TRANSACTION;
    CALL sp_post_entries(p_type, p_from, p_to, p_amount, p_key, v_txn);
    COMMIT;
END$$

DELIMITER ;

SET @tag = CONCAT(RIGHT(UNIX_TIMESTAMP(), 6), FLOOR(10 + RAND() * 90));  -- unique per run
SET @session_token = NULL;

-- =====================================================================
-- Phase 0: tables and starting data
-- =====================================================================
SET @banks = (SELECT COUNT(*) FROM BANK);
SET @bad   = (SELECT COUNT(*) FROM BANK b
              WHERE (SELECT COUNT(*) FROM ACCOUNT a WHERE a.bank_id = b.bank_id AND a.account_kind = 'CASH')     <> 1
                 OR (SELECT COUNT(*) FROM ACCOUNT a WHERE a.bank_id = b.bank_id AND a.account_kind = 'CLEARING') <> 1);
CALL t_check('0. at least 3 banks, each with exactly 1 CASH and 1 CLEARING account',
             @banks >= 3 AND @bad = 0, CONCAT_WS(' ', 'banks =', @banks, 'banks with a problem =', @bad));

SET @min_type = (SELECT type_name FROM ACCOUNT_TYPE ORDER BY account_type_id LIMIT 1);
CALL t_check('0. SYSTEM type exists and is not the first type',
             EXISTS (SELECT 1 FROM ACCOUNT_TYPE WHERE type_name = 'SYSTEM') AND @min_type <> 'SYSTEM',
             CONCAT('first type = ', @min_type));

CALL t_check('0. admin user exists with role ADMIN',
             EXISTS (SELECT 1 FROM CUSTOMER WHERE email = 'admin@ledgercore.pk' AND role = 'ADMIN'), NULL);

SET @bank1 = (SELECT MIN(bank_id) FROM BANK);
SET @type1 = (SELECT MIN(account_type_id) FROM ACCOUNT_TYPE);

CALL t_try(CONCAT('INSERT INTO ACCOUNT (customer_id, bank_id, account_type_id, account_number, account_kind) ',
                  'VALUES (NULL, ', @bank1, ', ', @type1, ', ''T', @tag, 'X'', ''CUSTOMER'')'), @err);
CALL t_check('0. CHECK: a CUSTOMER account without a customer is refused',
             NOT EXISTS (SELECT 1 FROM ACCOUNT WHERE account_number = CONCAT('T', @tag, 'X')),
             COALESCE(@err, 'row was not saved'));

CALL t_try(CONCAT('INSERT INTO CUSTOMER (full_name, email, password_hash, role) ',
                  'VALUES (''X'', ''x', @tag, '@test.com'', ''x'', ''BOSS'')'), @err);
CALL t_check('0. CHECK: role BOSS is refused',
             NOT EXISTS (SELECT 1 FROM CUSTOMER WHERE email = CONCAT('x', @tag, '@test.com')),
             COALESCE(@err, 'row was not saved'));

-- =====================================================================
-- Phase 1: sign up and log in
-- =====================================================================
SET @email1 = CONCAT('b1test', @tag, '@test.com');
SET @email2 = CONCAT('b1other', @tag, '@test.com');

CALL t_try(CONCAT('CALL sp_sign_up(''B1 Tester'', ''  B1TEST', @tag, '@Test.com '', ''03001234567'', ''Secret#123'')'), @err);
SET @c1   = (SELECT customer_id   FROM CUSTOMER WHERE email = @email1);
SET @hash = (SELECT password_hash FROM CUSTOMER WHERE email = @email1);
SET @role = (SELECT role          FROM CUSTOMER WHERE email = @email1);
CALL t_check('1. sign up: customer saved, email cleaned to lower case, role CUSTOMER',
             @err IS NULL AND @c1 IS NOT NULL AND @role = 'CUSTOMER', COALESCE(@err, CONCAT('id = ', @c1)));
CALL t_check('1. sign up: password saved as salt:hash, not plain text',
             @hash NOT LIKE '%Secret#123%' AND @hash LIKE '%:%' AND CHAR_LENGTH(@hash) = 81, @hash);

CALL t_try(CONCAT('CALL sp_sign_up(''Copy'', ''', @email1, ''', NULL, ''Another#123'')'), @err);
CALL t_check('1. sign up: same email again is refused', @err = 'This email is already registered', @err);

CALL t_try(CONCAT('CALL sp_sign_up(''Short'', ''short', @tag, '@test.com'', NULL, ''abc'')'), @err);
CALL t_check('1. sign up: password under 8 characters is refused', @err LIKE 'Password must be%', @err);

CALL t_try('CALL sp_sign_up(''Bad'', ''not-an-email'', NULL, ''LongEnough1'')', @err);
CALL t_check('1. sign up: bad email is refused', @err = 'Email is not valid', @err);

CALL t_try(CONCAT('CALL sp_sign_up(''B1 Other'', ''', @email2, ''', NULL, ''Other#1234'')'), @err);
SET @c2 = (SELECT customer_id FROM CUSTOMER WHERE email = @email2);

CALL t_try(CONCAT('CALL sp_log_in(''', @email1, ''', ''Secret#123'')'), @err);
CALL t_check('1. log in: right password starts the session',
             @err IS NULL AND fn_current_customer() = @c1 AND fn_current_role() = 'CUSTOMER',
             COALESCE(@err, CONCAT_WS(' ', 'session =', fn_current_customer(), fn_current_role())));

-- the old trick: typing the session variables yourself must do nothing
SET @current_customer_id = @c2, @current_role = 'ADMIN';
CALL t_check('1. SET @current_role = ADMIN does not change who is logged in',
             fn_current_customer() = @c1 AND fn_current_role() = 'CUSTOMER',
             CONCAT_WS(' ', 'session =', fn_current_customer(), fn_current_role()));
SET @real_token = @session_token;
SET @session_token = 'FAKEFAKEFAKEFAKEFAKEFAKEFAKEFAKE';
CALL t_check('1. a wrong session token means not logged in',
             fn_current_customer() IS NULL, NULL);
SET @session_token = @real_token, @current_customer_id = NULL, @current_role = NULL;

CALL t_try(CONCAT('CALL sp_log_in(''', @email1, ''', ''Wrong#123'')'), @err);
CALL t_check('1. log in: wrong password refused and session cleared',
             @err = 'Wrong email or password' AND fn_current_customer() IS NULL, @err);

CALL t_try('CALL sp_log_in(''nobody@nowhere.com'', ''Secret#123'')', @err);
CALL t_check('1. log in: unknown email gives the same message', @err = 'Wrong email or password', @err);

CALL t_try('CALL sp_log_in(''admin@ledgercore.pk'', ''Admin#2026'')', @err);
CALL t_check('1. log in: admin gets role ADMIN', @err IS NULL AND fn_current_role() = 'ADMIN', @err);
CALL t_try('CALL sp_log_out()', @ignore);

-- =====================================================================
-- Phase 2: history and balance at a date
-- =====================================================================
SET @p2 = (SELECT COUNT(*) FROM information_schema.ROUTINES
           WHERE ROUTINE_SCHEMA = 'ledgercore' AND ROUTINE_NAME IN ('sp_post_entries', 'sp_account_history', 'fn_balance_at')) = 3;

-- One account for each test customer (inserted directly: B2's
-- sp_open_account is not needed for this test)
INSERT INTO ACCOUNT (customer_id, bank_id, account_type_id, account_number, account_kind)
VALUES (@c1, @bank1, @type1, CONCAT('B1T', @tag, 'A'), 'CUSTOMER'),
       (@c2, @bank1, @type1, CONCAT('B1T', @tag, 'B'), 'CUSTOMER');
SET @acc1 = (SELECT account_id FROM ACCOUNT WHERE account_number = CONCAT('B1T', @tag, 'A'));
SET @acc2 = (SELECT account_id FROM ACCOUNT WHERE account_number = CONCAT('B1T', @tag, 'B'));
SET @cash = (SELECT account_id FROM ACCOUNT WHERE bank_id = @bank1 AND account_kind = 'CASH');

-- money in 1000, money out 300
CALL t_try(CONCAT('CALL t_post(''DEPOSIT'', ',    @cash, ', ', @acc1, ', 1000.00, ''B1T-', @tag, '-in'')'),  @err);
CALL t_try(CONCAT('CALL t_post(''WITHDRAWAL'', ', @acc1, ', ', @cash, ', 300.00, ''B1T-',  @tag, '-out'')'), @err);

CALL t_try(CONCAT('SET @bal_today = fn_balance_at(', @acc1, ', CURDATE())'), @err);
CALL t_check_if(@p2, '2. balance at today = 700', @bal_today = 700, COALESCE(@err, CONCAT('balance = ', @bal_today)));

CALL t_try(CONCAT('SET @bal_old = fn_balance_at(', @acc1, ', CURDATE() - INTERVAL 1 DAY)'), @err);
CALL t_check_if(@p2, '2. balance at yesterday = 0', @bal_old = 0, COALESCE(@err, CONCAT('balance = ', @bal_old)));

CALL t_check_if(@p2, '2. ledger balance = saved balance column',
                @bal_today = (SELECT balance FROM ACCOUNT WHERE account_id = @acc1), NULL);

CALL t_try(CONCAT('CALL sp_account_history(', @acc1, ', CURDATE(), CURDATE(), 1)'), @err);
CALL t_check_if(@p2, '2. history runs for today', @err IS NULL, @err);

CALL t_try(CONCAT('CALL sp_account_history(', @acc1, ', CURDATE(), CURDATE() - INTERVAL 1 DAY, 1)'), @err);
CALL t_check_if(@p2, '2. history: from after to is refused', @err LIKE 'From date%', @err);

-- logged in as customer 1: may see own account, not customer 2's
CALL t_try(CONCAT('CALL sp_log_in(''', @email1, ''', ''Secret#123'')'), @err);
CALL t_try(CONCAT('CALL sp_balance_at(', @acc2, ', CURDATE())'), @err);
CALL t_check_if(@p2, '2. customer can NOT see another customer''s account',
                @err = 'You can only see your own accounts', @err);
CALL t_try(CONCAT('CALL sp_balance_at(', @acc1, ', CURDATE())'), @err);
CALL t_check_if(@p2, '2. customer CAN see own account', @err IS NULL, @err);
SET @current_role = 'ADMIN';                     -- old trick, must not work
CALL t_try(CONCAT('CALL sp_balance_at(', @acc2, ', CURDATE())'), @err);
CALL t_check_if(@p2, '2. faking @current_role = ADMIN still can NOT see others',
                @err = 'You can only see your own accounts', @err);
SET @current_role = NULL;
CALL t_try('CALL sp_log_out()', @ignore);

-- =====================================================================
-- Phase 3: roles and views
-- =====================================================================
SET @p3 = EXISTS (SELECT 1 FROM mysql.user WHERE user = 'ledger_customer');

CALL t_check_if(@p3, '3. logins ledger_customer and ledger_admin exist',
                (SELECT COUNT(*) FROM mysql.user WHERE user IN ('ledger_customer', 'ledger_admin')) = 2, NULL);

SET @tbl_grants = (SELECT COUNT(*) FROM mysql.tables_priv
                   WHERE User = 'ledger_customer_role' AND Db = 'ledgercore'
                     AND UPPER(Table_name) NOT IN ('V_MY_ACCOUNTS', 'V_MY_LEDGER', 'V_MY_ACCOUNT_REQUESTS', 'BANK', 'ACCOUNT_TYPE'));
CALL t_check_if(@p3, '3. customer role has no rights on private tables', @tbl_grants = 0,
                CONCAT('table grants = ', @tbl_grants));

SET @cash_grants = (SELECT COUNT(*) FROM mysql.procs_priv
                    WHERE User = 'ledger_customer_role' AND Db = 'ledgercore'
                      AND LOWER(Routine_name) IN ('sp_deposit', 'sp_withdraw'));
CALL t_check_if(@p3, '3. customer can NOT call sp_deposit / sp_withdraw (cash desk only)',
                @cash_grants = 0, CONCAT('cash grants = ', @cash_grants));

CALL t_try(CONCAT('CALL sp_log_in(''', @email1, ''', ''Secret#123'')'), @err);
CALL t_try('SET @mine = (SELECT COUNT(*) FROM v_my_accounts)', @err);
CALL t_try(CONCAT('SET @others = (SELECT COUNT(*) FROM v_my_accounts WHERE account_id = ', @acc2, ')'), @err);
CALL t_check_if(@p3, '3. v_my_accounts shows only my accounts', @mine >= 1 AND @others = 0,
                CONCAT_WS(' ', 'mine =', @mine, 'others =', @others));
CALL t_try('CALL sp_log_out()', @ignore);

-- =====================================================================
-- Results
-- =====================================================================
SELECT * FROM t_results ORDER BY check_no;

SELECT SUM(result = 'PASS') AS passed,
       SUM(result = 'FAIL') AS failed,
       SUM(result = 'SKIP') AS skipped
FROM t_results;

DROP PROCEDURE IF EXISTS t_check;
DROP PROCEDURE IF EXISTS t_check_if;
DROP PROCEDURE IF EXISTS t_try;
DROP PROCEDURE IF EXISTS t_post;
