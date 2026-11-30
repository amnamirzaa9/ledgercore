-- =====================================================================
-- tests/full_flow_test.sql                         Owner: A1   (Phase 4)
-- ---------------------------------------------------------------------
-- One full test, start to end, using every group's procedures:
--   sign up -> open account -> deposit -> transfer -> inter-bank
--           -> settle -> statement -> reconcile
--
-- Needs everything loaded: db/00_shared, db/10_group_a, db/20_group_b
-- and the starting data (banks with CASH and CLEARING accounts).
--
-- It only uses the procedure names and inputs from Section 8 of the
-- plan. After each step it checks the TABLES, so it works no matter
-- how each procedure returns its result.
--
-- Makes new customers with a unique tag, so you can run it many times.
-- How to run (MySQL Workbench): open, click the lightning icon.
-- The last two result tabs show every check and the PASS / FAIL count.
-- If a step stops with an error, the procedure named in that step
-- has a bug (or is not loaded yet).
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

DELIMITER $$
CREATE PROCEDURE t_check(IN p_name VARCHAR(150), IN p_ok BOOLEAN, IN p_detail TEXT)
BEGIN
    INSERT INTO t_results (check_name, result, detail)
    VALUES (p_name, IF(p_ok, 'PASS', 'FAIL'), LEFT(p_detail, 255));
END$$
DELIMITER ;

-- ---------------------------------------------------------------------
-- Test data
-- ---------------------------------------------------------------------
SET @tag   = RIGHT(UNIX_TIMESTAMP(), 7);          -- unique per run
SET @bank1 = (SELECT MIN(bank_id) FROM ACCOUNT WHERE account_kind = 'CLEARING');
SET @bank2 = (SELECT MIN(bank_id) FROM ACCOUNT WHERE account_kind = 'CLEARING' AND bank_id > @bank1);
SET @type  = (SELECT MIN(account_type_id) FROM ACCOUNT_TYPE);

SET @email_ali   = CONCAT('ali',   @tag, '@test.com');
SET @email_bilal = CONCAT('bilal', @tag, '@test.com');
SET @email_sara  = CONCAT('sara',  @tag, '@test.com');

-- =====================================================================
-- Step 1. Sign up (B1: sp_sign_up)
-- =====================================================================
CALL sp_sign_up('Ali Flow',   @email_ali,   '03001111111', 'Ali#Pass123');
CALL sp_sign_up('Bilal Flow', @email_bilal, '03002222222', 'Bilal#Pass123');
CALL sp_sign_up('Sara Flow',  @email_sara,  '03003333333', 'Sara#Pass123');

SET @ali_c   = (SELECT customer_id FROM CUSTOMER WHERE email = @email_ali);
SET @bilal_c = (SELECT customer_id FROM CUSTOMER WHERE email = @email_bilal);
SET @sara_c  = (SELECT customer_id FROM CUSTOMER WHERE email = @email_sara);
SET @role    = (SELECT role          FROM CUSTOMER WHERE customer_id = @ali_c);
SET @hash    = (SELECT password_hash FROM CUSTOMER WHERE customer_id = @ali_c);

CALL t_check('1. sign up: 3 customers saved with role CUSTOMER',
             @ali_c IS NOT NULL AND @bilal_c IS NOT NULL AND @sara_c IS NOT NULL AND @role = 'CUSTOMER',
             CONCAT_WS(' ', 'ids =', @ali_c, @bilal_c, @sara_c, 'role =', @role));
CALL t_check('1. sign up: password is not saved as plain text',
             @hash IS NOT NULL AND @hash <> 'Ali#Pass123', NULL);

-- =====================================================================
-- Step 2. Open accounts (B2: sp_open_account)
--         Ali and Bilal at bank 1, Sara at bank 2
-- =====================================================================
CALL sp_open_account(@ali_c,   @bank1, @type);
CALL sp_open_account(@bilal_c, @bank1, @type);
CALL sp_open_account(@sara_c,  @bank2, @type);

SET @ali   = (SELECT MAX(account_id) FROM ACCOUNT WHERE customer_id = @ali_c);
SET @bilal = (SELECT MAX(account_id) FROM ACCOUNT WHERE customer_id = @bilal_c);
SET @sara  = (SELECT MAX(account_id) FROM ACCOUNT WHERE customer_id = @sara_c);

SET @n = (SELECT COUNT(*) FROM ACCOUNT
          WHERE account_id IN (@ali, @bilal, @sara)
            AND status = 'ACTIVE' AND account_kind = 'CUSTOMER' AND balance = 0);
CALL t_check('2. open account: 3 ACTIVE customer accounts with balance 0',
             @n = 3, CONCAT_WS(' ', 'accounts =', @ali, @bilal, @sara, 'ok =', @n));

-- =====================================================================
-- Step 3. Deposit 10,000 into Ali (A2: sp_deposit)
-- =====================================================================
CALL sp_deposit(@ali, 10000.00, CONCAT('FLOW-', @tag, '-dep'));

SET @v = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
CALL t_check('3. deposit: Ali has 10000', @v = 10000, CONCAT('Ali = ', @v));

-- =====================================================================
-- Step 4. Same-bank transfer 2,000 Ali -> Bilal (A1: sp_transfer_intra)
-- =====================================================================
SET @k_intra = CONCAT('FLOW-', @tag, '-intra');
CALL sp_transfer_intra(@ali, @bilal, 2000.00, @k_intra);
CALL sp_transfer_intra(@ali, @bilal, 2000.00, @k_intra);   -- retry: must not move again

SET @va = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
SET @vb = (SELECT balance FROM ACCOUNT WHERE account_id = @bilal);
CALL t_check('4. transfer: Ali 8000, Bilal 2000 (retry did not move money twice)',
             @va = 8000 AND @vb = 2000, CONCAT_WS(' ', 'Ali =', @va, 'Bilal =', @vb));

-- =====================================================================
-- Step 5. Inter-bank transfer 3,000 Ali (bank 1) -> Sara (bank 2)
--         (A2: sp_transfer_inter)
-- =====================================================================
SET @sara_no = (SELECT account_number FROM ACCOUNT WHERE account_id = @sara);
SET @k_inter = CONCAT('FLOW-', @tag, '-inter');
CALL sp_transfer_inter(@ali, @bank2, @sara_no, 3000.00, @k_inter);

SET @inter   = (SELECT txn_id FROM TRANSACTIONS WHERE idempotency_key = @k_inter);
SET @istatus = (SELECT status FROM TRANSACTIONS WHERE txn_id = @inter);
SET @ib      = (SELECT COUNT(*) FROM INTERBANK_TRANSFER WHERE txn_id = @inter);
SET @va      = (SELECT balance FROM ACCOUNT WHERE account_id = @ali);
CALL t_check('5. inter-bank: Ali 5000, transfer PENDING, INTERBANK_TRANSFER row saved',
             @va = 5000 AND @istatus = 'PENDING' AND @ib = 1,
             CONCAT_WS(' ', 'Ali =', @va, 'status =', @istatus, 'rows =', @ib));

-- =====================================================================
-- Step 6. Settle (A1: sp_run_settlement)
-- =====================================================================
CALL sp_run_settlement();

SET @istatus = (SELECT status            FROM TRANSACTIONS       WHERE txn_id = @inter);
SET @settle  = (SELECT settlement_txn_id FROM INTERBANK_TRANSFER WHERE txn_id = @inter);
SET @stype   = (SELECT txn_type          FROM TRANSACTIONS       WHERE txn_id = @settle);
CALL t_check('6. settle: transfer SETTLED and linked to a SETTLEMENT transaction',
             @istatus = 'SETTLED' AND @stype = 'SETTLEMENT',
             CONCAT_WS(' ', 'status =', @istatus, 'settlement txn =', @settle, @stype));

SET @vs = (SELECT balance FROM ACCOUNT WHERE account_id = @sara);
CALL t_check('6. settle: Sara (bank 2) received 3000', @vs = 3000, CONCAT('Sara = ', @vs));

-- =====================================================================
-- Step 7. Statement for Ali (B2: sp_generate_statement)
--         Period: yesterday to tomorrow, so today's lines are inside.
-- =====================================================================
CALL sp_generate_statement(@ali, CURDATE() - INTERVAL 1 DAY, CURDATE() + INTERVAL 1 DAY);

SET @stmt    = (SELECT MAX(statement_id) FROM STATEMENT WHERE account_id = @ali);
SET @opening = (SELECT opening_balance FROM STATEMENT WHERE statement_id = @stmt);
SET @closing = (SELECT closing_balance FROM STATEMENT WHERE statement_id = @stmt);
CALL t_check('7. statement: saved for Ali, opening 0, closing 5000',
             @opening = 0 AND @closing = 5000,
             CONCAT_WS(' ', 'statement =', @stmt, 'opening =', @opening, 'closing =', @closing));

-- =====================================================================
-- Step 8. Reconcile (B2: sp_run_reconciliation)
-- =====================================================================
CALL sp_run_reconciliation();

SET @recon = (SELECT MAX(recon_id) FROM RECON_RUN);
SET @disc  = (SELECT COUNT(*) FROM RECON_DISCREPANCY WHERE recon_id = @recon);
CALL t_check('8. reconcile: latest run found 0 problems',
             @recon IS NOT NULL AND @disc = 0,
             CONCAT_WS(' ', 'recon run =', @recon, 'discrepancies =', @disc));

-- =====================================================================
-- Extra checks straight on the ledger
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
            WHERE a.account_id IN (@ali, @bilal, @sara)
              AND a.balance <> (SELECT COALESCE(SUM(CASE WHEN e.direction = 'C'
                                                         THEN e.amount ELSE -e.amount END), 0)
                                FROM LEDGER_ENTRY e
                                WHERE e.account_id = a.account_id));
CALL t_check('ledger: balance column = credits - debits for the 3 test accounts',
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
