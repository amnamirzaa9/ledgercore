
-- ================================================================
-- File: 201_create_reporting_tables.sql
-- Owner: B2
-- Project: LedgerCore
-- Phase: 0 - Database Setup
-- Purpose: Create statement and reconciliation tables
-- ================================================================

USE ledgercore;

-- ================================================================
-- 1. STATEMENT
-- Stores the summary of an account statement.
-- ================================================================

CREATE TABLE IF NOT EXISTS STATEMENT (
    statement_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    account_id INT NOT NULL,
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    opening_balance DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    closing_balance DECIMAL(18,2) NOT NULL DEFAULT 0.00,

    CONSTRAINT fk_statement_account
        FOREIGN KEY (account_id)
        REFERENCES ACCOUNT(account_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT chk_statement_period
        CHECK (period_end >= period_start)
);


-- ================================================================
-- 2. STATEMENT_LINE
-- Stores individual ledger entries included in a statement.
-- Each line represents one ledger entry.
-- ================================================================

CREATE TABLE IF NOT EXISTS STATEMENT_LINE (
    line_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    statement_id BIGINT NOT NULL,
    entry_id BIGINT NOT NULL,
    direction CHAR(1) NOT NULL,
    amount DECIMAL(18,2) NOT NULL,
    running_balance DECIMAL(18,2) NOT NULL,
    posted_at DATETIME NOT NULL,

    CONSTRAINT fk_statement_line_statement
        FOREIGN KEY (statement_id)
        REFERENCES STATEMENT(statement_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_statement_line_entry
        FOREIGN KEY (entry_id)
        REFERENCES LEDGER_ENTRY(entry_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT uq_statement_entry
        UNIQUE (statement_id, entry_id),

    CONSTRAINT chk_statement_line_direction
        CHECK (direction IN ('D', 'C')),

    CONSTRAINT chk_statement_line_amount
        CHECK (amount > 0),

    INDEX idx_statement_line_posted_at (statement_id, posted_at)
);


-- ================================================================
-- 3. RECON_RUN
-- Stores each execution of the reconciliation process.
-- ================================================================

CREATE TABLE IF NOT EXISTS RECON_RUN (
    recon_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    run_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(30) NOT NULL
);


-- ================================================================
-- 4. RECON_DISCREPANCY
-- Stores differences between cached and ledger balances.
-- ================================================================

CREATE TABLE IF NOT EXISTS RECON_DISCREPANCY (
    discrepancy_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    recon_id BIGINT NOT NULL,
    account_id INT NOT NULL,
    cached_balance DECIMAL(18,2) NOT NULL,
    ledger_balance DECIMAL(18,2) NOT NULL,
    difference DECIMAL(18,2) NOT NULL,

    CONSTRAINT fk_discrepancy_recon
        FOREIGN KEY (recon_id)
        REFERENCES RECON_RUN(recon_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_discrepancy_account
        FOREIGN KEY (account_id)
        REFERENCES ACCOUNT(account_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT uq_recon_account
        UNIQUE (recon_id, account_id)
);

-- ================================================================
-- END OF FILE
-- ================================================================
