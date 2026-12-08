-- =====================================================================
-- LedgerCore v1.1 role migration regression checks
-- Run as a developer login after db/20_group_b/299_security_roles.sql
-- has been executed twice against the same disposable database.
-- =====================================================================
USE ledgercore;

DROP TEMPORARY TABLE IF EXISTS v11_role_results;
CREATE TEMPORARY TABLE v11_role_results (
    check_no INT AUTO_INCREMENT PRIMARY KEY,
    check_name VARCHAR(180),
    result VARCHAR(4),
    detail VARCHAR(255)
);

DROP PROCEDURE IF EXISTS v11_role_assert;
DELIMITER $$
CREATE PROCEDURE v11_role_assert(
    IN p_name VARCHAR(180),
    IN p_ok BOOLEAN,
    IN p_detail TEXT
)
BEGIN
    INSERT INTO v11_role_results(check_name, result, detail)
    VALUES (p_name, IF(COALESCE(p_ok, FALSE), 'PASS', 'FAIL'),
            LEFT(COALESCE(p_detail, ''), 255));
END$$
DELIMITER ;

CALL v11_role_assert(
    'role migration: customer login has the customer role',
    EXISTS (
        SELECT 1
        FROM mysql.role_edges
        WHERE FROM_USER = 'ledger_customer_role'
          AND FROM_HOST = '%'
          AND TO_USER = 'ledger_customer'
          AND TO_HOST = 'localhost'
    ),
    'customer role edge');

CALL v11_role_assert(
    'role migration: admin login has the admin role',
    EXISTS (
        SELECT 1
        FROM mysql.role_edges
        WHERE FROM_USER = 'ledger_admin_role'
          AND FROM_HOST = '%'
          AND TO_USER = 'ledger_admin'
          AND TO_HOST = 'localhost'
    ),
    'admin role edge');

CALL v11_role_assert(
    'role migration: customer default role is assigned',
    EXISTS (
        SELECT 1
        FROM mysql.default_roles
        WHERE DEFAULT_ROLE_USER = 'ledger_customer_role'
          AND DEFAULT_ROLE_HOST = '%'
          AND USER = 'ledger_customer'
          AND HOST = 'localhost'
    ),
    'customer default role');

CALL v11_role_assert(
    'customer privileges: direct admin procedures are absent',
    NOT EXISTS (
        SELECT 1
        FROM mysql.procs_priv          -- MySQL 8 has no information_schema.ROUTINE_PRIVILEGES
        WHERE Db = 'ledgercore'
          AND User = 'ledger_customer' AND Host = 'localhost'
          AND Routine_name IN (
              'sp_post_entries','sp_deposit','sp_withdraw','sp_close_account',
              'sp_review_account_request','sp_run_settlement','sp_fail_transfer',
              'sp_run_reconciliation','sp_run_scheduled_payments'
          )
    ),
    'customer login has no direct routine grants');

CALL v11_role_assert(
    'customer privileges: direct data-table privileges are absent',
    NOT EXISTS (
        SELECT 1
        FROM information_schema.TABLE_PRIVILEGES
        WHERE TABLE_SCHEMA = 'ledgercore'
          AND GRANTEE = '\'ledger_customer\'@\'localhost\''
          AND TABLE_NAME IN (
              'ACCOUNT','TRANSACTIONS','LEDGER_ENTRY','CUSTOMER','APP_SESSION',
              'ACCOUNT_REQUEST'
          )
    ),
    'customer login has no direct sensitive data grants');

CALL v11_role_assert(
    'customer privileges: request and self-service procedures are granted',
    (SELECT COUNT(*) FROM mysql.procs_priv
     WHERE Db='ledgercore'
       AND User='ledger_customer_role' AND Host='%'
       AND Routine_name IN (
           'sp_freeze_account','sp_submit_deposit_request',
           'sp_submit_withdrawal_request','sp_request_account_closure',
           'sp_request_account_unfreeze','sp_cancel_account_request'
       )) >= 6,
    'all six customer request/self-service procedures');

CALL v11_role_assert(
    'customer privileges: customer view allowlist includes account requests',
    EXISTS (
        SELECT 1
        FROM information_schema.TABLE_PRIVILEGES
        WHERE TABLE_SCHEMA='ledgercore'
          AND TABLE_NAME='v_my_account_requests'
          AND GRANTEE='\'ledger_customer_role\'@\'%\''
          AND PRIVILEGE_TYPE='SELECT'
    ),
    'v_my_account_requests remains visible');

CALL v11_role_assert(
    'admin privileges: APP_SESSION is not directly selectable',
    NOT EXISTS (
        SELECT 1
        FROM information_schema.TABLE_PRIVILEGES
        WHERE TABLE_SCHEMA='ledgercore'
          AND TABLE_NAME='APP_SESSION'
          AND GRANTEE='\'ledger_admin_role\'@\'%\''
    ),
    'admin role has no APP_SESSION grant');

CALL v11_role_assert(
    'admin privileges: CUSTOMER.password_hash is not selectable',
    NOT EXISTS (
        SELECT 1
        FROM information_schema.COLUMN_PRIVILEGES
        WHERE TABLE_SCHEMA='ledgercore'
          AND TABLE_NAME='CUSTOMER'
          AND COLUMN_NAME='password_hash'
          AND GRANTEE='\'ledger_admin_role\'@\'%\''
    )
    AND NOT EXISTS (
        SELECT 1
        FROM information_schema.TABLE_PRIVILEGES
        WHERE TABLE_SCHEMA='ledgercore'
          AND TABLE_NAME='CUSTOMER'
          AND GRANTEE='\'ledger_admin_role\'@\'%\''
    ),
    'password_hash is excluded');

SELECT check_no, result, check_name, detail
FROM v11_role_results
ORDER BY check_no;

SELECT SUM(result='PASS') AS passed,
       SUM(result='FAIL') AS failed
FROM v11_role_results;

DROP PROCEDURE v11_role_assert;
