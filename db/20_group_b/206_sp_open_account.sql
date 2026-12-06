USE ledgercore;

DROP PROCEDURE IF EXISTS sp_open_account;

DELIMITER //

CREATE PROCEDURE sp_open_account(
    IN p_customer_id INT,
    IN p_bank_id INT,
    IN p_account_type_id INT
)
BEGIN
    DECLARE v_customer_count INT DEFAULT 0;
    DECLARE v_bank_count INT DEFAULT 0;
    DECLARE v_type_count INT DEFAULT 0;

    DECLARE v_base CHAR(15);
    DECLARE v_account_number CHAR(16);
    DECLARE v_check_digit INT DEFAULT 0;
    DECLARE v_sum INT DEFAULT 0;
    DECLARE v_digit INT DEFAULT 0;
    DECLARE v_i INT DEFAULT 0;
    DECLARE v_exists INT DEFAULT 0;

        -- Verify account creation permissions
    IF NOT COALESCE(
        (
            fn_current_role() = 'ADMIN'
            OR p_customer_id = fn_current_customer()
            OR (
                fn_current_role() IS NULL
                AND SUBSTRING_INDEX(USER(), '@', 1) <> 'ledger_customer'
            )
        ),
        FALSE
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'You can only open accounts for yourself';
    END IF;

    -- 1. Validate customer
    SELECT COUNT(*)
    INTO v_customer_count
    FROM CUSTOMER
    WHERE customer_id = p_customer_id;

    IF v_customer_count = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Customer does not exist';
    END IF;

    -- 2. Validate bank
    SELECT COUNT(*)
    INTO v_bank_count
    FROM BANK
    WHERE bank_id = p_bank_id;

    IF v_bank_count = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Bank does not exist';
    END IF;

        -- 3. Validate account type
    SELECT COUNT(*)
    INTO v_type_count
    FROM ACCOUNT_TYPE
    WHERE account_type_id = p_account_type_id;

    IF v_type_count = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Account type does not exist';
    END IF;

    -- Prevent customers from opening SYSTEM accounts
    IF EXISTS (
        SELECT 1
        FROM ACCOUNT_TYPE
        WHERE account_type_id = p_account_type_id
          AND type_name = 'SYSTEM'
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Customers cannot open a SYSTEM account';
    END IF;

    -- 4. Generate a unique LCAN-16 account number
    SET v_exists = 1;

    WHILE v_exists > 0 DO

        -- Generate a random 15-digit base number
        SET v_base = CAST(
            100000000000000 +
            FLOOR(RAND() * 900000000000000)
            AS CHAR
        );

        -- Calculate Luhn check digit
        SET v_sum = 0;
        SET v_i = 15;

        WHILE v_i >= 1 DO

            SET v_digit = CAST(
                SUBSTRING(v_base, v_i, 1)
                AS UNSIGNED
            );

            -- Double every second digit from the right
            IF MOD(16 - v_i, 2) = 1 THEN
                SET v_digit = v_digit * 2;

                IF v_digit > 9 THEN
                    SET v_digit = v_digit - 9;
                END IF;
            END IF;

            SET v_sum = v_sum + v_digit;
            SET v_i = v_i - 1;

        END WHILE;

        SET v_check_digit = MOD(10 - MOD(v_sum, 10), 10);

        SET v_account_number = CONCAT(
            v_base,
            v_check_digit
        );

        -- Check whether this number already exists
        SELECT COUNT(*)
        INTO v_exists
        FROM ACCOUNT
        WHERE account_number = v_account_number;

    END WHILE;

    -- 5. Create the customer account
    INSERT INTO ACCOUNT (
        customer_id,
        bank_id,
        account_type_id,
        account_number,
        account_kind,
        balance,
        status,
        opened_at
    )
    VALUES (
        p_customer_id,
        p_bank_id,
        p_account_type_id,
        v_account_number,
        'CUSTOMER',
        0.00,
        'ACTIVE',
        CURRENT_TIMESTAMP
    );

    -- 6. Return the created account details
    SELECT
        LAST_INSERT_ID() AS account_id,
        v_account_number AS account_number,
        'CUSTOMER' AS account_kind,
        0.00 AS balance,
        'ACTIVE' AS status;

END //

DELIMITER ;