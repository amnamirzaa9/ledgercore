-- =====================================================================
-- 009_starting_data.sql                     Owner: B1        Phase 0
-- ---------------------------------------------------------------------
-- Data the system needs to work (not test data):
--   - 3 banks
--   - account types (customer types first, SYSTEM last)
--   - one CASH and one CLEARING account for every bank
--   - one ADMIN user   email: admin@ledgercore.pk   password: Admin#2026
--
-- Runs after all table files (001 to 008). Safe to run again: it
-- only adds rows that are missing.
-- =====================================================================
USE ledgercore;

-- Banks ---------------------------------------------------------------
INSERT INTO BANK (bank_name, bank_code)
SELECT * FROM (
    SELECT 'Habib Bank Limited'          AS bank_name, 'HBL' AS bank_code UNION ALL
    SELECT 'Muslim Commercial Bank',                   'MCB'              UNION ALL
    SELECT 'United Bank Limited',                      'UBL'
) AS b
WHERE NOT EXISTS (SELECT 1 FROM BANK x WHERE x.bank_code = b.bank_code);

-- Account types -------------------------------------------------------
-- Customer types come first, so they get the smallest ids
-- (the tests open accounts with MIN(account_type_id)).
INSERT INTO ACCOUNT_TYPE (type_name, daily_limit)
SELECT * FROM (
    SELECT 'SAVINGS' AS type_name, 50000.00  AS daily_limit UNION ALL
    SELECT 'CURRENT',              200000.00                UNION ALL
    SELECT 'SYSTEM',               NULL
) AS t
WHERE NOT EXISTS (SELECT 1 FROM ACCOUNT_TYPE x WHERE x.type_name = t.type_name);

-- One CASH and one CLEARING account per bank --------------------------
-- Account numbers look like HBL-CASH, HBL-CLEARING.
INSERT INTO ACCOUNT (customer_id, bank_id, account_type_id, account_number, account_kind)
SELECT NULL, b.bank_id,
       (SELECT account_type_id FROM ACCOUNT_TYPE WHERE type_name = 'SYSTEM'),
       CONCAT(b.bank_code, '-', k.kind), k.kind
FROM BANK b
CROSS JOIN (SELECT 'CASH' AS kind UNION ALL SELECT 'CLEARING') AS k
WHERE NOT EXISTS (SELECT 1 FROM ACCOUNT a
                  WHERE a.bank_id = b.bank_id AND a.account_kind = k.kind)
ORDER BY b.bank_id, k.kind;

-- Admin user ----------------------------------------------------------
-- Same hash format as sp_sign_up: salt:sha256(salt + password)
SET @salt = HEX(RANDOM_BYTES(8));
INSERT INTO CUSTOMER (full_name, email, phone, password_hash, role)
SELECT 'System Admin', 'admin@ledgercore.pk', NULL,
       CONCAT(@salt, ':', SHA2(CONCAT(@salt, 'Admin#2026'), 256)), 'ADMIN'
WHERE NOT EXISTS (SELECT 1 FROM CUSTOMER WHERE email = 'admin@ledgercore.pk');

-- Quick look at what was added
SELECT b.bank_code, a.account_id, a.account_number, a.account_kind
FROM ACCOUNT a JOIN BANK b ON b.bank_id = a.bank_id
WHERE a.account_kind IN ('CASH', 'CLEARING')
ORDER BY b.bank_id, a.account_kind;
