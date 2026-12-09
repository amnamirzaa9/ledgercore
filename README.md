# LedgerCore

LedgerCore is a course-project banking application built with MySQL 8 and Python, with two interchangeable front ends over the same stored procedures: a **React web app** (`web/` + the FastAPI server in `api/`, the main UI) and the original **Streamlit app** (`app/`). Customers can open accounts, view activity and statements, and move money within or between banks. Administrative pages support cash-desk transactions, account actions, settlement, scheduled payments, and reconciliation.

All posted money movements use the database procedures and double-entry ledger. `ACCOUNT.balance` is a cached balance maintained by `sp_post_entries`; ledger entries are append-only and reconciliation compares cached balances with ledger-derived balances.

> **Educational demo only.** This project is not suitable for real banking or production use. The seeded credentials are for coursework, and the password scheme (salted SHA-256 stretched 50,000 rounds, inside MySQL) is stronger than before but is not Argon2/bcrypt.

The latest QA pass, with every finding, its fix and the evidence, is in [`QA_TEST_REPORT.md`](QA_TEST_REPORT.md).

## Requirements

- MySQL 8.0.16 or newer (the schema uses enforced `CHECK` constraints and MySQL 8 collations)
- MySQL Workbench, or another MySQL client that supports stored routines and changing the SQL delimiter
- Python 3.10+ and pip for the API and the Streamlit app (tested with Python 3.13, Streamlit 1.46.0 and 1.68.0, FastAPI 0.116.1)
- Node.js 20+ and npm for the React web app (tested with Node 22)

## Repository map

```text
db/00_shared/       Base schema, starting data, and ledger tables
db/10_group_a/      Posting, deposits/withdrawals, transfers, settlement, and scheduled payments
db/20_group_b/      Authentication, account management, statements, reconciliation, QA hardening (211)
db/90_dev/          Developer/test-only routines (sp_dev_login_as). Never deploy.
api/                FastAPI server for the React app: one MySQL connection per signed-in session
web/                React + TypeScript + Tailwind web app (LedgerCore design system), e2e test in web/e2e
app/                Streamlit app and MySQL client helper
sample_data/        Optional demonstration data (not starting data or test fixtures)
tests/              SQL test suites and qa_regression_checks.py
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
9. [`db/20_group_b/211_qa_hardening.sql`](db/20_group_b/211_qa_hardening.sql) — adds date-range indexes and the hourly `ev_cleanup_sessions` event (removes `APP_SESSION` and `LOGIN_ATTEMPT` rows older than a day). Safe to rerun.
10. [`db/20_group_b/299_security_roles.sql`](db/20_group_b/299_security_roles.sql) — run last. It creates the app views and least-privilege roles/logins, then grants access to the objects that exist. It preserves existing MySQL users, roles, and passwords while resetting and reapplying role privileges.

For an existing database that already has the base implementation, run only steps 8, 9 and 10, in that order. Do not rerun the earlier schema-creation scripts just to add the request workflow.

**Upgrading a database built before the QA fixes:** rerun `201` (adds `LOGIN_ATTEMPT`, the lockout and stronger hashing; it recreates `APP_SESSION`, so everyone is signed out — existing passwords keep working and are upgraded at next sign-in), then `101`, `104`, `109`, `202`, `208`, `210`, `211`, and `299` last. These only replace routines and add objects; no ledger rows or balances are touched.

**Tests only:** after step 10, run [`db/90_dev/901_sp_dev_login_as.sql`](db/90_dev/901_sp_dev_login_as.sql) if a test needs `sp_dev_login_as`. It is not part of the application build.

The event scheduler must be ON for `ev_cleanup_sessions` and the scheduled-payment event to run (see *Scheduled payments* below).

The numbered files within Group A and Group B have dependencies; do not run the folders in arbitrary order. A successful SQL editor execution is not by itself verification—check the output and objects in Workbench.

The starting admin login is `admin@ledgercore.pk` / `Admin#2026`. The database logins created by the security script use the demo passwords documented in that SQL file; both apps need them configured (they have no built-in defaults). Change or replace all demo credentials before any use beyond a local class demo.

## Run the React web app (main UI)

Two processes: the API (Python) and, while developing, the Vite dev server. From the repository root:

```powershell
# 1. API — needs the two MySQL app logins from 299_security_roles.sql
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api\requirements.txt
Copy-Item api\.env.example api\.env     # then fill in LEDGERCORE_DB_CUSTOMER_PASSWORD / _ADMIN_PASSWORD
.\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000

# 2. Web app, in a second terminal (development, hot reload on http://localhost:5173)
Set-Location .\web
npm install
npm run dev
```

For a single-server demo, build the web app once (`npm run build` in `web/`) and open http://localhost:8000 — the API serves `web/dist`.

There are **no default database passwords**: the API refuses to start until
they are set in the environment or `api/.env` (git-ignored). For non-local
MySQL connections, also set `LEDGERCORE_DB_SSL_CA`; the API rejects remote
connections without CA-chain validation. Hostname verification is currently
disabled for the Railway TCP Proxy certificate mismatch; see
[`deploy.md`](deploy.md) and [`docs/production_database_setup.md`](docs/production_database_setup.md)
for this remaining transport-security limitation. Other settings are optional:

| Variable | Default | Meaning |
|---|---|---|
| `LEDGERCORE_DB_HOST` / `_PORT` / `_NAME` | `localhost` / `3306` / `ledgercore` | MySQL server |
| `LEDGERCORE_DB_CUSTOMER_USER` / `_PASSWORD` | `ledger_customer` / — | customer app login |
| `LEDGERCORE_DB_ADMIN_USER` / `_PASSWORD` | `ledger_admin` / — | admin app login |
| `LEDGERCORE_DB_SSL_CA` | — | CA certificate path; required for non-local MySQL and enables TLS certificate-chain verification (hostname verification is currently disabled for the Railway proxy) |
| `LEDGERCORE_TIME_ZONE` | `+05:00` | every connection runs `SET time_zone`, so "today" is the same everywhere |
| `LEDGERCORE_IDLE_MINUTES` | `15` | a session with no request for this long is signed out (`sp_log_out`) and its connection closed |
| `LEDGERCORE_LOGIN_PER_MINUTE` | `10` | sign-in/sign-up attempts per minute per socket peer; behind a reverse proxy, multiple visitors may share that peer |
| `LEDGERCORE_COOKIE_SECURE` | `false` | set `true` behind HTTPS |
| `LEDGERCORE_ALLOWED_ORIGINS` | `http://localhost:5173` | dev-server origin for CORS |

How the API keeps the database's rules: each signed-in browser gets its **own** MySQL connection (the database ties a login to `CONNECTION_ID()`), held server-side behind an HttpOnly, SameSite=Strict cookie. Every money action calls the same stored procedures as the Streamlit app with an idempotency key; amounts travel as decimal strings, never floats. Writes need the `X-LedgerCore: 1` header (CSRF guard). See [`docs/ui_backend_dependencies.md`](docs/ui_backend_dependencies.md) for the endpoint-to-procedure map.

### Tests for the web app and API

```powershell
.\.venv\Scripts\python.exe -m pip install -r api\requirements-dev.txt playwright
.\.venv\Scripts\python.exe -m pytest api\tests -q             # API, needs the DB env vars
.\.venv\Scripts\python.exe tests\qa_regression_checks.py       # re-checks every QA database finding
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe web\e2e\e2e_web.py                  # browser end-to-end, API running on :8000
```

The API integration tests, regression checks, and e2e test need a **disposable** database rebuilt from scratch and loaded with `sample_data`; they create customers and move demo money through the procedures. The API connection/safety unit tests also run without database credentials. The regression checks and the e2e test read with a root login (`LEDGERCORE_TEST_ROOT_PASSWORD`) only to verify results.

## Run the Streamlit app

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

1. Load the schema and all procedures above, then `db/90_dev/901_sp_dev_login_as.sql` (the SQL tests use it).
2. Run [`tests/b2_unit_tests.sql`](tests/b2_unit_tests.sql) first, before customer accounts, transactions, statements, or reconciliation runs exist. In the **same Workbench connection**, explicitly execute `SET @b2_test_confirm_disposable = 1;` after confirming the database is disposable, then run the test file. The file does not set this opt-in itself. If the suite stops partway through, discard and rebuild the disposable database rather than trying to clean up its append-only ledger manually.
3. Run [`tests/full_flow_test.sql`](tests/full_flow_test.sql) and [`tests/b1_unit_tests.sql`](tests/b1_unit_tests.sql) as needed, then run [`tests/a1_unit_tests.sql`](tests/a1_unit_tests.sql) last. Review each result set for `FAIL`; B1 may report `SKIP` for checks requiring optional security setup, and some tests leave uniquely tagged rows. The A1 and full-flow tests call global settlement, so do not run them while unrelated inter-bank transfers are pending.

### Optional demo workflow

For a separate demonstration dataset, use a fresh local `ledgercore` setup, log out all app sessions, and run [`sample_data/load_sample_data.sql`](sample_data/load_sample_data.sql) as a developer database login. The loader signs in as the seeded application administrator while opening accounts and posting demo transactions, then logs out; load the samples before rotating that application's `admin@ledgercore.pk` password. Do not run it in the test database: its preflight rejects non-demo customer, transaction, statement, and reconciliation data, and it calls global settlement. To switch a disposable database from tests to demo data, rebuild it with `001_core_tables.sql` and reload the setup files first. The sample loader is not part of database setup or any test file.

The sample loader uses fictional `.invalid` email addresses and the demo-only customer password `LedgerDemo#2026`. It does not update existing customer rows or reset passwords; if reserved demo identities exist without a sample transaction marker, it stops for manual review. Account IDs and generated account numbers differ between fresh installs; running a completed load again reuses its customers, accounts, transaction idempotency keys, statements, and scheduled payment instead of duplicating them, while the database remains sample-only and has no reconciliation run or unrelated records. The scheduled payment is future-dated and is not posted by the loader. Reconciliation is also not run automatically; use the admin page when demonstrating it. The loader's procedures commit some steps internally, so the load is not all-or-nothing. If it stops, do not delete ledger rows or change balances manually; review the reported error and database state before retrying or rebuilding the disposable demo database. A failure before the first sample transaction is posted may require rebuilding the demo database before retrying.

## Scheduled payments

`db/10_group_a/107_ev_scheduled_payments.sql` creates the daily MySQL event as well as `sp_run_scheduled_payments`. The event only runs when the server-wide event scheduler is enabled. Enabling it requires elevated privileges and affects the whole MySQL server; do not change that setting on a shared server without authorization. The procedure can also be called manually by an authorized admin.

## Further documentation

- [`QA_TEST_REPORT.md`](QA_TEST_REPORT.md) — QA findings, fixes, test results and changed files
- [`docs/contract.md`](docs/contract.md) — implemented stored-procedure and ledger contract
- [`docs/production_database_setup.md`](docs/production_database_setup.md) — Railway MySQL demo setup, TLS, credentials, and installer order
- [`docs/ui_backend_dependencies.md`](docs/ui_backend_dependencies.md) — UI features that need backend support, and backend issues found during UI testing
- [`db/00_shared/README.md`](db/00_shared/README.md), [`db/10_group_a/README.md`](db/10_group_a/README.md), and [`db/20_group_b/README.md`](db/20_group_b/README.md) — group-level SQL notes
- [`docs/github_setup.md`](docs/github_setup.md) — repository collaboration workflow
