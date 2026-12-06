-- =====================================================================
-- 108_sp_find_account.sql                 Owner: A1        (interface)
-- ---------------------------------------------------------------------
-- sp_find_account(account_number)
--
--   The app needs this to send money: the customer types the
--   receiver's ACCOUNT NUMBER, but sp_transfer_intra needs the
--   account_id, and customers are not allowed to read the ACCOUNT table.
--
--   Finds an ACTIVE customer account by its number and returns:
--     account_id | account_number | bank_id | bank_code | bank_name | holder_name
--   holder_name is only the first name + first letter of the last name
--   ("Sara Khan" -> "Sara K."), like a bank app showing who you are
--   paying, without giving away the full name.
--
--   Not found / not ACTIVE -> error 'No active customer account with that number'
--
--   Example: CALL sp_find_account('1234567890123456');
--
--   B1: please add 'sp_find_account' to the customer procedure list
--   in 299_security_roles.sql so the app can call it.
-- =====================================================================
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_find_account;

DELIMITER $$

CREATE PROCEDURE sp_find_account(IN p_account_number VARCHAR(30))
BEGIN
    DECLARE v_number VARCHAR(30);
    DECLARE v_count  INT DEFAULT 0;

    SET v_number = TRIM(p_account_number);

    SELECT COUNT(*) INTO v_count
    FROM ACCOUNT
    WHERE account_number = v_number
      AND account_kind = 'CUSTOMER'
      AND status = 'ACTIVE';

    IF v_count = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No active customer account with that number';
    END IF;

    SELECT a.account_id,
           a.account_number,
           b.bank_id,
           b.bank_code,
           b.bank_name,
           CONCAT(SUBSTRING_INDEX(TRIM(c.full_name), ' ', 1),
                  IF(LOCATE(' ', TRIM(c.full_name)) > 0,
                     CONCAT(' ', LEFT(SUBSTRING_INDEX(TRIM(c.full_name), ' ', -1), 1), '.'),
                     '')) AS holder_name
    FROM ACCOUNT a
    JOIN BANK b     ON b.bank_id = a.bank_id
    JOIN CUSTOMER c ON c.customer_id = a.customer_id
    WHERE a.account_number = v_number
      AND a.account_kind = 'CUSTOMER'
      AND a.status = 'ACTIVE';
END$$

DELIMITER ;
