-- =====================================================================
-- 901_sp_dev_login_as.sql      DEVELOPMENT / TEST DATABASES ONLY
-- ---------------------------------------------------------------------
-- The SQL test files in tests/ use sp_dev_login_as to act as a customer
-- without a password. It is refused for the app logins, but it should
-- still never be installed on a real server (QA SEC-06), so it lives here
-- instead of in 201_sp_sign_up_log_in.sql. Install it after 299.
-- =====================================================================
USE ledgercore;

DROP PROCEDURE IF EXISTS sp_dev_login_as;

DELIMITER $$

-- ---------------------------------------------------------------------
-- sp_dev_login_as(customer_id)   TESTS ONLY
--   Pretends that customer is logged in on this connection, without a
--   password, so test files can check the security rules.
--   NULL = log out. Refused for the app logins (ledger_customer,
--   ledger_admin), so it only works for developers (root).
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_dev_login_as(IN p_customer_id INT)
BEGIN
    DECLARE v_role  VARCHAR(10) DEFAULT NULL;
    DECLARE v_token CHAR(32);
    DECLARE v_login VARCHAR(255) DEFAULT USER();

    IF v_login NOT IN ('root@localhost', 'root@127.0.0.1', 'ledger_dev@localhost') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'sp_dev_login_as is only for developers';
    END IF;

    DELETE FROM APP_SESSION WHERE connection_id = CONNECTION_ID();
    SET @session_token = NULL;

    IF p_customer_id IS NOT NULL THEN
        SELECT role INTO v_role FROM CUSTOMER WHERE customer_id = p_customer_id;
        IF v_role IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Customer does not exist';
        END IF;
        SET v_token = HEX(RANDOM_BYTES(16));
        INSERT INTO APP_SESSION (connection_id, session_token, customer_id, role)
        VALUES (CONNECTION_ID(), v_token, p_customer_id, v_role);
        SET @session_token = v_token;
    END IF;
END$$

DELIMITER ;
