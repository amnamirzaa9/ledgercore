# LedgerCore Streamlit app

The Streamlit interface calls LedgerCore stored procedures for money movement and reads database views/tables for display. It does not write transaction or ledger rows directly. See the [root README](../README.md) for database setup and test prerequisites.

## Features

| Customer pages | Admin pages |
|---|---|
| Home dashboard, balances, notifications, recent activity | Overview and latest transactions |
| Send money within the same bank or to another bank | Cash desk deposits and withdrawals |
| View accounts and open savings/current accounts | Search accounts; freeze or close customer accounts |
| Submit deposit, withdrawal, closure and unfreeze requests | Review pending request workflow |
| Activity feed, date-range history, and balance-at-date | Run settlement and refund failed inter-bank transfers |
| Generate and print account statements | Run reconciliation and review past runs |
| Sign up and log in | View and run scheduled payments |

Same-bank transfers post immediately. Inter-bank transfers remain pending until an administrator runs settlement. The app expects the stored procedures and views from the database setup to be installed.

## Install and run (Windows PowerShell)

From the repository root:

```powershell
Set-Location .\app
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the displayed local URL (normally `http://localhost:8501`). Stop the server with **Ctrl+C** in PowerShell.

## Database configuration

The app defaults to MySQL at `localhost:3306`, database `ledgercore`, with the `ledger_customer` and `ledger_admin` credentials created by `db/20_group_b/299_security_roles.sql`. To override these values, copy [`secrets.toml.example`](secrets.toml.example) to `app/.streamlit/secrets.toml` (create the `.streamlit` directory if needed), then edit its `[mysql]` values. The actual `secrets.toml` is ignored by Git.

The security SQL is optional for database-only work, but the default app logins, role grants, and `v_my_accounts`/`v_my_ledger` views are created there. That script drops and recreates named server-level MySQL users and roles; review it before running on a shared server. If it is not run, configure database credentials and provide equivalent required views/grants before using the app. Do not expose a privileged database password in a shared or production deployment.

The app keeps one MySQL connection per logged-in browser session because `sp_log_in` stores session state for that connection. It first connects with the customer MySQL login; when the database identifies an ADMIN customer, it reconnects with the admin MySQL login.

## Demo logins

- Admin: `admin@ledgercore.pk` / `Admin#2026` (from `009_starting_data.sql`)
- Optional sample customers: `maya.rafiq@demo.invalid`, `omar.shah@demo.invalid`, `zara.noor@demo.invalid`, `hamza.ali@demo.invalid`, `noor.siddiqui@demo.invalid`, or `amina.saleh@demo.invalid`, each with `LedgerDemo#2026` (created by `sample_data/load_sample_data.sql`)
- New customer: use **Sign up** in the login page.

These are coursework credentials only. The sample loader does not reset a customer's password if the matching sample email already exists.

## Database feature mapping

| UI feature | Database interface |
|---|---|
| Sign up / log in / log out | `sp_sign_up`, `sp_log_in`, `sp_log_out` |
| Account list and account opening | `v_my_accounts`, `sp_open_account` |
| Send money | `sp_find_account`, `sp_transfer_intra`, `sp_transfer_inter` |
| Activity and notifications | `sp_my_activity`, `sp_mark_activity_seen` |
| Date-range account history / balance at date | `sp_account_history`, `sp_balance_at` |
| Customer statement | `sp_generate_statement` (header and line result sets) |
| Admin cash desk | `sp_find_account`, `sp_deposit`, `sp_withdraw` |
| Admin account management | `ACCOUNT`, `sp_freeze_account`, `sp_close_account` |
| Customer/approved account-change and cash requests | `ACCOUNT_REQUEST`, `v_my_account_requests`, submit/review procedures |
| Admin settlement and refund | `sp_run_settlement`, `sp_fail_transfer` |
| Admin reconciliation | `sp_run_reconciliation`, `RECON_RUN`, `RECON_DISCREPANCY` |
| Scheduled payments | `SCHEDULED_PAYMENT`, `sp_run_scheduled_payments` |

Stored procedures can return more than one result set. `app/db.py` drains and returns all result sets; for example, statement generation returns a header followed by statement lines, while settlement returns settled transfers followed by problems.
