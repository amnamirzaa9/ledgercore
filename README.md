# LedgerCore

LedgerCore is a course-project banking application built with MySQL 8, Python, and Streamlit. Customers can open accounts, view activity and statements, and move money within or between banks. Administrative pages support cash-desk transactions, account actions, settlement, scheduled payments, and reconciliation.

All posted money movements use the database procedures and double-entry ledger. `ACCOUNT.balance` is a cached balance maintained by `sp_post_entries`; ledger entries are append-only and reconciliation compares cached balances with ledger-derived balances.

> **Educational demo only.** This project is not suitable for real banking or production use. The seeded credentials and the SHA-256 password scheme are for coursework.

## Requirements

- MySQL 8.0.16 or newer (the schema uses enforced `CHECK` constraints and MySQL 8 collations)
- MySQL Workbench, or another MySQL client that supports stored routines and changing the SQL delimiter
- Python 3.10+ and pip for the Streamlit app (tested with Python 3.13, Streamlit 1.46.0 and 1.68.0)

## Repository map

```text
db/00_shared/       Base schema, starting data, and ledger tables
db/10_group_a/      Posting, deposits/withdrawals, transfers, settlement, and scheduled payments
db/20_group_b/      Authentication, account management, statements, and reconciliation
app/                Streamlit app and MySQL client helper
sample_data/        Optional demonstration data (not starting data or test fixtures)
tests/              SQL test suites
docs/               Procedure contract and repository workflow notes
```

## Create a local database

Connect to the intended local MySQL server in Workbench using a developer account with database and routine privileges. The first script drops and recreates the `ledgercore` schema. **Back up anything needed and never run it against a shared or production server.**

Open and run these SQL files one at a time, in this order:

1. [`db/00_shared/001_core_tables.sql`](db/00_shared/001_core_tables.sql) — creates the base schema and tables; **drops the existing `ledgercore` database first**.
2. [`db/00_shared/009_starting_data.sql`](db/00_shared/009_starting_data.sql) — adds the three seeded banks, account types, bank CASH/CLEARING accounts, and admin customer. Safe to rerun.
3. [`db/00_shared/040_a2_transactions_ledger.sql`](db/00_shared/040_a2_transactions_ledger.sql) — creates transactions, ledger, inter-bank transfer, scheduled-payment tables, and append-only ledger triggers. It drops/recreates these tables; do not rerun it on a populated database.
4. [`db/20_group_b/201_sp_sign_up_log_in.sql`](db/20_group_b/201_sp_sign_up_log_in.sql) — authentication, session, and account-visibility routines. Rerunning it drops `APP_SESSION` and logs out existing app sessions.
5. Run Group A files in numerical order:
   - [`101_sp_post_entries.sql`](db/10_group_a/101_sp_post_entries.sql)
   - `102_sp_deposit_withdraw.sql`
   - `103_sp_transfer_intra.sql`
   - `104_sp_transfer_inter.sql`
   - `105_sp_run_settlement.sql`
   - `106_sp_fail_transfer.sql`
   - `107_ev_scheduled_payments.sql`
   - `108_sp_find_account.sql`
   - `109_sp_my_activity.sql`
6. [`db/20_group_b/202_sp_history_balance_at.sql`](db/20_group_b/202_sp_history_balance_at.sql).
7. Run Group B files in numerical order:
   - `203_create_reporting_tables.sql`
   - `204_v_account_balance.sql`
   - `205_sp_freeze_account.sql`
   - `206_sp_close_account.sql`
   - `207_sp_open_account.sql`
   - `208_sp_generate_statement.sql`
   - `209_sp_run_reconciliation.sql`
8. [`db/20_group_b/210_workflow_requests.sql`](db/20_group_b/210_workflow_requests.sql) — creates the account-request table, view, and request procedures used by the customer and admin screens. It is safe to rerun on an existing LedgerCore database.
9. [`db/20_group_b/299_security_roles.sql`](db/20_group_b/299_security_roles.sql) — run last. It creates the app views and least-privilege roles/logins, then grants access to the objects that exist. It preserves existing MySQL users, roles, and passwords while resetting and reapplying role privileges.

For an existing database that already has the base implementation, run only steps 8 and 9, in that order. Do not rerun the earlier schema-creation scripts just to add the request workflow.

The numbered files within Group A and Group B have dependencies; do not run the folders in arbitrary order. A successful SQL editor execution is not by itself verification—check the output and objects in Workbench.

The starting admin login is `admin@ledgercore.pk` / `Admin#2026`. The database logins created by the optional security script use the demo passwords documented in that SQL file. Change or replace all demo credentials before any use beyond a local class demo.

## Run the application

Quick start, from the repository root:

```powershell
Set-Location .\app
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The UI implements the LedgerCore Figma designs: a customer portal and an admin console. See [`app/README.md`](app/README.md) for macOS/Linux commands, configuration, the screen-to-procedure mapping, demo logins, troubleshooting and tests.

> `299_security_roles.sql` tolerates missing grants on a brand-new MySQL server. See [`docs/ui_backend_dependencies.md`](docs/ui_backend_dependencies.md) for backend limitations still reflected in the UI.

## Test and demo workflows

SQL tests create persistent fixtures; the B2 suite additionally commits statements and reconciliation runs and includes a controlled ledger-integrity test. Use a disposable local `ledgercore` database.

### Test workflow

1. Load the schema and all procedures above.
2. Run [`tests/b2_unit_tests.sql`](tests/b2_unit_tests.sql) first, before customer accounts, transactions, statements, or reconciliation runs exist. In the **same Workbench connection**, explicitly execute `SET @b2_test_confirm_disposable = 1;` after confirming the database is disposable, then run the test file. The file does not set this opt-in itself. If the suite stops partway through, discard and rebuild the disposable database rather than trying to clean up its append-only ledger manually.
3. Run [`tests/full_flow_test.sql`](tests/full_flow_test.sql) and [`tests/b1_unit_tests.sql`](tests/b1_unit_tests.sql) as needed, then run [`tests/a1_unit_tests.sql`](tests/a1_unit_tests.sql) last. Review each result set for `FAIL`; B1 may report `SKIP` for checks requiring optional security setup, and some tests leave uniquely tagged rows. The A1 and full-flow tests call global settlement, so do not run them while unrelated inter-bank transfers are pending.

### Optional demo workflow

For a separate demonstration dataset, use a fresh local `ledgercore` setup, log out all app sessions, and run [`sample_data/load_sample_data.sql`](sample_data/load_sample_data.sql) as a developer database login. Do not run it in the test database: its preflight rejects non-demo customer, transaction, statement, and reconciliation data, and it calls global settlement. To switch a disposable database from tests to demo data, rebuild it with `001_core_tables.sql` and reload the setup files first. The sample loader is not part of database setup or any test file.

The sample loader uses fictional `.invalid` email addresses and the demo-only customer password `LedgerDemo#2026`. It does not update existing customer rows or reset passwords; if reserved demo identities exist without a sample transaction marker, it stops for manual review. Account IDs and generated account numbers differ between fresh installs; running a completed load again reuses its customers, accounts, transaction idempotency keys, statements, and scheduled payment instead of duplicating them, while the database remains sample-only and has no reconciliation run or unrelated records. The scheduled payment is future-dated and is not posted by the loader. Reconciliation is also not run automatically; use the admin page when demonstrating it. The loader's procedures commit some steps internally, so the load is not all-or-nothing. If it stops, do not delete ledger rows or change balances manually; review the reported error and database state before retrying or rebuilding the disposable demo database. A failure before the first sample transaction is posted may require rebuilding the demo database before retrying.

## Scheduled payments

`db/10_group_a/107_ev_scheduled_payments.sql` creates the daily MySQL event as well as `sp_run_scheduled_payments`. The event only runs when the server-wide event scheduler is enabled. Enabling it requires elevated privileges and affects the whole MySQL server; do not change that setting on a shared server without authorization. The procedure can also be called manually by an authorized admin.

## Further documentation

- [`docs/contract.md`](docs/contract.md) — implemented stored-procedure and ledger contract
- [`docs/ui_backend_dependencies.md`](docs/ui_backend_dependencies.md) — UI features that need backend support, and backend issues found during UI testing
- [`db/00_shared/README.md`](db/00_shared/README.md), [`db/10_group_a/README.md`](db/10_group_a/README.md), and [`db/20_group_b/README.md`](db/20_group_b/README.md) — group-level SQL notes
- [`docs/github_setup.md`](docs/github_setup.md) — repository collaboration workflow
