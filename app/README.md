# LedgerCore interface (Streamlit)

A banking-app style website for LedgerCore. Customers and the admin use the bank through it.
It only **calls the team's stored procedures**, so every money rule
(balance, daily limit, locking, safe retry, security) is checked by the database, not by the app.

| Customer | Admin |
|---|---|
| Sign up, log in | Log in |
| **Home:** total balance, account cards, notifications ("💰 Received Rs 2,000 from Sara K."), recent activity | **Overview:** customers, accounts, money held, transactions today, latest transactions |
| **Send money** in 3 steps (details → confirm → receipt), same bank or other bank | **Accounts:** search, freeze or close |
| **Deposit & withdraw** with quick amounts and a receipt | **Settlement:** waiting transfers, run settlement, refund failed ones |
| **My accounts:** cards + open a new account | **Reconciliation:** run it, see if the books balance |
| **Activity:** money in / out grouped by day, plus search by date and balance at a date | **Scheduled payments** |
| **Statement:** opening / closing balance and every line, printable | |

Pop-up messages appear for every action, and when money arrives from someone else.

## Run it (Windows PowerShell)

1. Load the database first: every file in `db/` in number order (see the main README).
   For the logins `ledger_customer` and `ledger_admin` to exist, B1's
   `db/20_group_b/206_security_roles.sql` must be loaded.
2. Install the Python packages (once):
   ```powershell
   cd ledgercore\app
   python -m pip install -r requirements.txt
   ```
3. Start the app:
   ```powershell
   python -m streamlit run app.py
   ```
   Your browser opens at **http://localhost:8501**. Press **Ctrl + C** in PowerShell to stop it.

## Logging in

- **Admin:** `admin@ledgercore.pk` / `Admin#2026` (made by B1's starting data)
- **Customers:** click **Sign up** in the app, then log in.

These passwords are for the class demo only.

## If it can't connect

Open **Database settings (for developers)** in the sidebar of the login page and check
the host, port and MySQL logins. Before B1's `206_security_roles.sql` is loaded, put
`root` and your root password in both login fields.
You can also copy `secrets.toml.example` to `.streamlit/secrets.toml` (inside `app/`) and
change the values there (that file is never uploaded to GitHub).

## How it works

- **One MySQL connection per user.** `sp_log_in` remembers who logged in on that
  connection, so the app keeps the same connection until **Log out**.
- Everyone first connects as `ledger_customer`. If `sp_log_in` says the user is an
  **ADMIN**, the app reconnects as `ledger_admin` and logs in again there, because
  customers are not allowed to call admin procedures.
- **Send money:** the customer types the receiver's account number. `sp_find_account`
  (A1, `db/10_group_a/108_sp_find_account.sql`) finds the account and shows the
  receiver's first name + initial. Same bank → `sp_transfer_intra`, other bank →
  `sp_transfer_inter`.
- **Safe retry:** every form has its own idempotency key that only changes after the
  action succeeds, so pressing a button twice can never move money twice.

- **Activity and notifications:** `sp_my_activity` (A1, `db/10_group_a/109_sp_my_activity.sql`)
  gives friendly titles like "Received from Sara K. (MCB)" and a "new" flag;
  `sp_mark_activity_seen` is "Mark all as read".
- **Look:** `.streamlit/config.toml` sets the light theme and colours. The styles are in
  the `CSS` block at the top of `app.py`. Tables are plain HTML (no pandas), because some
  Windows security settings block pandas' files.

## Needed from B1 (206_security_roles.sql)

So that customers can use every screen, the customer role also needs:
```sql
-- add 'sp_find_account', 'sp_my_activity' and 'sp_mark_activity_seen'
-- to the customer procedure list, and:
GRANT SELECT ON ledgercore.BANK         TO 'ledger_customer_role';
GRANT SELECT ON ledgercore.ACCOUNT_TYPE TO 'ledger_customer_role';
```
