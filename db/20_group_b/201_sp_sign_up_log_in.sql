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
--   (sp_dev_login_as moved to db/90_dev/901_sp_dev_login_as.sql: tests only,
--    never installed in production)
--
-- QA hardening (Dec 2026):
--   * passwords: new hashes use a 'k' salt prefix and 50,000 rounds of
--     SHA-256 (key stretching). Old single-round hashes still work and are
--     upgraded the next time that user logs in. Format stays salt:hash
--     (81 characters), so nothing that reads the column changes.
--   * sp_log_in locks an email for 15 minutes after 5 wrong passwords
--     (LOGIN_ATTEMPT). Unknown emails are counted the same way, so the
--     lockout does not reveal which emails exist.
--   * sp_sign_up refuses names with < > or a leading = + - @ (stored
--     XSS / spreadsheet formula injection).
--
-- Session (who is logged in) is kept in the table APP_SESSION, one row
-- per MySQL connection: (connection_id, session_token, customer_id, role)
--   - sp_log_in writes the row for CONNECTION_ID() with a random token,
--     and keeps the token in @session_token on that connection.
--   - The functions only trust a row whose connection_id = CONNECTION_ID()
--     AND whose token = @session_token.
--   - Customers have no rights on APP_SESSION, so they can't fake a login.
--     Typing SET @current_role = 'ADMIN' does nothing any more, and a
--     guessed @session_token can't match a row they didn't create.
--   - The token also protects against a reused connection id after a
--     server restart. Sessions older than 1 day are cleared at log in.
-- =====================================================================
USE ledgercore;

DROP FUNCTION  IF EXISTS fn_hash_password;
DROP FUNCTION  IF EXISTS fn_new_salt;
DROP FUNCTION  IF EXISTS fn_current_customer;
DROP FUNCTION  IF EXISTS fn_current_role;
DROP FUNCTION  IF EXISTS fn_can_see_account;
DROP PROCEDURE IF EXISTS sp_sign_up;
DROP PROCEDURE IF EXISTS sp_log_in;
DROP PROCEDURE IF EXISTS sp_log_out;

-- ---------------------------------------------------------------------
-- APP_SESSION: who is logged in on which MySQL connection
-- (re-running this file preserves existing sessions and procedures are replaced)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS APP_SESSION (
    connection_id BIGINT UNSIGNED NOT NULL,
    session_token CHAR(32)        NOT NULL,
    customer_id   INT             NOT NULL,
    role          VARCHAR(10)     NOT NULL,
    logged_in_at  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_app_session          PRIMARY KEY (connection_id),
    CONSTRAINT fk_app_session_customer FOREIGN KEY (customer_id)
        REFERENCES CUSTOMER (customer_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- LOGIN_ATTEMPT: failed / successful sign-ins, for the lockout rule
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS LOGIN_ATTEMPT (
    attempt_id   BIGINT       NOT NULL AUTO_INCREMENT,
    email        VARCHAR(150) NOT NULL,
    succeeded    BOOLEAN      NOT NULL,
    attempted_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_login_attempt PRIMARY KEY (attempt_id),
    INDEX idx_login_attempt_email (email, attempted_at)
);

DELIMITER $$

-- ---------------------------------------------------------------------
-- fn_hash_password(salt, password) -> 64-character SHA-256 hash
--   salt starting with 'k' -> 50,000 rounds (key stretching, current)
--   any other salt          -> one round (old accounts, upgraded at log in)
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_hash_password(p_salt VARCHAR(32), p_password VARCHAR(100))
RETURNS CHAR(64)
DETERMINISTIC
BEGIN
    DECLARE v_hash CHAR(64);
    DECLARE v_i    INT DEFAULT 1;
    SET v_hash = SHA2(CONCAT(p_salt, p_password), 256);
    IF LEFT(p_salt, 1) = 'k' THEN
        WHILE v_i < 50000 DO
            SET v_hash = SHA2(CONCAT(v_hash, p_salt, p_password), 256);
            SET v_i = v_i + 1;
        END WHILE;
    END IF;
    RETURN v_hash;
END$$

-- New salt: 'k' + 15 hex characters (16 characters, same as before)
CREATE FUNCTION fn_new_salt()
RETURNS CHAR(16)
NOT DETERMINISTIC
NO SQL
BEGIN
    RETURN CONCAT('k', LEFT(HEX(RANDOM_BYTES(8)), 15));
END$$

-- ---------------------------------------------------------------------
-- Who is logged in on this connection (NULL if nobody)
-- Reads APP_SESSION; views call these too.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_current_customer()
RETURNS INT
READS SQL DATA
BEGIN
    DECLARE v_id INT DEFAULT NULL;
    SELECT customer_id INTO v_id
    FROM APP_SESSION
    WHERE connection_id = CONNECTION_ID()
      AND session_token = @session_token;
    RETURN v_id;
END$$

CREATE FUNCTION fn_current_role()
RETURNS VARCHAR(10)
READS SQL DATA
BEGIN
    DECLARE v_role VARCHAR(10) DEFAULT NULL;
    SELECT role INTO v_role
    FROM APP_SESSION
    WHERE connection_id = CONNECTION_ID()
      AND session_token = @session_token;
    RETURN v_role;
END$$

-- ---------------------------------------------------------------------
-- fn_can_see_account(account_id) -> TRUE / FALSE
--   ADMIN            -> can see every account
--   CUSTOMER         -> only their own accounts
--   Nobody logged in -> allowed only for exact trusted developer logins
--                       (root or ledger_dev), never application logins.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_can_see_account(p_account_id INT)
RETURNS BOOLEAN
READS SQL DATA
BEGIN
    DECLARE v_role  VARCHAR(10) DEFAULT fn_current_role();
    DECLARE v_owner INT DEFAULT NULL;
    DECLARE v_customer INT DEFAULT fn_current_customer();
    DECLARE v_login VARCHAR(255) DEFAULT USER();

    IF v_role <=> 'ADMIN' THEN
        RETURN TRUE;
    END IF;

    IF v_role IS NULL THEN
        RETURN v_login IN
            ('root@localhost', 'root@127.0.0.1', 'ledger_dev@localhost');
    END IF;

    IF v_role <> 'CUSTOMER' OR v_customer IS NULL THEN
        RETURN FALSE;
    END IF;

    SELECT customer_id INTO v_owner FROM ACCOUNT WHERE account_id = p_account_id;
    RETURN v_owner IS NOT NULL AND v_owner = v_customer;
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

    -- No markup and no spreadsheet formulas in names (QA SEC-05)
    IF p_full_name REGEXP '[<>]' OR LEFT(p_full_name, 1) IN ('=', '+', '-', '@')
       OR p_full_name REGEXP '[[:cntrl:]]' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Name can only use letters, spaces and simple punctuation';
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

    -- 3 + 4. Hash and save (stretched hash, see fn_hash_password)
    SET v_salt = fn_new_salt();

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
    DECLARE v_token  CHAR(32);
    DECLARE v_email  VARCHAR(150);
    DECLARE v_fails  INT DEFAULT 0;
    DECLARE v_salt   CHAR(16);
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_id = NULL;

    -- Logging in again always clears the old session first,
    -- and old sessions (over 1 day) are cleaned up
    DELETE FROM APP_SESSION
    WHERE connection_id = CONNECTION_ID()
       OR logged_in_at < NOW() - INTERVAL 1 DAY;
    SET @session_token = NULL;
    SET v_email = LEFT(COALESCE(LOWER(TRIM(p_email)), ''), 150);

    -- Lockout: 5 wrong passwords in 15 minutes (QA SEC-01)
    DELETE FROM LOGIN_ATTEMPT WHERE attempted_at < NOW() - INTERVAL 1 DAY;
    SELECT COUNT(*) INTO v_fails
    FROM LOGIN_ATTEMPT
    WHERE email = v_email
      AND succeeded = FALSE
      AND attempted_at > NOW() - INTERVAL 15 MINUTE;
    IF v_fails >= 5 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Too many wrong attempts. Try again in 15 minutes';
    END IF;

    SELECT customer_id, full_name, role, password_hash
      INTO v_id, v_name, v_role, v_stored
    FROM CUSTOMER
    WHERE email = v_email;

    -- stored format = salt:hash
    IF v_id IS NULL
       OR p_password IS NULL
       OR fn_hash_password(SUBSTRING_INDEX(v_stored, ':', 1), p_password)
          <> SUBSTRING_INDEX(v_stored, ':', -1) THEN
        INSERT INTO LOGIN_ATTEMPT (email, succeeded) VALUES (v_email, FALSE);
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Wrong email or password';
    END IF;

    -- Correct password: clear the failures, upgrade an old single-round hash
    DELETE FROM LOGIN_ATTEMPT WHERE email = v_email AND succeeded = FALSE;
    IF LEFT(v_stored, 1) <> 'k' THEN
        SET v_salt = fn_new_salt();
        UPDATE CUSTOMER
           SET password_hash = CONCAT(v_salt, ':', fn_hash_password(v_salt, p_password))
         WHERE customer_id = v_id;
    END IF;

    SET v_token = HEX(RANDOM_BYTES(16));
    INSERT INTO APP_SESSION (connection_id, session_token, customer_id, role)
    VALUES (CONNECTION_ID(), v_token, v_id, v_role);
    SET @session_token = v_token;

    SELECT v_id AS customer_id, v_name AS full_name, v_role AS role;
END$$

-- ---------------------------------------------------------------------
-- sp_log_out(): ends the session on this connection
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_log_out()
BEGIN
    DELETE FROM APP_SESSION WHERE connection_id = CONNECTION_ID();
    SET @session_token = NULL;
    SELECT 'Logged out' AS message;
END$$

DELIMITER ;
