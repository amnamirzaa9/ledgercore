-- Optional LedgerCore demonstration dataset.
-- Run only after schema/procedure setup, as a developer DB login, on a
-- fresh local demo database with no test/customer data. This script writes
-- persistent data and calls global settlement; do not run it concurrently.
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_lc_demo_v1_load_sample_data;

DELIMITER $$

CREATE PROCEDURE sp_lc_demo_v1_load_sample_data()
main_block: BEGIN
    DECLARE v_done BOOLEAN DEFAULT FALSE;
    DECLARE v_customer_id INT;
    DECLARE v_bank_id INT;
    DECLARE v_type_id INT;
    DECLARE v_account_id INT;
    DECLARE v_account_count INT;
    DECLARE v_maya_savings INT;
    DECLARE v_maya_current INT;
    DECLARE v_omar_savings INT;
    DECLARE v_zara_savings INT;
    DECLARE v_hamza_savings INT;
    DECLARE v_noor_current INT;
    DECLARE v_amina_savings INT;
    DECLARE v_omar_account_number CHAR(16);
    DECLARE v_hamza_account_number CHAR(16);
    DECLARE v_mcb_bank_id INT;
    DECLARE v_ubl_bank_id INT;
    DECLARE v_demo_customer_count INT DEFAULT 0;
    DECLARE v_demo_transaction_count INT DEFAULT 0;
    DECLARE v_admin_session BOOLEAN DEFAULT FALSE;

    DECLARE account_cursor CURSOR FOR
        SELECT c.customer_id, b.bank_id, t.account_type_id
        FROM (
            SELECT 'maya.rafiq@demo.invalid' AS email, 'HBL' AS bank_code, 'SAVINGS' AS type_name
            UNION ALL SELECT 'maya.rafiq@demo.invalid', 'HBL', 'CURRENT'
            UNION ALL SELECT 'omar.shah@demo.invalid', 'MCB', 'SAVINGS'
            UNION ALL SELECT 'zara.noor@demo.invalid', 'UBL', 'SAVINGS'
            UNION ALL SELECT 'hamza.ali@demo.invalid', 'UBL', 'SAVINGS'
            UNION ALL SELECT 'noor.siddiqui@demo.invalid', 'HBL', 'CURRENT'
            UNION ALL SELECT 'amina.saleh@demo.invalid', 'HBL', 'SAVINGS'
        ) AS wanted
        JOIN CUSTOMER c ON c.email = wanted.email
        JOIN BANK b ON b.bank_code = wanted.bank_code
        JOIN ACCOUNT_TYPE t ON t.type_name = wanted.type_name
        ORDER BY wanted.email, wanted.bank_code, wanted.type_name;

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = TRUE;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        IF v_admin_session THEN
            CALL sp_log_out();
        END IF;
        RESIGNAL;
    END;

    IF DATABASE() <> 'ledgercore' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Sample loader requires the ledgercore database';
    END IF;

    IF SUBSTRING_INDEX(USER(), '@', 1) IN ('ledger_customer', 'ledger_admin') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Run the sample loader as a developer database login, not an app login';
    END IF;

    IF (SELECT COUNT(*) FROM information_schema.ROUTINES
        WHERE ROUTINE_SCHEMA = 'ledgercore'
          AND ROUTINE_TYPE = 'PROCEDURE'
          AND ROUTINE_NAME IN (
              'sp_sign_up', 'sp_open_account', 'sp_deposit', 'sp_withdraw',
              'sp_transfer_intra', 'sp_transfer_inter', 'sp_run_settlement',
              'sp_generate_statement'
          )) <> 8
       OR NOT EXISTS (
           SELECT 1 FROM information_schema.VIEWS
           WHERE TABLE_SCHEMA = 'ledgercore'
             AND TABLE_NAME = 'v_account_balance'
       )
       OR (SELECT COUNT(*) FROM information_schema.TABLES
           WHERE TABLE_SCHEMA = 'ledgercore'
             AND TABLE_NAME IN (
                 'APP_SESSION', 'STATEMENT', 'STATEMENT_LINE',
                 'RECON_RUN', 'RECON_DISCREPANCY'
             )) <> 5 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Load the required Group A and Group B procedures, view, and report tables first';
    END IF;

    IF EXISTS (SELECT 1 FROM APP_SESSION) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Log out all app sessions before loading sample data';
    END IF;

    IF (SELECT COUNT(*) FROM BANK WHERE bank_code IN ('HBL', 'MCB', 'UBL')) <> 3
       OR (SELECT COUNT(*) FROM ACCOUNT_TYPE WHERE type_name IN ('SAVINGS', 'CURRENT')) <> 2
       OR EXISTS (
           SELECT 1
           FROM BANK b
           WHERE b.bank_code IN ('HBL', 'MCB', 'UBL')
             AND (
                 NOT EXISTS (
                     SELECT 1 FROM ACCOUNT a
                     WHERE a.bank_id = b.bank_id
                       AND a.account_kind = 'CASH'
                       AND a.status = 'ACTIVE'
                 )
                 OR NOT EXISTS (
                     SELECT 1 FROM ACCOUNT a
                     WHERE a.bank_id = b.bank_id
                       AND a.account_kind = 'CLEARING'
                       AND a.status = 'ACTIVE'
                 )
             )
       ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Required seeded banks, customer account types, or active system accounts are missing';
    END IF;

    SELECT COUNT(*) INTO v_demo_customer_count
    FROM CUSTOMER
    WHERE email IN (
        'maya.rafiq@demo.invalid',
        'omar.shah@demo.invalid',
        'zara.noor@demo.invalid',
        'hamza.ali@demo.invalid',
        'noor.siddiqui@demo.invalid',
        'amina.saleh@demo.invalid'
    );
    SELECT COUNT(*) INTO v_demo_transaction_count
    FROM TRANSACTIONS
    WHERE idempotency_key LIKE 'LC-DEMO-v1-%';

    IF (v_demo_customer_count > 0 AND v_demo_transaction_count = 0)
       OR (v_demo_customer_count = 0 AND v_demo_transaction_count > 0) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Reserved demo records exist without a transaction marker; inspect or rebuild the demo database before loading';
    END IF;

    IF EXISTS (
        SELECT 1 FROM CUSTOMER
        WHERE email NOT IN (
            'admin@ledgercore.pk',
            'maya.rafiq@demo.invalid',
            'omar.shah@demo.invalid',
            'zara.noor@demo.invalid',
            'hamza.ali@demo.invalid',
            'noor.siddiqui@demo.invalid',
            'amina.saleh@demo.invalid'
        )
    ) OR EXISTS (
        SELECT 1 FROM ACCOUNT
        WHERE account_kind = 'CUSTOMER'
          AND customer_id NOT IN (
              SELECT customer_id FROM CUSTOMER
              WHERE email IN (
                  'maya.rafiq@demo.invalid',
                  'omar.shah@demo.invalid',
                  'zara.noor@demo.invalid',
                  'hamza.ali@demo.invalid',
                  'noor.siddiqui@demo.invalid',
                  'amina.saleh@demo.invalid'
              )
          )
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Non-demo customer data exists; use a separate fresh database for the demonstration dataset';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM TRANSACTIONS t
        WHERE t.idempotency_key NOT IN (
            'LC-DEMO-v1-MAYA-SAVINGS-DEPOSIT',
            'LC-DEMO-v1-MAYA-CURRENT-DEPOSIT',
            'LC-DEMO-v1-OMAR-DEPOSIT',
            'LC-DEMO-v1-OMAR-WITHDRAWAL',
            'LC-DEMO-v1-ZARA-DEPOSIT',
            'LC-DEMO-v1-MAYA-INTRA',
            'LC-DEMO-v1-MAYA-TO-OMAR',
            'LC-DEMO-v1-MAYA-TO-HAMZA'
        )
          AND NOT EXISTS (
              SELECT 1
              FROM INTERBANK_TRANSFER i
              WHERE i.settlement_txn_id = t.txn_id
                AND i.txn_id IN (
                    SELECT txn_id FROM TRANSACTIONS
                    WHERE idempotency_key IN (
                        'LC-DEMO-v1-MAYA-TO-OMAR',
                        'LC-DEMO-v1-MAYA-TO-HAMZA'
                    )
                )
          )
          AND NOT EXISTS (
              SELECT 1
              FROM TRANSACTIONS sample_transfer
              WHERE sample_transfer.idempotency_key IN (
                  'LC-DEMO-v1-MAYA-TO-OMAR',
                  'LC-DEMO-v1-MAYA-TO-HAMZA'
              )
                AND t.idempotency_key =
                    CONCAT('CREDIT-', sample_transfer.txn_id)
          )
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Unrelated transactions exist; sample loader will not run global settlement';
    END IF;

    IF EXISTS (
        SELECT 1 FROM TRANSACTIONS
        WHERE idempotency_key LIKE 'LC-DEMO-v1-%'
          AND idempotency_key NOT IN (
              'LC-DEMO-v1-MAYA-SAVINGS-DEPOSIT',
              'LC-DEMO-v1-MAYA-CURRENT-DEPOSIT',
              'LC-DEMO-v1-OMAR-DEPOSIT',
              'LC-DEMO-v1-OMAR-WITHDRAWAL',
              'LC-DEMO-v1-ZARA-DEPOSIT',
              'LC-DEMO-v1-MAYA-INTRA',
              'LC-DEMO-v1-MAYA-TO-OMAR',
              'LC-DEMO-v1-MAYA-TO-HAMZA'
          )
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Unexpected transaction uses the reserved demo idempotency prefix';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM STATEMENT s
        JOIN ACCOUNT a ON a.account_id = s.account_id
        LEFT JOIN CUSTOMER c ON c.customer_id = a.customer_id
        WHERE c.customer_id IS NULL
           OR c.email NOT IN (
                  'maya.rafiq@demo.invalid',
                  'omar.shah@demo.invalid',
                  'zara.noor@demo.invalid',
                  'hamza.ali@demo.invalid',
                  'noor.siddiqui@demo.invalid',
                  'amina.saleh@demo.invalid'
              )
           OR s.period_start <> '2000-01-01'
           OR s.period_end <> '2099-12-31'
    ) OR EXISTS (SELECT 1 FROM RECON_RUN) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Existing statement or reconciliation test data found; use a separate fresh database for the demonstration dataset';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM SCHEDULED_PAYMENT s
        JOIN ACCOUNT fa ON fa.account_id = s.from_account_id
        LEFT JOIN CUSTOMER fc ON fc.customer_id = fa.customer_id
        JOIN ACCOUNT ta ON ta.account_id = s.to_account_id
        LEFT JOIN CUSTOMER tc ON tc.customer_id = ta.customer_id
        WHERE fc.customer_id IS NULL
           OR tc.customer_id IS NULL
           OR fc.email <> 'maya.rafiq@demo.invalid'
           OR tc.email <> 'amina.saleh@demo.invalid'
           OR s.amount <> 1500.00
           OR s.frequency <> 'MONTHLY'
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Unrelated scheduled payments exist; use a separate fresh database for the demonstration dataset';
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
            SET MESSAGE_TEXT = 'Sample loader requires a balanced ledger and matching cached balances';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM (
            SELECT 'Maya Rafiq' AS full_name, 'maya.rafiq@demo.invalid' AS email
            UNION ALL SELECT 'Omar Shah', 'omar.shah@demo.invalid'
            UNION ALL SELECT 'Zara Noor', 'zara.noor@demo.invalid'
            UNION ALL SELECT 'Hamza Ali', 'hamza.ali@demo.invalid'
            UNION ALL SELECT 'Noor Siddiqui', 'noor.siddiqui@demo.invalid'
            UNION ALL SELECT 'Amina Saleh', 'amina.saleh@demo.invalid'
        ) AS wanted
        JOIN CUSTOMER c ON c.email = wanted.email
        WHERE c.full_name <> wanted.full_name
           OR c.role <> 'CUSTOMER'
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'A reserved demo email belongs to a different customer; no customer will be changed';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM (
            SELECT 'maya.rafiq@demo.invalid' AS email, 'HBL' AS bank_code, 'SAVINGS' AS type_name
            UNION ALL SELECT 'maya.rafiq@demo.invalid', 'HBL', 'CURRENT'
            UNION ALL SELECT 'omar.shah@demo.invalid', 'MCB', 'SAVINGS'
            UNION ALL SELECT 'zara.noor@demo.invalid', 'UBL', 'SAVINGS'
            UNION ALL SELECT 'hamza.ali@demo.invalid', 'UBL', 'SAVINGS'
            UNION ALL SELECT 'noor.siddiqui@demo.invalid', 'HBL', 'CURRENT'
            UNION ALL SELECT 'amina.saleh@demo.invalid', 'HBL', 'SAVINGS'
        ) AS wanted
        JOIN CUSTOMER c ON c.email = wanted.email
        JOIN BANK b ON b.bank_code = wanted.bank_code
        JOIN ACCOUNT_TYPE t ON t.type_name = wanted.type_name
        JOIN ACCOUNT a
          ON a.customer_id = c.customer_id
         AND a.bank_id = b.bank_id
         AND a.account_type_id = t.account_type_id
        GROUP BY wanted.email, wanted.bank_code, wanted.type_name
        HAVING COUNT(*) > 1
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'A reserved demo customer has duplicate accounts for a bank/type; no account will be changed';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM (
            SELECT 'maya.rafiq@demo.invalid' AS email, 'HBL' AS bank_code, 'SAVINGS' AS type_name
            UNION ALL SELECT 'maya.rafiq@demo.invalid', 'HBL', 'CURRENT'
            UNION ALL SELECT 'omar.shah@demo.invalid', 'MCB', 'SAVINGS'
            UNION ALL SELECT 'zara.noor@demo.invalid', 'UBL', 'SAVINGS'
            UNION ALL SELECT 'hamza.ali@demo.invalid', 'UBL', 'SAVINGS'
            UNION ALL SELECT 'noor.siddiqui@demo.invalid', 'HBL', 'CURRENT'
            UNION ALL SELECT 'amina.saleh@demo.invalid', 'HBL', 'SAVINGS'
        ) AS wanted
        JOIN CUSTOMER c ON c.email = wanted.email
        JOIN BANK b ON b.bank_code = wanted.bank_code
        JOIN ACCOUNT_TYPE t ON t.type_name = wanted.type_name
        JOIN ACCOUNT a
          ON a.customer_id = c.customer_id
         AND a.bank_id = b.bank_id
         AND a.account_type_id = t.account_type_id
        WHERE a.status <> 'ACTIVE'
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'A reserved demo account has an incompatible status; no account will be changed';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM CUSTOMER WHERE email = 'maya.rafiq@demo.invalid') THEN
        CALL sp_sign_up('Maya Rafiq', 'maya.rafiq@demo.invalid', NULL, 'LedgerDemo#2026');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM CUSTOMER WHERE email = 'omar.shah@demo.invalid') THEN
        CALL sp_sign_up('Omar Shah', 'omar.shah@demo.invalid', NULL, 'LedgerDemo#2026');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM CUSTOMER WHERE email = 'zara.noor@demo.invalid') THEN
        CALL sp_sign_up('Zara Noor', 'zara.noor@demo.invalid', NULL, 'LedgerDemo#2026');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM CUSTOMER WHERE email = 'hamza.ali@demo.invalid') THEN
        CALL sp_sign_up('Hamza Ali', 'hamza.ali@demo.invalid', NULL, 'LedgerDemo#2026');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM CUSTOMER WHERE email = 'noor.siddiqui@demo.invalid') THEN
        CALL sp_sign_up('Noor Siddiqui', 'noor.siddiqui@demo.invalid', NULL, 'LedgerDemo#2026');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM CUSTOMER WHERE email = 'amina.saleh@demo.invalid') THEN
        CALL sp_sign_up('Amina Saleh', 'amina.saleh@demo.invalid', NULL, 'LedgerDemo#2026');
    END IF;

    -- Money procedures require a valid authenticated role on this connection.
    -- Use the seeded demo administrator for setup, then always close that session.
    CALL sp_log_in('admin@ledgercore.pk', 'Admin#2026');
    SET v_admin_session = TRUE;

    OPEN account_cursor;
    account_loop: LOOP
        FETCH account_cursor INTO v_customer_id, v_bank_id, v_type_id;
        IF v_done THEN
            LEAVE account_loop;
        END IF;

        SELECT COUNT(*), COALESCE(MAX(account_id), 0)
          INTO v_account_count, v_account_id
        FROM ACCOUNT
        WHERE customer_id = v_customer_id
          AND bank_id = v_bank_id
          AND account_type_id = v_type_id;

        IF v_account_count = 0 THEN
            CALL sp_open_account(v_customer_id, v_bank_id, v_type_id);
        ELSEIF v_account_count <> 1 THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Unexpected duplicate account for a reserved demo customer';
        ELSEIF NOT EXISTS (
            SELECT 1 FROM ACCOUNT
            WHERE account_id = v_account_id
              AND account_kind = 'CUSTOMER'
        ) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Reserved demo account is not a customer account';
        END IF;
    END LOOP;
    CLOSE account_cursor;

    SELECT
        MAX(CASE WHEN c.email = 'maya.rafiq@demo.invalid'
                  AND b.bank_code = 'HBL' AND t.type_name = 'SAVINGS'
                 THEN a.account_id END),
        MAX(CASE WHEN c.email = 'maya.rafiq@demo.invalid'
                  AND b.bank_code = 'HBL' AND t.type_name = 'CURRENT'
                 THEN a.account_id END),
        MAX(CASE WHEN c.email = 'omar.shah@demo.invalid'
                  AND b.bank_code = 'MCB' AND t.type_name = 'SAVINGS'
                 THEN a.account_id END),
        MAX(CASE WHEN c.email = 'zara.noor@demo.invalid'
                  AND b.bank_code = 'UBL' AND t.type_name = 'SAVINGS'
                 THEN a.account_id END),
        MAX(CASE WHEN c.email = 'hamza.ali@demo.invalid'
                  AND b.bank_code = 'UBL' AND t.type_name = 'SAVINGS'
                 THEN a.account_id END),
        MAX(CASE WHEN c.email = 'noor.siddiqui@demo.invalid'
                  AND b.bank_code = 'HBL' AND t.type_name = 'CURRENT'
                 THEN a.account_id END),
        MAX(CASE WHEN c.email = 'amina.saleh@demo.invalid'
                  AND b.bank_code = 'HBL' AND t.type_name = 'SAVINGS'
                 THEN a.account_id END)
      INTO v_maya_savings, v_maya_current, v_omar_savings, v_zara_savings,
           v_hamza_savings, v_noor_current, v_amina_savings
    FROM ACCOUNT a
    JOIN CUSTOMER c ON c.customer_id = a.customer_id
    JOIN BANK b ON b.bank_id = a.bank_id
    JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
    WHERE c.email IN (
        'maya.rafiq@demo.invalid',
        'omar.shah@demo.invalid',
        'zara.noor@demo.invalid',
        'hamza.ali@demo.invalid',
        'noor.siddiqui@demo.invalid',
        'amina.saleh@demo.invalid'
    );

    IF v_maya_savings IS NULL OR v_maya_current IS NULL OR v_omar_savings IS NULL
       OR v_zara_savings IS NULL OR v_hamza_savings IS NULL
       OR v_noor_current IS NULL OR v_amina_savings IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Could not resolve every reserved demo account';
    END IF;

    SELECT bank_id INTO v_mcb_bank_id FROM BANK WHERE bank_code = 'MCB';
    SELECT bank_id INTO v_ubl_bank_id FROM BANK WHERE bank_code = 'UBL';
    SELECT account_number INTO v_omar_account_number
    FROM ACCOUNT WHERE account_id = v_omar_savings;
    SELECT account_number INTO v_hamza_account_number
    FROM ACCOUNT WHERE account_id = v_hamza_savings;

    CALL sp_deposit(v_maya_savings, 100000.00, 'LC-DEMO-v1-MAYA-SAVINGS-DEPOSIT');
    CALL sp_deposit(v_maya_current, 12000.00, 'LC-DEMO-v1-MAYA-CURRENT-DEPOSIT');
    CALL sp_deposit(v_omar_savings, 50000.00, 'LC-DEMO-v1-OMAR-DEPOSIT');
    CALL sp_withdraw(v_omar_savings, 5000.00, 'LC-DEMO-v1-OMAR-WITHDRAWAL');
    CALL sp_deposit(v_zara_savings, 10000.00, 'LC-DEMO-v1-ZARA-DEPOSIT');

    CALL sp_transfer_intra(
        v_maya_savings, v_maya_current, 5000.00, 'LC-DEMO-v1-MAYA-INTRA'
    );
    CALL sp_transfer_inter(
        v_maya_savings, v_mcb_bank_id, v_omar_account_number,
        25000.00, 'LC-DEMO-v1-MAYA-TO-OMAR'
    );
    CALL sp_transfer_inter(
        v_maya_savings, v_ubl_bank_id, v_hamza_account_number,
        1000.00, 'LC-DEMO-v1-MAYA-TO-HAMZA'
    );

    -- Settlement is global; the preflight permits only these sample keys.
    CALL sp_run_settlement();

    -- Future-dated schedule data is configuration, not a posted transaction.
    IF NOT EXISTS (
        SELECT 1 FROM SCHEDULED_PAYMENT
        WHERE from_account_id = v_maya_current
          AND to_account_id = v_amina_savings
          AND frequency = 'MONTHLY'
    ) THEN
        INSERT INTO SCHEDULED_PAYMENT
            (from_account_id, to_account_id, amount, frequency, next_run_at, is_active)
        VALUES
            (v_maya_current, v_amina_savings, 1500.00, 'MONTHLY',
             '2099-01-01 00:00:00', TRUE);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM STATEMENT
        WHERE account_id = v_maya_savings
          AND period_start = '2000-01-01'
          AND period_end = '2099-12-31'
    ) THEN
        CALL sp_generate_statement(v_maya_savings, '2000-01-01', '2099-12-31');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM STATEMENT
        WHERE account_id = v_omar_savings
          AND period_start = '2000-01-01'
          AND period_end = '2099-12-31'
    ) THEN
        CALL sp_generate_statement(v_omar_savings, '2000-01-01', '2099-12-31');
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
            SET MESSAGE_TEXT = 'Post-load verification failed: ledger and cached balances do not reconcile';
    END IF;

    CALL sp_log_out();
    SET v_admin_session = FALSE;

END$$

DELIMITER ;

CALL sp_lc_demo_v1_load_sample_data();
DROP PROCEDURE IF EXISTS sp_lc_demo_v1_load_sample_data;

-- Review the generated account balances against the ledger-derived view.
SELECT c.full_name, b.bank_code, t.type_name, a.account_number,
       a.status, a.balance AS cached_balance, v.ledger_balance
FROM ACCOUNT a
JOIN CUSTOMER c ON c.customer_id = a.customer_id
JOIN BANK b ON b.bank_id = a.bank_id
JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
JOIN v_account_balance v ON v.account_id = a.account_id
WHERE c.email IN (
    'maya.rafiq@demo.invalid',
    'omar.shah@demo.invalid',
    'zara.noor@demo.invalid',
    'hamza.ali@demo.invalid',
    'noor.siddiqui@demo.invalid',
    'amina.saleh@demo.invalid'
)
ORDER BY c.email, b.bank_code, t.type_name;

SELECT txn_id, txn_type, status, amount, idempotency_key
FROM TRANSACTIONS
WHERE idempotency_key LIKE 'LC-DEMO-v1-%'
ORDER BY txn_id;
