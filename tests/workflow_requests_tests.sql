-- =====================================================================
-- Workflow request tests
-- Run only against a disposable ledgercore database after 210 migration.
-- Developer login required; sp_dev_login_as provides test sessions.
-- =====================================================================
USE ledgercore;

DROP TEMPORARY TABLE IF EXISTS wr_results;
CREATE TEMPORARY TABLE wr_results (
    check_no INT AUTO_INCREMENT PRIMARY KEY,
    check_name VARCHAR(180),
    result VARCHAR(4),
    detail VARCHAR(255)
);

DROP PROCEDURE IF EXISTS wr_assert;
DROP PROCEDURE IF EXISTS wr_expect_error;

DELIMITER $$
CREATE PROCEDURE wr_assert(IN p_name VARCHAR(180), IN p_ok BOOLEAN, IN p_detail TEXT)
BEGIN
    INSERT INTO wr_results(check_name,result,detail)
    VALUES(p_name,IF(COALESCE(p_ok,FALSE),'PASS','FAIL'),LEFT(COALESCE(p_detail,''),255));
END$$

CREATE PROCEDURE wr_expect_error(IN p_name VARCHAR(180), IN p_sql TEXT, IN p_expected VARCHAR(180))
BEGIN
    DECLARE v_error TEXT DEFAULT NULL;
    SET @wr_sql=p_sql;
    PREPARE wr_stmt FROM @wr_sql;
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
            GET DIAGNOSTICS CONDITION 1 v_error=MESSAGE_TEXT;
        EXECUTE wr_stmt;
    END;
    DEALLOCATE PREPARE wr_stmt;
    CALL wr_assert(p_name,v_error IS NOT NULL AND LOCATE(p_expected,v_error)>0,
        CONCAT('expected "',p_expected,'"; actual=',COALESCE(v_error,'statement unexpectedly succeeded')));
END$$
DELIMITER ;

SET @wr_tag=REPLACE(UUID(),'-','');
SET @wr_bank=(SELECT MIN(bank_id) FROM BANK);
SET @wr_type=(SELECT MIN(account_type_id) FROM ACCOUNT_TYPE WHERE type_name <> 'SYSTEM');
SET @wr_cash=fn_bank_account(@wr_bank,'CASH');

INSERT INTO CUSTOMER(full_name,email,password_hash,role)
VALUES(CONCAT('WR Customer ',@wr_tag),CONCAT('wr-',@wr_tag,'@test.invalid'),SHA2('test',256),'CUSTOMER');
SET @wr_customer=LAST_INSERT_ID();
INSERT INTO CUSTOMER(full_name,email,password_hash,role)
VALUES(CONCAT('WR Other ',@wr_tag),CONCAT('wr-other-',@wr_tag,'@test.invalid'),SHA2('test',256),'CUSTOMER');
SET @wr_other=LAST_INSERT_ID();
INSERT INTO CUSTOMER(full_name,email,password_hash,role)
VALUES(CONCAT('WR Admin ',@wr_tag),CONCAT('wr-admin-',@wr_tag,'@test.invalid'),SHA2('test',256),'ADMIN');
SET @wr_admin=LAST_INSERT_ID();

CALL sp_open_account(@wr_customer,@wr_bank,@wr_type);
SET @wr_account=(SELECT account_id FROM ACCOUNT WHERE customer_id=@wr_customer ORDER BY account_id DESC LIMIT 1);

CALL sp_dev_login_as(@wr_customer);
CALL sp_submit_deposit_request(@wr_account,100.00,CONCAT('WR-D-',@wr_tag));
SET @wr_deposit=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-D-',@wr_tag));
CALL wr_expect_error('deposit: duplicate request key is rejected',
    'CALL sp_submit_deposit_request(@wr_account,100.00,CONCAT(''WR-D-'',@wr_tag))',
    'idempotency key was already used');
CALL wr_expect_error('deposit: customer cannot call direct deposit',
    'CALL sp_deposit(@wr_account,10.00,CONCAT(''WR-DIRECT-D-'',@wr_tag))',
    'submit a deposit request');
CALL wr_assert('deposit: customer submission remains PENDING',
    (SELECT status='PENDING' FROM ACCOUNT_REQUEST WHERE request_id=@wr_deposit)
    AND (SELECT balance=0 FROM ACCOUNT WHERE account_id=@wr_account),
    'request is pending and balance is unchanged');

CALL wr_expect_error('deposit: customer cannot approve own request',
    'CALL sp_review_account_request(@wr_deposit,''APPROVE'',NULL)',
    'Admin approval is required');

CALL sp_dev_login_as(@wr_other);
CALL wr_expect_error('deposit: other customer cannot submit to another account',
    'CALL sp_submit_deposit_request(@wr_account,10.00,CONCAT(''WR-X-'',@wr_tag))',
    'own accounts');
CALL wr_expect_error('freeze: customer cannot freeze another customer account',
    'CALL sp_freeze_account(@wr_account)',
    'own account');
CALL sp_dev_login_as(@wr_customer);
CALL sp_freeze_account(@wr_account);
CALL wr_assert('freeze: customer freezes own account',
    (SELECT status='FROZEN' FROM ACCOUNT WHERE account_id=@wr_account),
    'status=FROZEN');
CALL wr_expect_error('deposit: frozen account rejects request',
    'CALL sp_submit_deposit_request(@wr_account,10.00,CONCAT(''WR-FROZEN-D-'',@wr_tag))',
    'not ACTIVE');
CALL sp_request_account_unfreeze(@wr_account,CONCAT('WR-U-EARLY-',@wr_tag));
SET @wr_unfreeze_early=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-U-EARLY-',@wr_tag));
CALL sp_dev_login_as(@wr_admin);
CALL sp_review_account_request(@wr_unfreeze_early,'APPROVE',NULL);
CALL wr_assert('unfreeze: approved request activates frozen account',
    (SELECT status='ACTIVE' FROM ACCOUNT WHERE account_id=@wr_account),
    'status=ACTIVE');
CALL sp_dev_login_as(@wr_admin);
CALL wr_expect_error('review: NULL action is rejected by admin',
    'CALL sp_review_account_request(@wr_deposit,NULL,NULL)',
    'Action must be APPROVE or REJECT');
CALL sp_review_account_request(@wr_deposit,'APPROVE',NULL);
SET @wr_txn=(SELECT txn_id FROM ACCOUNT_REQUEST WHERE request_id=@wr_deposit);
CALL wr_assert('deposit: first admin approval posts exactly once',
    (SELECT balance=100.00 FROM ACCOUNT WHERE account_id=@wr_account)
    AND (SELECT status='APPROVED' FROM ACCOUNT_REQUEST WHERE request_id=@wr_deposit)
    AND (SELECT COUNT(*)=2 FROM LEDGER_ENTRY WHERE txn_id=@wr_txn)
    AND (SELECT SUM(IF(direction='D',amount,0))=
                 SUM(IF(direction='C',amount,0))
         FROM LEDGER_ENTRY WHERE txn_id=@wr_txn),
    CONCAT('txn_id=',@wr_txn,'; balance=100'));

CALL wr_expect_error('deposit: repeated approval is rejected',
    'CALL sp_review_account_request(@wr_deposit,''APPROVE'',NULL)',
    'no longer PENDING');
CALL wr_assert('deposit: repeated approval does not duplicate ledger',
    (SELECT COUNT(*)=2 FROM LEDGER_ENTRY WHERE txn_id=@wr_txn)
    AND (SELECT SUM(IF(direction='D',amount,0))=
                 SUM(IF(direction='C',amount,0))
         FROM LEDGER_ENTRY WHERE txn_id=@wr_txn)
    AND (SELECT balance=100.00 FROM ACCOUNT WHERE account_id=@wr_account),
    'balance remains 100');

CALL sp_dev_login_as(@wr_customer);
CALL sp_submit_withdrawal_request(@wr_account,30.00,CONCAT('WR-W-',@wr_tag));
SET @wr_withdrawal=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-W-',@wr_tag));
CALL sp_submit_withdrawal_request(@wr_account,1000.00,CONCAT('WR-W-BAD-',@wr_tag));
SET @wr_bad_withdrawal=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-W-BAD-',@wr_tag));
CALL wr_assert('withdrawal: submission does not reserve or reject above-current balance',
    (SELECT status='PENDING' FROM ACCOUNT_REQUEST WHERE request_id=@wr_bad_withdrawal),
    'request remains PENDING');
CALL wr_expect_error('withdrawal: customer cannot call direct withdrawal',
    'CALL sp_withdraw(@wr_account,10.00,CONCAT(''WR-DIRECT-W-'',@wr_tag))',
    'submit a withdrawal request');
CALL wr_expect_error('close: customer cannot directly close account',
    'CALL sp_close_account(@wr_account)',
    'submit an account closure request');

CALL sp_dev_login_as(@wr_admin);
CALL sp_review_account_request(@wr_withdrawal,'APPROVE',NULL);
SET @wr_txn3=(SELECT txn_id FROM ACCOUNT_REQUEST WHERE request_id=@wr_withdrawal);
CALL wr_assert('withdrawal: approval posts once',
    (SELECT balance=70.00 FROM ACCOUNT WHERE account_id=@wr_account)
    AND (SELECT status='APPROVED' FROM ACCOUNT_REQUEST WHERE request_id=@wr_withdrawal)
    AND (SELECT COUNT(*)=2 FROM LEDGER_ENTRY WHERE txn_id=@wr_txn3)
    AND (SELECT SUM(IF(direction='D',amount,0))=
                 SUM(IF(direction='C',amount,0))
         FROM LEDGER_ENTRY WHERE txn_id=@wr_txn3),
    'balance is 70');

CALL sp_dev_login_as(@wr_admin);
CALL sp_review_account_request(@wr_bad_withdrawal,'APPROVE',NULL);
CALL wr_assert('withdrawal: insufficient funds at approval rejects safely',
    (SELECT status='REJECTED' AND reason='Insufficient funds at approval'
     FROM ACCOUNT_REQUEST WHERE request_id=@wr_bad_withdrawal)
    AND (SELECT balance=70.00 FROM ACCOUNT WHERE account_id=@wr_account),
    'request rejected and balance unchanged');

CALL sp_dev_login_as(@wr_customer);
CALL sp_submit_withdrawal_request(@wr_account,70.00,CONCAT('WR-MULTI-A-',@wr_tag));
SET @wr_multi_a=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-MULTI-A-',@wr_tag));
CALL sp_submit_withdrawal_request(@wr_account,60.00,CONCAT('WR-MULTI-B-',@wr_tag));
SET @wr_multi_b=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-MULTI-B-',@wr_tag));
CALL sp_dev_login_as(@wr_admin);
CALL sp_review_account_request(@wr_multi_a,'APPROVE',NULL);
CALL sp_review_account_request(@wr_multi_b,'APPROVE',NULL);
CALL wr_assert('withdrawal: multiple pending requests cannot overdraw',
    (SELECT balance=0.00 FROM ACCOUNT WHERE account_id=@wr_account)
    AND (SELECT status='APPROVED' FROM ACCOUNT_REQUEST WHERE request_id=@wr_multi_a)
    AND (SELECT status='REJECTED' AND reason='Insufficient funds at approval'
         FROM ACCOUNT_REQUEST WHERE request_id=@wr_multi_b),
    'only the first approved request posts');

CALL sp_dev_login_as(@wr_customer);
CALL sp_submit_deposit_request(@wr_account,50.00,CONCAT('WR-R-',@wr_tag));
SET @wr_reject=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-R-',@wr_tag));
CALL sp_dev_login_as(@wr_admin);
CALL sp_review_account_request(@wr_reject,'REJECT','Test rejection');
CALL wr_assert('rejection: balance unchanged',
    (SELECT balance=0.00 FROM ACCOUNT WHERE account_id=@wr_account)
    AND (SELECT status='REJECTED' AND reason='Test rejection' FROM ACCOUNT_REQUEST WHERE request_id=@wr_reject),
    'rejected request is auditable');

CALL sp_dev_login_as(@wr_customer);
CALL sp_submit_deposit_request(@wr_account,25.00,CONCAT('WR-CANCEL-',@wr_tag));
SET @wr_cancel=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-CANCEL-',@wr_tag));
CALL sp_cancel_account_request(@wr_cancel);
CALL wr_assert('cancellation: customer can cancel own PENDING request',
    (SELECT status='CANCELLED'
            AND cancelled_by=@wr_customer
            AND cancelled_at IS NOT NULL
     FROM ACCOUNT_REQUEST WHERE request_id=@wr_cancel),
    'status=CANCELLED');
CALL sp_dev_login_as(@wr_admin);
CALL wr_expect_error('cancellation: admin cannot approve cancelled request',
    'CALL sp_review_account_request(@wr_cancel,''APPROVE'',NULL)',
    'no longer PENDING');
CALL sp_dev_login_as(@wr_other);
CALL wr_expect_error('cancellation: customer cannot cancel another customer request',
    'CALL sp_cancel_account_request(@wr_deposit)',
    'own requests');
CALL sp_dev_login_as(NULL);
CALL wr_expect_error('request: unauthenticated session cannot submit',
    'CALL sp_submit_deposit_request(@wr_account,10.00,CONCAT(''WR-NONE-'',@wr_tag))',
    'Only customers');
CALL wr_expect_error('withdrawal: unauthenticated session cannot submit',
    'CALL sp_submit_withdrawal_request(@wr_account,10.00,CONCAT(''WR-NONE-W-'',@wr_tag))',
    'Only customers');
CALL wr_expect_error('cancellation: unauthenticated session cannot cancel',
    'CALL sp_cancel_account_request(@wr_deposit)',
    'Only customers');
CALL wr_expect_error('approval: unauthenticated session cannot approve',
    'CALL sp_review_account_request(@wr_deposit,''APPROVE'',NULL)',
    'Admin approval is required');
-- Not logged in: the procedure checks the admin session before the action,
-- so the session message wins (the admin case is tested above).
CALL wr_expect_error('review: NULL action without a session is refused',
    'CALL sp_review_account_request(@wr_deposit,NULL,NULL)',
    'Admin approval is required');
CALL wr_expect_error('rejection: unauthenticated session cannot reject',
    'CALL sp_review_account_request(@wr_deposit,''REJECT'',''test'')',
    'Admin approval is required');
CALL wr_expect_error('session: NULL customer ID cannot submit',
    'CALL sp_submit_deposit_request(@wr_account,10.00,CONCAT(''WR-NULL-CUSTOMER-'',@wr_tag))',
    'Only customers');

CALL sp_dev_login_as(@wr_customer);
CALL wr_expect_error('closure: non-customer account is rejected',
    'CALL sp_request_account_closure(@wr_cash,CONCAT(''WR-CASH-CLOSE-'',@wr_tag))',
    'Only customer accounts');
CALL wr_expect_error('unfreeze: non-customer account is rejected',
    'CALL sp_request_account_unfreeze(@wr_cash,CONCAT(''WR-CASH-UNFREEZE-'',@wr_tag))',
    'Only customer accounts');

CALL sp_dev_login_as(@wr_customer);
CALL wr_expect_error('unfreeze: active account rejects request',
    'CALL sp_request_account_unfreeze(@wr_account,CONCAT(''WR-U-BAD-'',@wr_tag))',
    'Only FROZEN accounts');
CALL sp_dev_login_as(NULL);
CALL sp_freeze_account(@wr_account);
CALL sp_dev_login_as(@wr_customer);
CALL sp_request_account_unfreeze(@wr_account,CONCAT('WR-U-',@wr_tag));
SET @wr_unfreeze=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-U-',@wr_tag));
CALL sp_dev_login_as(@wr_admin);
CALL sp_review_account_request(@wr_unfreeze,'APPROVE',NULL);
CALL wr_assert('unfreeze: only approved request activates account',
    (SELECT status='ACTIVE' FROM ACCOUNT WHERE account_id=@wr_account),
    'status=ACTIVE');

CALL sp_dev_login_as(@wr_customer);
CALL sp_dev_login_as(@wr_admin);
CALL sp_deposit(@wr_account,25.00,CONCAT('WR-CLOSE-BALANCE-',@wr_tag));
CALL sp_dev_login_as(@wr_customer);
CALL wr_expect_error('closure: outstanding balance blocks request',
    'CALL sp_request_account_closure(@wr_account,CONCAT(''WR-C-BAD-'',@wr_tag))',
    'balance is not zero');

CALL sp_submit_withdrawal_request(@wr_account,25.00,CONCAT('WR-C-W-',@wr_tag));
SET @wr_close_withdrawal=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-C-W-',@wr_tag));
CALL sp_dev_login_as(@wr_admin);
CALL sp_review_account_request(@wr_close_withdrawal,'APPROVE',NULL);

CALL sp_dev_login_as(@wr_customer);
CALL sp_request_account_closure(@wr_account,CONCAT('WR-C-',@wr_tag));
SET @wr_closure=(SELECT request_id FROM ACCOUNT_REQUEST WHERE idempotency_key=CONCAT('WR-C-',@wr_tag));
CALL sp_dev_login_as(@wr_admin);
CALL sp_review_account_request(@wr_closure,'APPROVE',NULL);
CALL wr_assert('closure: admin approval closes zero-balance account',
    (SELECT status='CLOSED' FROM ACCOUNT WHERE account_id=@wr_account)
    AND (SELECT status='APPROVED' FROM ACCOUNT_REQUEST WHERE request_id=@wr_closure),
    'status=CLOSED');

-- Manual MySQL multi-session checks:
-- 1. Open two sessions logged in as the same admin and approve the same PENDING
--    request concurrently. Exactly one approval should post; the other should
--    receive 'Request is no longer PENDING'.
-- 2. Open customer cancellation and admin approval sessions on the same PENDING
--    request. The request row lock determines the winner; approval after
--    cancellation receives 'no longer PENDING', cancellation after approval
--    receives 'Only PENDING requests can be cancelled'.
-- 3. Create two PENDING withdrawals and approve them concurrently. The account
--    row lock allows only the sufficient first approval to post; a later
--    insufficient approval is automatically REJECTED.

SELECT check_no,result,check_name,detail FROM wr_results ORDER BY check_no;
SELECT SUM(result='PASS') AS passed,SUM(result='FAIL') AS failed FROM wr_results;
