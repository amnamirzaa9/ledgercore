-- =====================================================================
-- 299_security_roles.sql                    Owner: B1   UC18 (Phase 3)
-- ---------------------------------------------------------------------
-- Role-based access. MySQL has no row-level security, so we do it in
-- three layers:
--
--   1. Two MySQL roles
--        ledger_customer_role : may only CALL customer procedures and
--                               SELECT from the v_my_ views, plus the
--                               two public lists BANK and ACCOUNT_TYPE.
--                               No other tables.
--        ledger_admin_role    : may CALL every procedure and SELECT
--                               every table and view.
--   2. Two MySQL logins the app (or Workbench) connects with
--        ledger_customer  /  Customer#2026
--        ledger_admin     /  Admin#2026
--   3. Views and procedures filter rows by who logged in with
--      sp_log_in (fn_current_customer, fn_can_see_account in 201).
--
-- Procedures run with the rights of the person who CREATED them
-- (SQL SECURITY DEFINER, the MySQL default), so a customer can change
-- data only through our procedures, which check every rule.
--
-- Numbered 299 so it always runs LAST (after every 1xx and 2xx file).
-- It only grants procedures that exist, so it works even if some are
-- not written yet. Re-run it after adding new procedures.
--
-- Cash (sp_deposit, sp_withdraw) is handled by staff at the cash desk,
-- so customers do NOT get those; admins have EXECUTE on everything.
-- =====================================================================
USE ledgercore;

-- ---------------------------------------------------------------------
-- Views a customer may read: only their own rows (admin sees all)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_my_accounts AS
SELECT a.account_id, a.account_number, b.bank_name, t.type_name,
       a.balance, a.status, a.opened_at
FROM ACCOUNT a
JOIN BANK b         ON b.bank_id = a.bank_id
JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
WHERE a.account_kind = 'CUSTOMER'
  AND (a.customer_id = fn_current_customer() OR fn_current_role() = 'ADMIN');

CREATE OR REPLACE VIEW v_my_ledger AS
SELECT l.entry_id, l.posted_at, a.account_number, l.txn_id, tx.txn_type,
       tx.status, l.direction,
       IF(l.direction = 'C', l.amount, -l.amount) AS amount
FROM LEDGER_ENTRY l
JOIN ACCOUNT a       ON a.account_id = l.account_id
JOIN TRANSACTIONS tx ON tx.txn_id = l.txn_id
WHERE a.account_kind = 'CUSTOMER'
  AND (a.customer_id = fn_current_customer() OR fn_current_role() = 'ADMIN');

-- ---------------------------------------------------------------------
-- Roles and logins (dropped and made again, so this file can re-run)
-- ---------------------------------------------------------------------
DROP USER IF EXISTS 'ledger_customer'@'localhost', 'ledger_admin'@'localhost';
DROP ROLE IF EXISTS 'ledger_customer_role', 'ledger_admin_role';

CREATE ROLE 'ledger_customer_role', 'ledger_admin_role';

CREATE USER 'ledger_customer'@'localhost' IDENTIFIED BY 'Customer#2026';
CREATE USER 'ledger_admin'@'localhost'    IDENTIFIED BY 'Admin#2026';

GRANT 'ledger_customer_role' TO 'ledger_customer'@'localhost';
GRANT 'ledger_admin_role'    TO 'ledger_admin'@'localhost';
SET DEFAULT ROLE ALL TO 'ledger_customer'@'localhost', 'ledger_admin'@'localhost';

-- Admin: read everything, call everything (still no direct INSERT /
-- UPDATE / DELETE, so the money rules can't be skipped)
GRANT SELECT  ON ledgercore.* TO 'ledger_admin_role';
GRANT EXECUTE ON ledgercore.* TO 'ledger_admin_role';

-- Customer: the two views, and the two public lists the app shows
-- in drop-downs (bank names, account types). No private data in them.
GRANT SELECT ON ledgercore.v_my_accounts TO 'ledger_customer_role';
GRANT SELECT ON ledgercore.v_my_ledger   TO 'ledger_customer_role';
GRANT SELECT ON ledgercore.BANK          TO 'ledger_customer_role';
GRANT SELECT ON ledgercore.ACCOUNT_TYPE  TO 'ledger_customer_role';

-- Customer: only these procedures (granted one by one, if they exist)
DROP PROCEDURE IF EXISTS tmp_grant_customer_procs;
DELIMITER $$
CREATE PROCEDURE tmp_grant_customer_procs()
BEGIN
    DECLARE v_name VARCHAR(64);
    DECLARE v_done BOOLEAN DEFAULT FALSE;
    DECLARE c CURSOR FOR
        SELECT ROUTINE_NAME
        FROM information_schema.ROUTINES
        WHERE ROUTINE_SCHEMA = 'ledgercore'
          AND ROUTINE_TYPE   = 'PROCEDURE'
          AND ROUTINE_NAME IN ('sp_sign_up', 'sp_log_in', 'sp_log_out',
                               'sp_open_account',
                               'sp_transfer_intra', 'sp_transfer_inter',
                               'sp_account_history', 'sp_balance_at',
                               'sp_generate_statement',
                               'sp_find_account', 'sp_my_activity',
                               'sp_mark_activity_seen');
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = TRUE;

    OPEN c;
    grant_loop: LOOP
        FETCH c INTO v_name;
        IF v_done THEN LEAVE grant_loop; END IF;
        SET @sql = CONCAT('GRANT EXECUTE ON PROCEDURE ledgercore.', v_name,
                          ' TO ''ledger_customer_role''');
        PREPARE s FROM @sql;
        EXECUTE s;
        DEALLOCATE PREPARE s;
    END LOOP;
    CLOSE c;
END$$
DELIMITER ;

CALL tmp_grant_customer_procs();
DROP PROCEDURE tmp_grant_customer_procs;

-- What each role can do now
SHOW GRANTS FOR 'ledger_customer_role';
SHOW GRANTS FOR 'ledger_admin_role';
