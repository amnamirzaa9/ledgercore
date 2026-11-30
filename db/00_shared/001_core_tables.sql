-- =====================================================================
-- 001_core_tables.sql                       Owner: B1        Phase 0
-- ---------------------------------------------------------------------
-- Creates the database and the 4 base tables every other table uses:
--   BANK, ACCOUNT_TYPE, CUSTOMER, ACCOUNT
--
-- This is the FIRST file to run. It deletes and re-creates the whole
-- ledgercore database, so running it again gives a clean start.
-- After it, run the other db/00_shared files in number order.
-- =====================================================================
DROP DATABASE IF EXISTS ledgercore;
CREATE DATABASE ledgercore CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE ledgercore;

-- ---------------------------------------------------------------------
-- BANK: the banks in our system
-- ---------------------------------------------------------------------
CREATE TABLE BANK (
    bank_id    INT          NOT NULL AUTO_INCREMENT,
    bank_name  VARCHAR(100) NOT NULL,
    bank_code  VARCHAR(10)  NOT NULL,
    CONSTRAINT pk_bank       PRIMARY KEY (bank_id),
    CONSTRAINT uq_bank_code  UNIQUE (bank_code)
);

-- ---------------------------------------------------------------------
-- ACCOUNT_TYPE: savings, current ... and SYSTEM for the bank's own
-- CASH and CLEARING accounts. daily_limit NULL = no limit.
-- ---------------------------------------------------------------------
CREATE TABLE ACCOUNT_TYPE (
    account_type_id INT           NOT NULL AUTO_INCREMENT,
    type_name       VARCHAR(30)   NOT NULL,
    daily_limit     DECIMAL(18,2) NULL,
    CONSTRAINT pk_account_type      PRIMARY KEY (account_type_id),
    CONSTRAINT uq_account_type_name UNIQUE (type_name),
    CONSTRAINT ck_daily_limit       CHECK (daily_limit IS NULL OR daily_limit > 0)
);

-- ---------------------------------------------------------------------
-- CUSTOMER: people who use the system (and admins).
-- password_hash is saved as  salt:sha256(salt + password)
-- so the real password is never stored.
-- ---------------------------------------------------------------------
CREATE TABLE CUSTOMER (
    customer_id   INT          NOT NULL AUTO_INCREMENT,
    full_name     VARCHAR(100) NOT NULL,
    email         VARCHAR(150) NOT NULL,
    phone         VARCHAR(20)  NULL,
    password_hash VARCHAR(100) NOT NULL,
    role          VARCHAR(10)  NOT NULL DEFAULT 'CUSTOMER',
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_customer       PRIMARY KEY (customer_id),
    CONSTRAINT uq_customer_email UNIQUE (email),
    CONSTRAINT ck_customer_role  CHECK (role IN ('CUSTOMER', 'ADMIN'))
);

-- ---------------------------------------------------------------------
-- ACCOUNT: customer accounts + each bank's own CASH and CLEARING account.
--   balance  = saved copy of (credits - debits). Only A1's
--              sp_post_entries changes it.
--   CUSTOMER accounts must have a customer and can't go below 0.
--   CASH / CLEARING accounts have no customer and may go below 0.
-- ---------------------------------------------------------------------
CREATE TABLE ACCOUNT (
    account_id      INT           NOT NULL AUTO_INCREMENT,
    customer_id     INT           NULL,
    bank_id         INT           NOT NULL,
    account_type_id INT           NOT NULL,
    account_number  CHAR(16)      NOT NULL,
    account_kind    VARCHAR(10)   NOT NULL DEFAULT 'CUSTOMER',
    balance         DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    status          VARCHAR(10)   NOT NULL DEFAULT 'ACTIVE',
    opened_at       DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_account         PRIMARY KEY (account_id),
    CONSTRAINT uq_account_number  UNIQUE (account_number),
    CONSTRAINT fk_account_customer FOREIGN KEY (customer_id)     REFERENCES CUSTOMER (customer_id),
    CONSTRAINT fk_account_bank     FOREIGN KEY (bank_id)         REFERENCES BANK (bank_id),
    CONSTRAINT fk_account_type     FOREIGN KEY (account_type_id) REFERENCES ACCOUNT_TYPE (account_type_id),
    CONSTRAINT ck_account_kind    CHECK (account_kind IN ('CUSTOMER', 'CASH', 'CLEARING')),
    CONSTRAINT ck_account_status  CHECK (status IN ('ACTIVE', 'FROZEN', 'CLOSED')),
    CONSTRAINT ck_account_owner   CHECK ((account_kind = 'CUSTOMER' AND customer_id IS NOT NULL)
                                      OR (account_kind <> 'CUSTOMER' AND customer_id IS NULL)),
    CONSTRAINT ck_customer_balance CHECK (account_kind <> 'CUSTOMER' OR balance >= 0),
    INDEX ix_account_bank_kind (bank_id, account_kind)
);
