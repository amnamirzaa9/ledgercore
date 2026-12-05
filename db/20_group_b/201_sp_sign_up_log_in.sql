-- =====================================================================
-- 201_sp_sign_up_log_in.sql            Owner: B1     UC1, UC2 (Phase 1)
-- ---------------------------------------------------------------------
--   fn_hash_password   salt + password -> SHA-256 hash
--   fn_current_customer / fn_current_role
--                      who is logged in on THIS connection
--   fn_can_see_account may the logged-in user see this account?
--   sp_sign_up         UC1: make a new customer
--   sp_log_in          UC2: check password, start the session
--   sp_log_out         end the session
--
-- Session: sp_log_in saves the user in two session variables,
--   @current_customer_id and @current_role.
-- They live only on that MySQL connection, so two people logged in
-- on two connections never see each other's session.
-- =====================================================================
USE ledgercore;

DROP FUNCTION  IF EXISTS fn_hash_password;
DROP FUNCTION  IF EXISTS fn_current_customer;
DROP FUNCTION  IF EXISTS fn_current_role;
DROP FUNCTION  IF EXISTS fn_can_see_account;
DROP PROCEDURE IF EXISTS sp_sign_up;
DROP PROCEDURE IF EXISTS sp_log_in;
DROP PROCEDURE IF EXISTS sp_log_out;

DELIMITER $$

-- ---------------------------------------------------------------------
-- fn_hash_password(salt, password) -> 64-character SHA-256 hash
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_hash_password(p_salt VARCHAR(32), p_password VARCHAR(100))
RETURNS CHAR(64)
DETERMINISTIC
BEGIN
    RETURN SHA2(CONCAT(p_salt, p_password), 256);
END$$

-- ---------------------------------------------------------------------
-- Who is logged in on this connection (NULL if nobody)
-- Views can't read @variables directly, but they can call these.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_current_customer()
RETURNS INT
NO SQL
BEGIN
    RETURN @current_customer_id;
END$$

CREATE FUNCTION fn_current_role()
RETURNS VARCHAR(10)
NO SQL
BEGIN
    RETURN @current_role;
END$$

-- ---------------------------------------------------------------------
-- fn_can_see_account(account_id) -> TRUE / FALSE
--   ADMIN            -> can see every account
--   CUSTOMER         -> only their own accounts
--   Nobody logged in -> allowed only for developer logins (root etc.),
--                       never for the app login 'ledger_customer'
--                       (made in 206_security_roles.sql)
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_can_see_account(p_account_id INT)
RETURNS BOOLEAN
READS SQL DATA
BEGIN
    DECLARE v_owner INT DEFAULT NULL;

    IF @current_role = 'ADMIN' THEN
        RETURN TRUE;
    END IF;

    IF @current_role IS NULL THEN
        -- USER() = the login that opened this connection
        RETURN SUBSTRING_INDEX(USER(), '@', 1) <> 'ledger_customer';
    END IF;

    SELECT customer_id INTO v_owner FROM ACCOUNT WHERE account_id = p_account_id;
    RETURN v_owner IS NOT NULL AND v_owner = @current_customer_id;
END$$

-- ---------------------------------------------------------------------
-- UC1  sp_sign_up(full_name, email, phone, password)
--   1. clean and check the inputs
--   2. check the email is not used yet
--   3. hash the password with a random salt
--   4. save the customer (role = CUSTOMER)
--   Returns: customer_id
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_sign_up(
    IN p_full_name VARCHAR(100),
    IN p_email     VARCHAR(150),
    IN p_phone     VARCHAR(20),
    IN p_password  VARCHAR(100)
)
BEGIN
    DECLARE v_salt  CHAR(16);
    DECLARE v_email VARCHAR(150);

    -- Two sign-ups with the same email at the same moment: the UNIQUE
    -- key stops the second one; give a clear message instead of 1062.
    DECLARE EXIT HANDLER FOR 1062
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This email is already registered';

    SET p_full_name = TRIM(p_full_name);
    SET v_email     = LOWER(TRIM(p_email));
    SET p_phone     = NULLIF(TRIM(p_phone), '');

    -- 1. Check the inputs
    IF p_full_name IS NULL OR p_full_name = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Name is required';
    END IF;

    IF v_email IS NULL OR v_email NOT LIKE '_%@_%._%' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Email is not valid';
    END IF;

    IF p_password IS NULL OR CHAR_LENGTH(p_password) < 8 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Password must be at least 8 characters';
    END IF;

    -- 2. Email must be new
    IF EXISTS (SELECT 1 FROM CUSTOMER WHERE email = v_email) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This email is already registered';
    END IF;

    -- 3 + 4. Hash and save
    SET v_salt = HEX(RANDOM_BYTES(8));

    INSERT INTO CUSTOMER (full_name, email, phone, password_hash, role)
    VALUES (p_full_name, v_email, p_phone,
            CONCAT(v_salt, ':', fn_hash_password(v_salt, p_password)),
            'CUSTOMER');

    SELECT LAST_INSERT_ID() AS customer_id;
END$$

-- ---------------------------------------------------------------------
-- UC2  sp_log_in(email, password)
--   Checks the password. On success it starts the session and returns
--   customer_id, full_name, role.
--   Wrong email and wrong password give the SAME message, so nobody
--   can find out which emails exist.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_log_in(
    IN p_email    VARCHAR(150),
    IN p_password VARCHAR(100)
)
BEGIN
    DECLARE v_id     INT          DEFAULT NULL;
    DECLARE v_name   VARCHAR(100);
    DECLARE v_role   VARCHAR(10);
    DECLARE v_stored VARCHAR(100);
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_id = NULL;

    -- Logging in again always clears the old session first
    SET @current_customer_id = NULL;
    SET @current_role        = NULL;

    SELECT customer_id, full_name, role, password_hash
      INTO v_id, v_name, v_role, v_stored
    FROM CUSTOMER
    WHERE email = LOWER(TRIM(p_email));

    -- stored format = salt:hash
    IF v_id IS NULL
       OR p_password IS NULL
       OR fn_hash_password(SUBSTRING_INDEX(v_stored, ':', 1), p_password)
          <> SUBSTRING_INDEX(v_stored, ':', -1) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Wrong email or password';
    END IF;

    SET @current_customer_id = v_id;
    SET @current_role        = v_role;

    SELECT v_id AS customer_id, v_name AS full_name, v_role AS role;
END$$

-- ---------------------------------------------------------------------
-- sp_log_out(): ends the session on this connection
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_log_out()
BEGIN
    SET @current_customer_id = NULL;
    SET @current_role        = NULL;
    SELECT 'Logged out' AS message;
END$$

DELIMITER ;
