-- =====================================================================
-- tests/a1_unit_tests.sql                                     Owner: A1
-- ---------------------------------------------------------------------
-- Tests sp_post_entries, sp_transfer_intra and sp_run_settlement.
--
-- Needs: all tables, B1's starting data (banks with CASH and CLEARING
--        accounts), db/10_group_a files 101, 103 and 105, and B1's
--        fn_can_see_account (db/20_group_b/201_sp_sign_up_log_in.sql).
--        Does NOT need A2's procedures.
-- Run it as a developer login (root) without sp_log_in.
--
-- It makes its own test customer and accounts with a unique tag,
-- so you can run it as many times as you like.
--
-- How to run (MySQL Workbench): open this file, click the lightning
-- icon to run everything. The last two result tabs show every check
-- and how many passed / failed.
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
DROP PROCEDURE IF EXISTS t_try;

DELIMITER $$

-- Saves one check: PASS if p_ok is true, otherwise FAIL.
CREATE PROCEDURE t_check(IN p_name VARCHAR(150), IN p_ok BOOLEAN, IN p_detail TEXT)
BEGIN
    INSERT INTO t_results (check_name, result, detail)
    VALUES (p_name, IF(p_ok, 'PASS', 'FAIL'), LEFT(p_detail, 255));
END$$

-- Runs a statement that SHOULD fail and catches the error, so the
-- script keeps going. p_error = the error message (NULL if no error).
CREATE PROCEDURE t_try(IN p_sql TEXT, OUT p_error TEXT)
BEGIN
    DECLARE v_error TEXT DEFAULT NULL;
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
    BEGIN
        DECLARE v_n INT DEFAULT 0;
        DECLARE v_i INT DEFAULT 1;
        DECLARE v_m TEXT;
        GET STACKED DIAGNOSTICS v_n = NUMBER;
        SET v_error = '';
        WHILE v_i <= v_n DO
            GET STACKED DIAGNOSTICS CONDITION v_i v_m = MESSAGE_TEXT;
            SET v_error = CONCAT(v_error, IF(v_i > 1, ' | ', ''), v_m);
            SET v_i = v_i + 1;
        END WHILE;
    END;

    SET @t_sql = p_sql;
    PREPARE t_stmt FROM @t_sql;
    EXECUTE t_stmt;
    DEALLOCATE PREPARE t_stmt;

    SET p_error = v_error;
END$$

DELIMITER ;

-- ---------------------------------------------------------------------
-- Test data
-- ---------------------------------------------------------------------
SET @tag = RIGHT(UNIX_TIMESTAMP(), 7);          -- unique per run

SET @bank1  = (SELECT MIN(bank_id) FROM ACCOUNT WHERE account_kind = 'CLEARING');
SET @bank2  = (SELECT MIN(bank_id) FROM ACCOUNT WHERE account_kind = 'CLEARING' AND bank_id > @bank1);
SET @cash1  = fn_bank_account(@bank1, 'CASH');
SET @clear1 = fn_bank_account(@bank1, 'CLEARING');
SET @clear2 = fn_bank_account(@bank2, 'CLEARING');
SET @type   = (SELECT MIN(account_type_id) FROM ACCOUNT_TYPE);

CALL t_check('setup: 2 banks with CASH and CLEARING accounts exist',
             @bank1 IS NOT NULL AND @bank2 IS NOT NULL AND @cash1 IS NOT NULL
             AND @clear1 IS NOT NULL AND @clear2 IS NOT NULL,
             CONCAT_WS(' ', 'bank1 =', @bank1, 'bank2 =', @bank2, 'cash1 =', @cash1));

INSERT INTO CUSTOMER (full_name, email, phone, password_hash, role, created_at)
VALUES ('A1 Test Customer', CONCAT('a1test', @tag, '@test.com'), '03000000000',
        SHA2('test-only', 256), 'CUSTOMER', NOW());
SET @cust = LAST_INSERT_ID();

-- Ali and Bilal: bank 1. Frozen: bank 1, FROZEN. Sara: bank 2.
INSERT INTO ACCOUNT (customer_id, bank_id, account_type_id, account_number, account_kind, balance, status, opened_at)
VALUES (@cust, @bank1, @type, CONCAT('T', @tag, 'A'), 'CUSTOMER', 0, 'ACTIVE', NOW());
SET @ali = LAST_INSERT_ID();

INSERT INTO ACCOUNT (customer_id, bank_id, account_type_id, account_number, account_kind, balance, status, opened_at)
VALUES (@cust, @bank1, @type, CONCAT('T', @tag, 'B'), 'CUSTOMER', 0, 'ACTIVE', NOW());
SET @bilal = LAST_INSERT_ID();

INSERT INTO ACCOUNT (customer_id, bank_id, account_type_id, account_number, account_kind, balance, status, opened_at)
VALUES (@cust, @bank1, @type, CONCAT('T', @tag, 'F'), 'CUSTOMER', 0, 'FROZEN', NOW());
SET @frozen = LAST_INSERT_ID();

INSERT INTO ACCOUNT (customer_id, bank_id, account_type_id, account_number, account_kind, balance, status, opened_at)
VALUES (@cust, @bank2, @type, CONCAT('T', @tag, 'S'), 'CUSTOMER', 0, 'ACTIVE', NOW());
SET @sara = LAST_INSERT_ID();

-- =====================================================================
-- 1. sp_post_entries
-- =====================================================================
SET @k1 = CONCAT('A1T-', @tag, '-dep');

START TRANSACTION;
CALL sp_post_entries('DEPOSIT', @cash1, @ali, 1000.00, @k1, @dep);
COMMIT;

SET @v = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
CALL t_check('post_entries: deposit 1000 -> customer balance is 1000',
             @v = 1000, CONCAT('balance = ', @v));

SET @v = (SELECT status FROM TRANSACTIONS WHERE txn_id = @dep);
CALL t_check('post_entries: deposit status is POSTED', @v = 'POSTED', CONCAT('status = ', @v));

SET @lines = (SELECT COUNT(*)    FROM LEDGER_ENTRY WHERE txn_id = @dep);
SET @d     = (SELECT SUM(amount) FROM LEDGER_ENTRY WHERE txn_id = @dep AND direction = 'D');
SET @c     = (SELECT SUM(amount) FROM LEDGER_ENTRY WHERE txn_id = @dep AND direction = 'C');
CALL t_check('post_entries: 2 ledger lines and debit = credit',
             @lines = 2 AND @d = @c, CONCAT_WS(' ', 'lines =', @lines, 'D =', @d, 'C =', @c));

SET @v = (SELECT account_id FROM LEDGER_ENTRY WHERE txn_id = @dep AND direction = 'D');
CALL t_check('post_entries: deposit debits the bank CASH account, credits the customer',
             @v = @cash1, CONCAT('debited account = ', @v));

-- same key again: same txn back, no second deposit
START TRANSACTION;
CALL sp_post_entries('DEPOSIT', @cash1, @ali, 1000.00, @k1, @dep_again);
COMMIT;
SET @v = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
CALL t_check('post_entries: same key again gives the same txn and adds no money',
             @dep_again = @dep AND @v = 1000, CONCAT_WS(' ', 'txn =', @dep_again, 'balance =', @v));

-- same key, different amount: refused
CALL t_try('CALL sp_post_entries(''DEPOSIT'', @cash1, @ali, 5.00, @k1, @x)', @err);
CALL t_check('post_entries: same key with a different amount is refused',
             @err LIKE '%already used%', @err);

-- amount 0: refused
SET @k = CONCAT('A1T-', @tag, '-zero');
CALL t_try('CALL sp_post_entries(''DEPOSIT'', @cash1, @ali, 0, @k, @x)', @err);
CALL t_check('post_entries: amount 0 is refused', @err LIKE '%more than 0%', @err);

-- FROZEN account: refused and nothing saved
SET @k = CONCAT('A1T-', @tag, '-frozen');
CALL t_try('CALL sp_post_entries(''DEPOSIT'', @cash1, @frozen, 100.00, @k, @x)', @err);
SET @n = (SELECT COUNT(*) FROM TRANSACTIONS WHERE idempotency_key = @k);
CALL t_check('post_entries: FROZEN account is blocked and nothing is saved',
             @err LIKE '%FROZEN%' AND @n = 0, @err);

-- customer account cannot go below 0
SET @k = CONCAT('A1T-', @tag, '-overdraw');
CALL t_try('CALL sp_post_entries(''WITHDRAWAL'', @ali, @cash1, 999999.00, @k, @x)', @err);
CALL t_check('post_entries: customer account cannot go below 0',
             @err LIKE '%Not enough money%', @err);

-- =====================================================================
-- 2. sp_transfer_intra
-- =====================================================================
SET @k2 = CONCAT('A1T-', @tag, '-intra');
CALL sp_transfer_intra(@ali, @bilal, 300.00, @k2);

SET @va = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
SET @vb = (SELECT balance FROM ACCOUNT WHERE account_id = @bilal);
CALL t_check('transfer_intra: 300 moved (Ali 700, Bilal 300)',
             @va = 700 AND @vb = 300, CONCAT_WS(' ', 'Ali =', @va, 'Bilal =', @vb));

-- retry with the same key: nothing moves twice
CALL sp_transfer_intra(@ali, @bilal, 300.00, @k2);

SET @va = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
SET @vb = (SELECT balance FROM ACCOUNT WHERE account_id = @bilal);
SET @n  = (SELECT COUNT(*) FROM TRANSACTIONS WHERE idempotency_key = @k2);
CALL t_check('transfer_intra: retry with the same key moves nothing',
             @va = 700 AND @vb = 300 AND @n = 1,
             CONCAT_WS(' ', 'Ali =', @va, 'Bilal =', @vb, 'rows with key =', @n));

-- same key, different amount: refused
CALL t_try('CALL sp_transfer_intra(@ali, @bilal, 10.00, @k2)', @err);
CALL t_check('transfer_intra: same key with a different amount is refused',
             @err LIKE '%already used%', @err);

-- not enough money
SET @k = CONCAT('A1T-', @tag, '-intra-big');
CALL t_try('CALL sp_transfer_intra(@ali, @bilal, 50000.00, @k)', @err);
SET @va = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
CALL t_check('transfer_intra: not enough money is refused, balance unchanged',
             @err LIKE '%Not enough money%' AND @va = 700, @err);

-- different banks
SET @k = CONCAT('A1T-', @tag, '-intra-bank');
CALL t_try('CALL sp_transfer_intra(@ali, @sara, 10.00, @k)', @err);
CALL t_check('transfer_intra: accounts in different banks are refused',
             @err LIKE '%different banks%', @err);

-- FROZEN receiver
SET @k = CONCAT('A1T-', @tag, '-intra-frozen');
CALL t_try('CALL sp_transfer_intra(@ali, @frozen, 10.00, @k)', @err);
CALL t_check('transfer_intra: FROZEN receiver is refused', @err LIKE '%FROZEN%', @err);

-- bank's own account is not a customer account
SET @k = CONCAT('A1T-', @tag, '-intra-cash');
CALL t_try('CALL sp_transfer_intra(@ali, @cash1, 10.00, @k)', @err);
CALL t_check('transfer_intra: cannot send to the bank CASH account',
             @err LIKE '%customer accounts%', @err);

-- security (UC18): a customer can only send from their OWN account.
-- We pretend to be logged in with B1's test-only sp_dev_login_as
-- (no password), then log out so the rest runs as developer.
CALL sp_dev_login_as(NULL);
INSERT INTO CUSTOMER (full_name, email, phone, password_hash, role, created_at)
VALUES ('A1 Other Customer', CONCAT('a1other', @tag, '@test.com'), '03000000001',
        SHA2('test-only', 256), 'CUSTOMER', NOW());
SET @other = LAST_INSERT_ID();

CALL sp_dev_login_as(@other);     -- someone else
SET @k = CONCAT('A1T-', @tag, '-intra-notmine');
CALL t_try('CALL sp_transfer_intra(@ali, @bilal, 10.00, @k)', @err);
SET @n = (SELECT COUNT(*) FROM TRANSACTIONS WHERE idempotency_key = @k);

CALL sp_dev_login_as(@cust);      -- the owner
SET @k2b = CONCAT('A1T-', @tag, '-intra-mine');
CALL t_try('CALL sp_transfer_intra(@ali, @bilal, 10.00, @k2b)', @err2);

CALL sp_dev_login_as(NULL);             -- developer again

CALL t_check('security: a customer cannot send from someone else''s account',
             @err LIKE '%own accounts%' AND @n = 0, @err);
SET @va = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
CALL t_check('security: the owner can send from their own account (Ali 690)',
             @err2 IS NULL AND @va = 690, COALESCE(@err2, CONCAT('Ali = ', @va)));

-- =====================================================================
-- 3. sp_run_settlement
-- =====================================================================
-- Make two PENDING inter-bank transfers by hand, the same way A2's
-- sp_transfer_inter will: Ali (bank 1) -> Sara's account number (bank 2).
SET @sara_no = (SELECT account_number FROM ACCOUNT WHERE account_id = @sara);
SET @k3a = CONCAT('A1T-', @tag, '-inter1');
SET @k3b = CONCAT('A1T-', @tag, '-inter2');

START TRANSACTION;
CALL sp_post_entries('INTER_TRANSFER', @ali, @clear1, 100.00, @k3a, @inter1);
INSERT INTO INTERBANK_TRANSFER (txn_id, source_bank_id, dest_bank_id, dest_account_number)
VALUES (@inter1, @bank1, @bank2, @sara_no);
CALL sp_post_entries('INTER_TRANSFER', @ali, @clear1, 50.00, @k3b, @inter2);
INSERT INTO INTERBANK_TRANSFER (txn_id, source_bank_id, dest_bank_id, dest_account_number)
VALUES (@inter2, @bank1, @bank2, @sara_no);
-- and one to an account number that does not exist at bank 2
-- (it stays PENDING until A2's sp_fail_transfer refunds it)
SET @k3c = CONCAT('A1T-', @tag, '-inter3');
CALL sp_post_entries('INTER_TRANSFER', @ali, @clear1, 30.00, @k3c, @inter3);
INSERT INTO INTERBANK_TRANSFER (txn_id, source_bank_id, dest_bank_id, dest_account_number)
VALUES (@inter3, @bank1, @bank2, CONCAT('NOPE', @tag));
COMMIT;

SET @v = (SELECT status FROM TRANSACTIONS WHERE txn_id = @inter1);
CALL t_check('post_entries: INTER_TRANSFER starts as PENDING', @v = 'PENDING', CONCAT('status = ', @v));

CALL sp_run_settlement();

SET @s1 = (SELECT status FROM TRANSACTIONS WHERE txn_id = @inter1);
SET @s2 = (SELECT status FROM TRANSACTIONS WHERE txn_id = @inter2);
CALL t_check('settlement: both transfers are SETTLED',
             @s1 = 'SETTLED' AND @s2 = 'SETTLED', CONCAT_WS(' ', @s1, @s2));

SET @st1 = (SELECT settlement_txn_id FROM INTERBANK_TRANSFER WHERE txn_id = @inter1);
SET @st2 = (SELECT settlement_txn_id FROM INTERBANK_TRANSFER WHERE txn_id = @inter2);
SET @sat = (SELECT settled_at        FROM INTERBANK_TRANSFER WHERE txn_id = @inter1);
CALL t_check('settlement: same bank pair -> one settlement for both, settled_at saved',
             @st1 IS NOT NULL AND @st1 = @st2 AND @sat IS NOT NULL,
             CONCAT_WS(' ', 'settlement txn =', @st1, @st2, 'at', @sat));

SET @stype = (SELECT txn_type        FROM TRANSACTIONS WHERE txn_id = @st1);
SET @sfrom = (SELECT from_account_id FROM TRANSACTIONS WHERE txn_id = @st1);
SET @sto   = (SELECT to_account_id   FROM TRANSACTIONS WHERE txn_id = @st1);
CALL t_check('settlement: SETTLEMENT goes from bank 1 CLEARING to bank 2 CLEARING',
             @stype = 'SETTLEMENT' AND @sfrom = @clear1 AND @sto = @clear2,
             CONCAT_WS(' ', @stype, 'from', @sfrom, 'to', @sto));

SET @samt = (SELECT amount FROM TRANSACTIONS WHERE txn_id = @st1);
SET @ssum = (SELECT SUM(t.amount)
             FROM INTERBANK_TRANSFER i
             JOIN TRANSACTIONS t ON t.txn_id = i.txn_id
             WHERE i.settlement_txn_id = @st1);
CALL t_check('settlement: settlement amount = total of its transfers',
             @samt = @ssum AND @ssum >= 150, CONCAT_WS(' ', 'settlement =', @samt, 'transfers =', @ssum));

-- the receiver gets the money
SET @v = (SELECT balance FROM ACCOUNT WHERE account_id = @sara);
CALL t_check('settlement: receiver (Sara, bank 2) now has 150',
             @v = 150, CONCAT('Sara = ', @v));

SET @ctype = (SELECT txn_type        FROM TRANSACTIONS WHERE idempotency_key = CONCAT('CREDIT-', @inter1));
SET @cfrom = (SELECT from_account_id FROM TRANSACTIONS WHERE idempotency_key = CONCAT('CREDIT-', @inter1));
SET @cto   = (SELECT to_account_id   FROM TRANSACTIONS WHERE idempotency_key = CONCAT('CREDIT-', @inter1));
SET @camt  = (SELECT amount          FROM TRANSACTIONS WHERE idempotency_key = CONCAT('CREDIT-', @inter1));
CALL t_check('settlement: credit goes from bank 2 CLEARING to Sara for 100',
             @ctype = 'SETTLEMENT' AND @cfrom = @clear2 AND @cto = @sara AND @camt = 100,
             CONCAT_WS(' ', @ctype, 'from', @cfrom, 'to', @cto, 'amount', @camt));

-- unknown receiver: not settled, still PENDING
SET @s3  = (SELECT status            FROM TRANSACTIONS       WHERE txn_id = @inter3);
SET @st3 = (SELECT settlement_txn_id FROM INTERBANK_TRANSFER WHERE txn_id = @inter3);
CALL t_check('settlement: transfer to an unknown account stays PENDING, not settled',
             @s3 = 'PENDING' AND @st3 IS NULL, CONCAT_WS(' ', 'status =', @s3, 'settlement =', @st3));

-- running it again posts nothing new
SET @n_before = (SELECT COUNT(*) FROM TRANSACTIONS WHERE txn_type = 'SETTLEMENT');
CALL sp_run_settlement();
SET @n_after  = (SELECT COUNT(*) FROM TRANSACTIONS WHERE txn_type = 'SETTLEMENT');
CALL t_check('settlement: running it again posts nothing new',
             @n_after = @n_before, CONCAT_WS(' ', 'before =', @n_before, 'after =', @n_after));

-- =====================================================================
-- 3b. sp_transfer_inter idempotency replay
-- =====================================================================
SET @k_inter_replay = CONCAT('A1T-', @tag, '-inter-replay');
SET @sara_no = (SELECT account_number FROM ACCOUNT WHERE account_id = @sara);
CALL sp_transfer_inter(@ali, @bank2, @sara_no, 75.00, @k_inter_replay);
SET @inter_replay_txn = (
    SELECT txn_id FROM TRANSACTIONS WHERE idempotency_key = @k_inter_replay
);
SET @inter_replay_count = (
    SELECT COUNT(*) FROM TRANSACTIONS WHERE idempotency_key = @k_inter_replay
);
SET @inter_replay_lines = (
    SELECT COUNT(*) FROM LEDGER_ENTRY WHERE txn_id = @inter_replay_txn
);

CALL sp_transfer_inter(@ali, @bank2, @sara_no, 75.00, @k_inter_replay);
CALL t_check('inter_transfer: identical replay returns original without duplicate transaction',
             @inter_replay_count = 1
             AND (SELECT COUNT(*) FROM TRANSACTIONS WHERE idempotency_key = @k_inter_replay) = 1
             AND (SELECT COUNT(*) FROM LEDGER_ENTRY WHERE txn_id = @inter_replay_txn) = @inter_replay_lines,
             CONCAT('txn = ', @inter_replay_txn, '; lines = ', @inter_replay_lines));

CALL t_try(
    'CALL sp_transfer_inter(@ali, @bank2, ''NOPE-DIFF-DEST'', 75.00, @k_inter_replay)',
    @err);
CALL t_check('inter_transfer: replay with different destination is rejected',
             @err LIKE '%different destination%',
             @err);

CALL t_try(
    'CALL sp_transfer_inter(@ali, @bank2, @sara_no, 76.00, @k_inter_replay)',
    @err);
CALL t_check('inter_transfer: replay with different amount is rejected',
             @err LIKE '%different amount%',
             @err);

CALL t_try(
    'CALL sp_transfer_inter(@bilal, @bank2, @sara_no, 75.00, @k_inter_replay)',
    @err);
CALL t_check('inter_transfer: replay with different sender is rejected',
             @err LIKE '%different sender%',
             @err);

-- =====================================================================
-- 4. Whole ledger
-- =====================================================================
SET @bad = (SELECT COUNT(*) FROM (
               SELECT txn_id
               FROM LEDGER_ENTRY
               GROUP BY txn_id
               HAVING COUNT(*) < 2
                   OR SUM(CASE WHEN direction = 'D' THEN amount ELSE 0 END)
                   <> SUM(CASE WHEN direction = 'C' THEN amount ELSE 0 END)
            ) AS x);
CALL t_check('ledger: every transaction has 2+ lines and debits = credits',
             @bad = 0, CONCAT('problem transactions = ', @bad));

SET @bad = (SELECT COUNT(*)
            FROM ACCOUNT a
            WHERE a.account_id IN (@ali, @bilal, @frozen, @sara)
              AND a.balance <> (SELECT COALESCE(SUM(CASE WHEN e.direction = 'C'
                                                         THEN e.amount ELSE -e.amount END), 0)
                                FROM LEDGER_ENTRY e
                                WHERE e.account_id = a.account_id));
CALL t_check('ledger: balance column = credits - debits for the test accounts',
             @bad = 0, CONCAT('accounts that differ = ', @bad));

-- =====================================================================
-- Results
-- =====================================================================
SELECT check_no, result, check_name, detail
FROM t_results
ORDER BY check_no;

SELECT SUM(result = 'PASS') AS passed,
       SUM(result = 'FAIL') AS failed
FROM t_results;

DROP PROCEDURE IF EXISTS t_check;
DROP PROCEDURE IF EXISTS t_try;
