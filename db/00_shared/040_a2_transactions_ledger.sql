-- =====================================================================
-- 040_a2_transactions_ledger.sql          Owner: A2         Phase 0
-- ---------------------------------------------------------------------
--   TRANSACTIONS, LEDGER_ENTRY, INTERBANK_TRANSFER, SCHEDULED_PAYMENT
--   + trigger that blocks UPDATE and DELETE on LEDGER_ENTRY
--
-- Must run AFTER B1's files (BANK, ACCOUNT_TYPE, CUSTOMER, ACCOUNT),
-- because these tables point to ACCOUNT and BANK.
-- =====================================================================
USE ledgercore;

-- Drop children first, parents last (foreign keys).
DROP TRIGGER IF EXISTS trg_ledger_no_update;
DROP TRIGGER IF EXISTS trg_ledger_no_delete;
DROP TABLE IF EXISTS SCHEDULED_PAYMENT;
DROP TABLE IF EXISTS INTERBANK_TRANSFER;
DROP TABLE IF EXISTS LEDGER_ENTRY;
DROP TABLE IF EXISTS TRANSACTIONS;

-- ---------------------------------------------------------------------
-- TRANSACTIONS: one row per money movement
-- ---------------------------------------------------------------------
CREATE TABLE TRANSACTIONS (
    txn_id          BIGINT        NOT NULL AUTO_INCREMENT,
    from_account_id INT           NOT NULL,
    to_account_id   INT           NOT NULL,
    txn_type        VARCHAR(20)   NOT NULL,
    amount          DECIMAL(18,2) NOT NULL,
    status          VARCHAR(10)   NOT NULL,
    idempotency_key VARCHAR(100)  NOT NULL,
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (txn_id),
    UNIQUE KEY uq_txn_idempotency (idempotency_key),
    INDEX idx_txn_type_status (txn_type, status),
    INDEX idx_txn_from (from_account_id, created_at),
    CONSTRAINT fk_txn_from FOREIGN KEY (from_account_id) REFERENCES ACCOUNT (account_id),
    CONSTRAINT fk_txn_to   FOREIGN KEY (to_account_id)   REFERENCES ACCOUNT (account_id),
    CONSTRAINT ck_txn_type CHECK (txn_type IN
        ('DEPOSIT','WITHDRAWAL','INTRA_TRANSFER','INTER_TRANSFER','SETTLEMENT','REVERSAL')),
    CONSTRAINT ck_txn_status CHECK (status IN
        ('PENDING','POSTED','SETTLED','FAILED','REVERSED')),
    CONSTRAINT ck_txn_amount CHECK (amount > 0)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- LEDGER_ENTRY: the debit/credit lines (never updated, never deleted)
-- ---------------------------------------------------------------------
CREATE TABLE LEDGER_ENTRY (
    entry_id   BIGINT        NOT NULL AUTO_INCREMENT,
    txn_id     BIGINT        NOT NULL,
    account_id INT           NOT NULL,
    direction  CHAR(1)       NOT NULL,
    amount     DECIMAL(18,2) NOT NULL,
    posted_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (entry_id),
    INDEX idx_ledger_account_time (account_id, posted_at),
    INDEX idx_ledger_txn (txn_id),
    CONSTRAINT fk_ledger_txn     FOREIGN KEY (txn_id)     REFERENCES TRANSACTIONS (txn_id),
    CONSTRAINT fk_ledger_account FOREIGN KEY (account_id) REFERENCES ACCOUNT (account_id),
    CONSTRAINT ck_ledger_direction CHECK (direction IN ('D','C')),
    CONSTRAINT ck_ledger_amount    CHECK (amount > 0)
) ENGINE=InnoDB;

DELIMITER $$

CREATE TRIGGER trg_ledger_no_update
BEFORE UPDATE ON LEDGER_ENTRY
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'LEDGER_ENTRY is append-only: UPDATE is not allowed. Post reverse lines instead.';
END$$

CREATE TRIGGER trg_ledger_no_delete
BEFORE DELETE ON LEDGER_ENTRY
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'LEDGER_ENTRY is append-only: DELETE is not allowed. Post reverse lines instead.';
END$$

DELIMITER ;

-- ---------------------------------------------------------------------
-- INTERBANK_TRANSFER: extra details for an INTER_TRANSFER transaction
-- ---------------------------------------------------------------------
CREATE TABLE INTERBANK_TRANSFER (
    txn_id              BIGINT       NOT NULL,
    source_bank_id      INT          NOT NULL,
    dest_bank_id        INT          NOT NULL,
    dest_account_number VARCHAR(30)  NOT NULL,
    settlement_txn_id   BIGINT       NULL,
    failure_reason      VARCHAR(255) NULL,
    settled_at          DATETIME     NULL,
    PRIMARY KEY (txn_id),
    CONSTRAINT fk_ibt_txn        FOREIGN KEY (txn_id)            REFERENCES TRANSACTIONS (txn_id),
    CONSTRAINT fk_ibt_source     FOREIGN KEY (source_bank_id)    REFERENCES BANK (bank_id),
    CONSTRAINT fk_ibt_dest       FOREIGN KEY (dest_bank_id)      REFERENCES BANK (bank_id),
    CONSTRAINT fk_ibt_settlement FOREIGN KEY (settlement_txn_id) REFERENCES TRANSACTIONS (txn_id),
    CONSTRAINT ck_ibt_banks CHECK (source_bank_id <> dest_bank_id)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- SCHEDULED_PAYMENT: standing payments (UC13)
-- ---------------------------------------------------------------------
CREATE TABLE SCHEDULED_PAYMENT (
    schedule_id     INT           NOT NULL AUTO_INCREMENT,
    from_account_id INT           NOT NULL,
    to_account_id   INT           NOT NULL,
    amount          DECIMAL(18,2) NOT NULL,
    frequency       VARCHAR(10)   NOT NULL,
    next_run_at     DATETIME      NOT NULL,
    is_active       BOOLEAN       NOT NULL DEFAULT TRUE,
    PRIMARY KEY (schedule_id),
    INDEX idx_sched_due (is_active, next_run_at),
    CONSTRAINT fk_sched_from FOREIGN KEY (from_account_id) REFERENCES ACCOUNT (account_id),
    CONSTRAINT fk_sched_to   FOREIGN KEY (to_account_id)   REFERENCES ACCOUNT (account_id),
    CONSTRAINT ck_sched_amount    CHECK (amount > 0),
    CONSTRAINT ck_sched_frequency CHECK (frequency IN ('DAILY','WEEKLY','MONTHLY')),
    CONSTRAINT ck_sched_accounts  CHECK (from_account_id <> to_account_id)
) ENGINE=InnoDB;
