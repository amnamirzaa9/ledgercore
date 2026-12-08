# LedgerCore database contract

This document records the current SQL implementation, rather than a list of pending design decisions. The database targets MySQL 8.0.16 or newer.

## Money movement

| Routine | Implemented inputs | Behavior |
|---|---|---|
| `sp_post_entries` | `IN p_txn_type VARCHAR(20), IN p_from_account_id INT, IN p_to_account_id INT, IN p_amount DECIMAL(18,2), IN p_idempotency_key VARCHAR(100), OUT p_txn_id BIGINT` | Canonical posting routine. Writes one transaction, a debit and credit ledger line, and updates both cached account balances. Caller owns the transaction. |
| `sp_deposit` | `IN p_account_id INT, IN p_amount DECIMAL(18,2), IN p_key VARCHAR(100)` | Posts bank CASH to customer account; manages its own transaction. |
| `sp_withdraw` | `IN p_account_id INT, IN p_amount DECIMAL(18,2), IN p_key VARCHAR(100)` | Posts customer account to bank CASH; checks balance and the account-type daily limit. |
| `sp_transfer_intra` | `IN p_from_id INT, IN p_to_id INT, IN p_amount DECIMAL(18,2), IN p_key VARCHAR(100)` | Transfers between customer accounts at the same bank. Manages its own transaction and returns transaction ID, status, and `DONE`/`REPLAYED`. |
| `sp_transfer_inter` | `IN p_from_id INT, IN p_dest_bank_id INT, IN p_dest_acc_no VARCHAR(30), IN p_amount DECIMAL(18,2), IN p_key VARCHAR(100)` | Debits the sender and credits the source bank's CLEARING account. Creates a pending transfer detail row. |
| `sp_run_settlement` | No inputs | Processes all pending inter-bank transfers globally. It settles active customer destinations, leaves invalid/inactive destinations pending, and returns settled rows and problem rows in separate result sets. |
| `sp_fail_transfer` | `IN p_txn_id INT, IN p_reason VARCHAR(255)` | Reverses a pending inter-bank transfer and records the reason. |
| `sp_run_scheduled_payments` | No inputs | Processes due scheduled payments and advances their next-run time. |

Every money routine refuses amounts above **PKR 1,000,000,000.00** per transaction ("Amount is too large…", enforced centrally in `sp_post_entries` and early in `sp_transfer_inter` and the two submit-request procedures). `sp_transfer_inter` also refuses a destination account that exists but is not ACTIVE ("Receiver account is not active (frozen or closed)"); settlement keeps its own check and the admin refund as a safety net. Amount parameters are `DECIMAL(18,2)`, so MySQL rounds a third decimal before the body runs: both front ends and the API therefore refuse more than two decimals before calling.

`sp_post_entries` is the only normal money-posting path. `sp_deposit`, `sp_withdraw`, transfer, settlement, reversal, and scheduled-payment routines use it rather than writing transaction/ledger rows or cached balances themselves. A repeated idempotency key with the same transaction details reuses the original transaction; using that key for different details raises an error.

## Customers and sessions

| Routine | Implemented inputs | Behavior |
|---|---|---|
| `sp_sign_up` | `IN p_full_name VARCHAR(100), IN p_email VARCHAR(150), IN p_phone VARCHAR(20), IN p_password VARCHAR(100)` | Validates and creates a CUSTOMER; returns `customer_id`. Names may not contain `<` `>`, control characters, or start with `=` `+` `-` `@` (spreadsheet formulas). |
| `sp_log_in` | `IN p_email VARCHAR(150), IN p_password VARCHAR(100)` | Verifies the password (`fn_hash_password`: salts from `fn_new_salt()` start with `k` and are stretched 50,000 SHA-256 rounds; older one-round hashes still verify and are rehashed on success). After 5 failures for an email in 15 minutes it refuses with "Too many wrong attempts…" (failures for unknown emails count too); attempts are kept in `LOGIN_ATTEMPT`. Stores connection-bound session state and returns customer identity and role. |
| `sp_log_out` | No inputs | Clears the current connection's app session and returns a message row. |
| `sp_dev_login_as` | `IN p_customer_id INT` (or `NULL`) | Test/development helper for simulating a logged-in customer. Lives in `db/90_dev/901_sp_dev_login_as.sql`; not part of the application build. |
| `fn_can_see_account` | `IN p_account_id INT` → `BOOLEAN` | Enforces account visibility for a logged-in customer; developer logins without an app session are permitted for test use. |

The password scheme is stronger than before but still coursework-grade (not Argon2/bcrypt). Login state is stored in `APP_SESSION` and is bound to the current MySQL connection and session token. The `ev_cleanup_sessions` event (`211_qa_hardening.sql`) removes `APP_SESSION` and `LOGIN_ATTEMPT` rows older than one day, hourly, when the event scheduler is on.

## Accounts, history, and reports

| Routine or view | Implemented interface | Behavior |
|---|---|---|
| `sp_open_account` | `IN p_customer_id INT, IN p_bank_id INT, IN p_account_type_id INT` | Creates an ACTIVE CUSTOMER account with zero balance and a random 16-digit Luhn-valid account number. Customers cannot open SYSTEM accounts. |
| `sp_freeze_account` | `IN p_account_id INT` | Freezes an active customer account. |
| `sp_close_account` | `IN p_account_id INT` | Closes a customer account only when its ledger-derived balance is zero; commits internally. |
| `v_account_balance` | View | Shows `cached_balance` and `ledger_balance` (credits minus debits), including accounts with no ledger entries. |
| `sp_account_history` | `IN p_account_id INT, IN p_from_date DATE, IN p_to_date DATE, IN p_page INT` | Returns paginated ledger lines and a separate page-info result set. `NULL` page means 1; a page below 1 is refused ("Page must be 1 or more"). |
| `sp_balance_at` | `IN p_account_id INT, IN p_date DATE` | Returns the ledger-derived balance at the end of the requested date. |
| `sp_generate_statement` | `IN p_account_id INT, IN p_start_date DATE, IN p_end_date DATE` | Persists a statement header and lines with running balances; commits internally and returns header and line result sets. If an identical statement already exists (same account, period, opening/closing balance and line count) it returns that one instead of storing a duplicate. |
| `sp_run_reconciliation` | No inputs | Persists a reconciliation run, compares total debits/credits and cached/ledger balances, then returns summary and discrepancy result sets. |

`sp_my_activity(p_limit)` returns the signed-in customer's latest ledger lines: `NULL` or below 1 means 20, above 200 means 200.

`STATEMENT`, `STATEMENT_LINE`, `RECON_RUN`, and `RECON_DISCREPANCY` are created by `203_create_reporting_tables.sql`. Statements and reconciliation runs are persistent records; they are not removed by an outer rollback.

## Workflow requests

`210_workflow_requests.sql` adds `ACCOUNT_REQUEST` and `v_my_account_requests`. Customers may submit deposit, withdrawal, closure, and unfreeze requests. Customers may freeze only their own account. They cannot approve requests or directly call admin cash posting procedures.

| Routine | Implemented behavior |
|---|---|
| `sp_submit_deposit_request` | Creates PENDING deposit request; no ledger posting |
| `sp_submit_withdrawal_request` | Validates account ownership/status/balance and creates PENDING request |
| `sp_request_account_closure` | Creates PENDING closure request only for an eligible zero-balance account |
| `sp_request_account_unfreeze` | Creates PENDING unfreeze request for a FROZEN own account |
| `sp_cancel_account_request` | Lets the submitting customer cancel only a PENDING own request |
| `sp_review_account_request` | Admin-only approval/rejection; approval posts cash movements once or changes account status once |

Approval is idempotent by request ID and request status. Rejection remains auditable. Cash approval uses the canonical `sp_post_entries` path and therefore preserves balanced debit/credit entries.

## Data invariants

- Every normal posted transaction has at least one debit and one credit, with equal totals.
- Account balance is credits minus debits. `sp_post_entries` updates the cached `ACCOUNT.balance` together with ledger posting.
- Customer balances cannot become negative. Bank CASH/CLEARING accounts may have negative balances.
- `LEDGER_ENTRY` is append-only: triggers reject `UPDATE` and `DELETE`. Corrections use reverse entries.
- Transaction amounts and ledger-line amounts must be positive `DECIMAL(18,2)` values.
- Account kinds are `CUSTOMER`, `CASH`, and `CLEARING`; account statuses are `ACTIVE`, `FROZEN`, and `CLOSED`.
- Transaction types are `DEPOSIT`, `WITHDRAWAL`, `INTRA_TRANSFER`, `INTER_TRANSFER`, `SETTLEMENT`, and `REVERSAL`.
- Transaction statuses are `PENDING`, `POSTED`, `SETTLED`, `FAILED`, and `REVERSED`.
- Ledger directions are `D` and `C`.
- `sp_run_settlement` is global, not scoped to one customer or caller. Call it only when every pending transfer on the database is intended to be processed.

## SQL ownership and setup

The base schema is in `db/00_shared/001_core_tables.sql`; the starting banks, account types, system accounts, and admin customer are in `009_starting_data.sql`. The ledger tables and append-only triggers are in `040_a2_transactions_ledger.sql`. Load dependent files in the order documented in the root [README](../README.md).

`299_security_roles.sql` creates the app views, roles, and MySQL logins. It drops and recreates named server-level accounts/roles; inspect the server and obtain authorization before running it outside an isolated local instance.
