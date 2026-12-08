# LedgerCore Streamlit app

The Streamlit interface implements the LedgerCore Figma designs: a navy sidebar, a light content area, white cards, teal primary actions and status badges. It runs on the existing MySQL backend. Money and account status change only through the team's stored procedures. The app never writes transaction, ledger, balance or status rows itself. See the [root README](../README.md) for database setup.

Screenshots of the implemented screens are in [`../docs/screenshots/`](../docs/screenshots/).

## 1. Prerequisites

- Python 3.10 or newer (tested with 3.13)
- MySQL 8.0.16 or newer, with the LedgerCore schema and procedures loaded (root README, steps 1–9)
- `db/20_group_b/210_workflow_requests.sql` and then `db/20_group_b/299_security_roles.sql` loaded, in that order. The first creates the account-request objects used by the app; the second grants the app roles access to existing objects.

## 2. Virtual environment

Windows PowerShell, from the repository root:

```powershell
Set-Location .\app
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
cd app
python3 -m venv .venv
source .venv/bin/activate
```

## 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

`requirements.txt` needs Streamlit 1.46 or newer (tested with 1.46.0 and 1.68.0), plus PyMySQL and cryptography. No pandas or other frontend framework is needed. Tables and charts are drawn with HTML/CSS. For the automated tests, also install `requirements-dev.txt` (pytest).

## 4. Configure the database connection

The app has **no built-in database passwords** (QA SEC-03). Until they are set it shows "Database passwords are not set" on the sign-in page and does not connect.

1. Copy `secrets.toml.example` to `app/.streamlit/secrets.toml`.
2. Fill in `customer_password` and `admin_password` (the logins created by `299_security_roles.sql`; the demo values are in that file). Host, port and database default to `localhost:3306` / `ledgercore`.

`secrets.toml` is ignored by Git. Every connection runs `SET time_zone = '+05:00'` (change with `time_zone` in `[mysql]`).

`[app] developer_mode = true` adds a "Database settings" panel to the sign-in page. Leave it `false` for demos, so no connection details appear in the UI.

## 5. Database setup reference

Run the SQL files in the order given in the root README. For a demo with data, then run `sample_data/load_sample_data.sql` on a disposable database. On a brand-new MySQL server, read "Known backend issues" below before running `299_security_roles.sql`.

## 6. Start the app

```bash
python -m streamlit run app.py
```

Then open http://localhost:8501.

## 7. Demo logins (verified against the sample data)

| Role | Email | Password |
|---|---|---|
| Admin | `admin@ledgercore.pk` | `Admin#2026` |
| Customer | `maya.rafiq@demo.invalid` (also `omar.shah@…`, `zara.noor@…`, `hamza.ali@…`, `noor.siddiqui@…`, `amina.saleh@…`) | `LedgerDemo#2026` |

New customers can register on the sign-in page. These are coursework credentials only.

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| "MySQL is not reachable" | Start MySQL. Check `host` and `port` in `secrets.toml`. |
| "The app could not sign in to MySQL" | `299_security_roles.sql` has not run, or the MySQL passwords differ. Update `secrets.toml`. |
| Admin dashboard: `Table 'ledgercore.account_request' doesn't exist` | Run `db/20_group_b/210_workflow_requests.sql` against the `ledgercore` database, then run `db/20_group_b/299_security_roles.sql`. Confirm both scripts finish without SQL errors. |
| Customer sees "You don't have permission to do that." | Run `db/20_group_b/299_security_roles.sql` after `210_workflow_requests.sql` so the customer role receives the request-view and procedure grants. Then sign out and back in to open a fresh database connection. |
| Banks or account types missing on Open account | The customer role needs `SELECT` on `BANK` and `ACCOUNT_TYPE` (granted by `299`). |
| `299_security_roles.sql` stops with error 1141, 1147 or 1403 on a new server | See "Known backend issues". |
| Page looks unstyled or wrong | Check that Streamlit is 1.46 or newer: `python -m streamlit version`. |

## Project structure

```text
app/
  app.py              Entry point: page config, router, role check before every page
  db.py               MySQL helper (unchanged): connect, CALL with all result sets, SELECT
  core/
    config.py         Default settings, secrets.toml, developer_mode flag
    session.py        sp_log_in / sp_sign_up / sp_log_out, per-user connection, safe calls,
                      flash messages, idempotency keys, navigation
    fmt.py            Money, account-number, date and label formatting
  services/
    customer.py       Every customer query/procedure call (v_my_* views + customer procedures)
    admin.py          Every admin query/procedure call
  ui/
    theme.py          Design tokens and global CSS
    icons.py          Inline Lucide-style SVG icons; Material Symbols for native buttons
    components.py     Cards, KPIs, badges, tables, stepper, result states, charts, timeline
    layout.py         Sidebar navigation and top bar
  views/
    auth.py           Sign in, create account, registration success
    customer/         dashboard, accounts (list/detail/open), transactions, transfer,
                      cash_requests (deposit/withdrawal), requests, statements
    admin/            dashboard, customers, accounts, transactions, approvals, cash_desk,
                      settlement, scheduled, reconciliation, reports, activity, settings
  tests/              pytest + Streamlit AppTest (DB tests skip when MySQL is unavailable)
```

## Screens and backend mapping

| Screen | Backend used |
|---|---|
| Sign in / Create account / Sign out | `sp_log_in`, `sp_sign_up`, `sp_log_out` |
| Customer dashboard | `v_my_accounts`, `sp_my_activity`, `v_my_account_requests`, `sp_mark_activity_seen` |
| My accounts, Account details | `v_my_accounts`, `ACCOUNT_TYPE`, `sp_account_history`, `sp_balance_at`, `v_my_account_requests` |
| Freeze / unfreeze / closure (customer) | `sp_freeze_account`, `sp_request_account_unfreeze`, `sp_request_account_closure` |
| Open account | `BANK`, `ACCOUNT_TYPE`, `sp_open_account` |
| Transactions (filters, details, CSV) | `sp_my_activity` (latest 200 lines) |
| Transfer money (details → review → done) | `sp_find_account`, `sp_transfer_intra`, `sp_transfer_inter` |
| Deposit / withdrawal request | `sp_submit_deposit_request`, `sp_submit_withdrawal_request` |
| Account requests (+ cancel) | `v_my_account_requests`, `sp_cancel_account_request` |
| Statements (print/CSV) | `sp_generate_statement` |
| Admin dashboard | `CUSTOMER` (granted columns), `ACCOUNT`, `TRANSACTIONS`, `ACCOUNT_REQUEST`, `RECON_RUN`, `INTERBANK_TRANSFER` |
| Customers | `CUSTOMER` (granted columns), `ACCOUNT`, `ACCOUNT_REQUEST` (read-only) |
| Accounts (+ freeze / close) | `ACCOUNT`, `v_account_balance`, `LEDGER_ENTRY`, `sp_freeze_account`, `sp_close_account` |
| Transactions (monitoring, ledger lines) | `TRANSACTIONS`, `LEDGER_ENTRY`, `INTERBANK_TRANSFER` |
| Approval center | `ACCOUNT_REQUEST`, `sp_review_account_request` |
| Cash desk | `sp_find_account`, `sp_deposit`, `sp_withdraw` |
| Settlement center (+ refund) | `sp_run_settlement`, `sp_fail_transfer` |
| Scheduled payments | `SCHEDULED_PAYMENT`, `sp_run_scheduled_payments` |
| Reconciliation | `sp_run_reconciliation`, `RECON_RUN`, `RECON_DISCREPANCY`, `LEDGER_ENTRY` |
| Reports (CSV) | `TRANSACTIONS`, `ACCOUNT`, `BANK` (aggregates) |
| Activity log | Events derived from `ACCOUNT_REQUEST`, `INTERBANK_TRANSFER`, `TRANSACTIONS`, `RECON_RUN` |
| Settings | `BANK`, `ACCOUNT`, `ACCOUNT_TYPE` (read-only) |

## Security model

- **Two MySQL logins.** Customers connect as `ledger_customer`. Its grants allow only the customer procedures, the `v_my_*` views, `BANK` and `ACCOUNT_TYPE`. Admins are reconnected as `ledger_admin`. A customer session therefore cannot run admin procedures even if the UI were bypassed. The tests check this.
- **The database checks ownership.** Views and procedures check the session from `sp_log_in` (`fn_current_customer`, `fn_can_see_account`).
- **The UI also checks the role** before rendering every page. A customer who forges admin navigation is sent back to the customer dashboard. The tests check this too.
- **SQL is parameterized.** Every query passes values as parameters. HTML output escapes all database and user text.
- **Idempotency keys.** Each form has one, and it is renewed only after success, so a double click cannot move money twice.
- **Errors are safe to show.** Procedure `SIGNAL` messages are shown as written. Connection errors are summarised without credentials. Any other database error shows a generic message with a short reference; the detail is only logged on the server (QA UI-10).
- **Amounts are typed as text and parsed with `Decimal`** (QA UI-01): at most two decimals, at most PKR 1,000,000,000, never a float.

## Tests

```bash
python -m pip install -r requirements-dev.txt
# the DB tests read the MySQL passwords from the environment:
LEDGERCORE_DB_CUSTOMER_PASSWORD=... LEDGERCORE_DB_ADMIN_PASSWORD=... python -m pytest -q tests
```

- `test_fmt.py` checks formatting and validation helpers. It needs no database.
- `test_app.py` uses Streamlit AppTest. It checks that the sign-in page renders, that validation works, and that an unreachable database is reported without leaking credentials.
- When MySQL with the sample data is reachable, `test_app.py` also checks role separation:
  - the customer MySQL login is refused admin procedures and tables;
  - a customer cannot read another customer's account;
  - forged admin navigation is blocked.

  It also checks that every customer and admin page renders without exceptions.

## Known backend issues and missing backend features

See [`../docs/ui_backend_dependencies.md`](../docs/ui_backend_dependencies.md).
