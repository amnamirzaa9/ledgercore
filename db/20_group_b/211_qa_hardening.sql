-- =====================================================================
-- 211_qa_hardening.sql          Run after 210, before 299
-- ---------------------------------------------------------------------
-- Fixes from the December 2026 QA report that are not inside a single
-- procedure. Safe to run more than once. Adds nothing that changes money.
--   1. Indexes for admin date-range screens (QA: TRANSACTIONS has no
--      created_at index; INTERBANK_TRANSFER has no settled_at index)
--   2. ev_cleanup_sessions: removes APP_SESSION rows older than 1 day and
--      old LOGIN_ATTEMPT rows every hour (QA UI-03). Runs only when the
--      MySQL event scheduler is ON; sp_log_in also cleans up.
-- =====================================================================
USE ledgercore;

DROP PROCEDURE IF EXISTS qa_add_index;
DELIMITER $$
CREATE PROCEDURE qa_add_index(IN p_table VARCHAR(64), IN p_index VARCHAR(64), IN p_cols VARCHAR(200))
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.STATISTICS
                   WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table AND INDEX_NAME = p_index) THEN
        SET @qa_sql = CONCAT('CREATE INDEX ', p_index, ' ON ', p_table, ' (', p_cols, ')');
        PREPARE qa_stmt FROM @qa_sql;
        EXECUTE qa_stmt;
        DEALLOCATE PREPARE qa_stmt;
    END IF;
END$$
DELIMITER ;

CALL qa_add_index('TRANSACTIONS', 'idx_txn_created', 'created_at');
CALL qa_add_index('TRANSACTIONS', 'idx_txn_type_status', 'txn_type, status');
CALL qa_add_index('INTERBANK_TRANSFER', 'idx_inter_settled', 'settled_at');
DROP PROCEDURE qa_add_index;

DROP EVENT IF EXISTS ev_cleanup_sessions;
DELIMITER $$
CREATE EVENT ev_cleanup_sessions
    ON SCHEDULE EVERY 1 HOUR
    DO
    BEGIN
        DELETE FROM APP_SESSION WHERE logged_in_at < NOW() - INTERVAL 1 DAY;
        DELETE FROM LOGIN_ATTEMPT WHERE attempted_at < NOW() - INTERVAL 1 DAY;
    END$$
DELIMITER ;
