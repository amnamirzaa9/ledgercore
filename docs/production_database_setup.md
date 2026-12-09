# Railway MySQL setup for a remote demo

This guide covers a **synthetic university demo**, not a real banking
production system. The database, API, and sample accounts are not suitable for
real financial or personal data. Deploy only to a new, disposable database
containing the included synthetic records.

The root [Vercel deployment guide](../deploy.md) covers the web/API hosting
commands. This page is authoritative for the Railway database and
`install_prod.sql` workflow.

## Requirements and Railway setup

- MySQL **8.0.16 or newer**.
- A Railway MySQL service with a **persistent volume** mounted at the MySQL
  data directory. For the standard MySQL image this is usually
  `/var/lib/mysql`; confirm the image's configured data directory and verify
  it with `SELECT @@datadir;`. Back up the volume before changing or replacing
  the database service.
- A Railway database administrator login for the one-time schema installation.
  It must be allowed to create/drop the `ledgercore` schema, tables, routines,
  triggers, events, roles, users, and grants. Railway-managed MySQL
  permissions can vary; stop if the service does not allow a required
  operation rather than weakening the role model.
- Public TCP access enabled for the MySQL service. In Railway, open the MySQL
  service's **Settings → Networking → TCP Proxy**, enable a proxy for the
  MySQL listening port (normally 3306), and record the generated hostname and
  proxy port. Render connects to this external TCP endpoint, not Railway's
  private hostname. Railway documents TCP Proxy as raw TCP forwarding; it
  does not create a source-IP allowlist for Render.
- Configure and verify MySQL TLS before sending credentials over the public
  proxy. Obtain the MySQL server CA certificate through a trusted channel and
  provide it to Render as a secret file. The backend validates the CA chain
  when `LEDGERCORE_DB_SSL_CA` points to that file, but currently disables
  hostname verification because the Railway TCP Proxy certificate did not
  match the proxy hostname. This is a known transport-security limitation;
  it is not equivalent to fully verified TLS. Use only synthetic demo data.
  The long-term fix is a stable endpoint with a certificate SAN matching its
  hostname, followed by enabling and verifying hostname checking in the API.

Railway's TCP Proxy exposes the database to external connections and may incur
egress charges. The MySQL account host `%` used below matches connections from
any source host; it **does not** restrict access to Render. Use strong unique
passwords, TLS, and any network controls the host offers. Do not describe `%`
as a Render-only restriction.

## Credentials and environment

Create two strong, unique passwords with a password manager. They are for the
MySQL application accounts—not the Railway administrator account. Use the
same values in the private SQL copy and these Render environment variables:

| Render variable | Value |
|---|---|
| `LEDGERCORE_DB_HOST` | Hostname from Railway's public TCP proxy |
| `LEDGERCORE_DB_PORT` | Port from Railway's public TCP proxy |
| `LEDGERCORE_DB_NAME` | `ledgercore` |
| `LEDGERCORE_DB_CUSTOMER_USER` | `ledger_customer` |
| `LEDGERCORE_DB_CUSTOMER_PASSWORD` | Password assigned to `ledger_customer` |
| `LEDGERCORE_DB_ADMIN_USER` | `ledger_admin` |
| `LEDGERCORE_DB_ADMIN_PASSWORD` | Password assigned to `ledger_admin` |
| `LEDGERCORE_DB_SSL_CA` | Render secret-file path to the trusted MySQL CA certificate |
| `LEDGERCORE_TIME_ZONE` | Application/database time zone, e.g. `+05:00` |
| `LEDGERCORE_IDLE_MINUTES` | `15` |
| `LEDGERCORE_LOGIN_PER_MINUTE` | `10` |
| `LEDGERCORE_COOKIE_SECURE` | `true` |
| `LEDGERCORE_ALLOWED_ORIGINS` | Direct browser origins only; not required for the same-origin Vercel proxy |

Use the Railway-generated proxy hostname and port, but **do not** use Railway
root/administrator credentials for either application account. Do not place
database values in Vercel `VITE_*` variables or commit them to the repository.
`LEDGERCORE_DB_SSL_CA` enables PyMySQL TLS with CA-chain validation; the API
currently passes `ssl_verify_identity=False` for the Railway proxy mismatch.
The API rejects non-local database connections if the CA path is missing;
local loopback development may continue without TLS. Do not describe the
current remote connection as hostname-verified.

### Prepare private credential files

The tracked production security script contains conspicuous password
placeholders. Do not run it directly. Make private copies from the repository
root:

```powershell
Copy-Item install_prod.sql install_prod.local.sql
Copy-Item db\20_group_b\299_security_roles_prod.sql db\20_group_b\299_security_roles_prod.local.sql
```

In the private security copy, replace both
`__REPLACE_WITH_LEDGERCORE_DB_CUSTOMER_PASSWORD__` and
`__REPLACE_WITH_LEDGERCORE_DB_ADMIN_PASSWORD__` with the unique passwords.
In `install_prod.local.sql`, change the source line for the production
security script to:

```text
SOURCE db/20_group_b/299_security_roles_prod.local.sql;
```

These exact private filenames are ignored by Git. Confirm they remain
untracked/ignored and never paste passwords into committed files, chat, logs,
or shell command arguments. Keep the Render values synchronized with the
passwords used by the private SQL copy.

`CREATE USER IF NOT EXISTS` does **not** change an existing account's
password. For an already-existing `ledger_customer`@`%` or `ledger_admin`@`%`,
change it separately using `ALTER USER` in a private administrator session,
then update the matching Render secret. Do not use the Railway administrator
login in the API.

## Install on a fresh demo database

**Destructive warning:** `install_prod.sql` uses the normal dependency order,
but its first schema file, `001_core_tables.sql`, drops and recreates the
entire `ledgercore` database. It is not an upgrade, migration, or repair
script. Do not run it on an existing/shared database or one containing data
that must be retained. Create a new disposable Railway MySQL service/database
for this demo and verify its identity before proceeding.

From the repository root, start the MySQL command-line client with the
Railway public TCP proxy and the one-time database administrator account.
Enter that administrator password at the prompt:

```powershell
mysql --host=YOUR_PROXY_HOST --port=YOUR_PROXY_PORT --user=YOUR_DB_ADMIN --password
```

Use the MySQL client's verified TLS options for the connection if available.
For MySQL 8 clients, `--ssl-mode=VERIFY_IDENTITY` and the trusted CA file
(`--ssl-ca=PATH_TO_CA_FILE`) verify both the chain and hostname. If that
verification fails for the proxy hostname, stop and resolve the certificate
mismatch rather than weakening client verification. The API currently has
hostname verification disabled as documented above, so a successful API
connection alone does not establish hostname identity. Then, in the client,
run the private installer:

```text
SOURCE install_prod.local.sql;
```

`SOURCE` paths resolve relative to the repository root. Read all output and
stop on the first error. Do not treat a partially executed install as
successful; because the schema is disposable, rebuild a fresh database and
retry after fixing the reported issue.

### Exact execution order

`install_prod.local.sql` sources these files in this order:

1. `db/00_shared/001_core_tables.sql` — drops/recreates `ledgercore` and builds
   the core schema.
2. `db/00_shared/009_starting_data.sql` — banks, account types, system
   accounts, and application admin.
3. `db/00_shared/040_a2_transactions_ledger.sql` — transaction/ledger tables,
   foreign keys, and ledger triggers.
4. `db/20_group_b/201_sp_sign_up_log_in.sql` — authentication and session
   routines/functions.
5. Group A, numerical order: `101_sp_post_entries.sql`,
   `102_sp_deposit_withdraw.sql`, `103_sp_transfer_intra.sql`,
   `104_sp_transfer_inter.sql`, `105_sp_run_settlement.sql`,
   `106_sp_fail_transfer.sql`, `107_ev_scheduled_payments.sql`,
   `108_sp_find_account.sql`, `109_sp_my_activity.sql`.
6. Group B, dependency order: `202_sp_history_balance_at.sql`,
   `203_create_reporting_tables.sql`, `204_v_account_balance.sql`,
   `205_sp_freeze_account.sql`, `206_sp_close_account.sql`,
   `207_sp_open_account.sql`, `208_sp_generate_statement.sql`,
   `209_sp_run_reconciliation.sql`, `210_workflow_requests.sql`,
   `211_qa_hardening.sql`.
7. `db/20_group_b/299_security_roles_prod.local.sql` — separate remote
   customer/admin accounts, roles, default roles, and least-privilege grants.
8. `sample_data/load_sample_data.sql` — included once, last, after all required
   schema objects, starting data, users, and grants exist.

The installer intentionally does not include `db/90_dev/` or `tests/` scripts.
Keep the original `install_all.sql` unchanged for local development.

## Sample data and credentials

The last step loads the existing synthetic demo dataset: six fictional
`.invalid` customer emails, seven customer accounts, deposits, a withdrawal,
intra-bank and inter-bank transfers, global inter-bank settlement, a
future-dated scheduled payment, and statements. Its preflight checks reject
unrelated customer, transaction, statement, reconciliation, or scheduled
payment data; its final checks compare ledger totals and cached balances.
Settlement is global, which is why the loader must only run on this fresh
demo database.

The installer sources the loader exactly once. Do not manually source it
again after a successful install. A completed load has reserved idempotency
keys, but this is not a recovery mechanism for partial failures: inspect the
error and rebuild the disposable database if the load stopped partway through.
The loader uses the shared sample password `LedgerDemo#2026` for the six
customer accounts.

The seeded application administrator is `admin@ledgercore.pk` with the known
password `Admin#2026`. Both this password and the sample-customer password are
public repository defaults. Rotate the administrator password, and any
sample-account passwords that will be publicly reachable, before a public
demonstration. The loader authenticates as this seeded administrator while it
creates accounts and posts sample transactions, then logs out. Complete the
installer and sample load before rotating that application password. The
database login `ledger_admin` is a separate MySQL account; changing its
password does not rotate the application administrator.

To rotate an application password, use a private DBA session or an
untracked one-time SQL file. Do not commit the plaintext password or save it
in a shared query history. Generate a fresh salt and store the hash in the
existing schema format:

```sql
SET @new_password = 'SET_THIS_PRIVATELY';
SET @new_salt = fn_new_salt();
UPDATE CUSTOMER
SET password_hash = CONCAT(@new_salt, ':', fn_hash_password(@new_salt, @new_password))
WHERE email = 'admin@ledgercore.pk' AND role = 'ADMIN';
SELECT ROW_COUNT() AS rows_updated;
SET @new_password = NULL;
```

Require exactly one updated row. Repeat with each demo customer's email and a
unique password if those accounts will be exposed. A zero or unexpected row
count is a reason to stop and inspect the target database. Never put the
replacement password in a tracked file.

## Verify the install and TLS

Run these checks as a database administrator after the installer reports
success:

```sql
SELECT VERSION() AS mysql_version, DATABASE() AS selected_database, @@datadir AS data_directory;
SHOW VARIABLES LIKE 'event_scheduler';
SHOW PROCEDURE STATUS WHERE Db = 'ledgercore';
SHOW FUNCTION STATUS WHERE Db = 'ledgercore';
SHOW TRIGGERS FROM ledgercore;
SHOW EVENTS FROM ledgercore;
SHOW GRANTS FOR 'ledger_customer_role';
SHOW GRANTS FOR 'ledger_admin_role';
SHOW GRANTS FOR 'ledger_customer'@'%';
SHOW GRANTS FOR 'ledger_admin'@'%';
```

Confirm the routine/function lists include the expected application objects,
the triggers include the append-only ledger protections, and the events
include scheduled payments and session cleanup. `event_scheduler` must be
`ON` for scheduled events to run; managed services may prevent enabling it.
Do not broaden privileges to work around a provider restriction.

Check sample identities, accounts, transaction markers, and ledger-derived
balances:

```sql
SELECT customer_id, full_name, email, role
FROM CUSTOMER
WHERE email IN (
  'maya.rafiq@demo.invalid', 'omar.shah@demo.invalid',
  'zara.noor@demo.invalid', 'hamza.ali@demo.invalid',
  'noor.siddiqui@demo.invalid', 'amina.saleh@demo.invalid'
)
ORDER BY email;

SELECT c.email, COUNT(a.account_id) AS customer_accounts
FROM CUSTOMER c
LEFT JOIN ACCOUNT a
  ON a.customer_id = c.customer_id AND a.account_kind = 'CUSTOMER'
WHERE c.email LIKE '%@demo.invalid'
GROUP BY c.email
ORDER BY c.email;

SELECT txn_id, txn_type, status, amount, idempotency_key
FROM TRANSACTIONS
WHERE idempotency_key LIKE 'LC-DEMO-v1-%'
ORDER BY txn_id;

SELECT c.email, a.account_number, a.balance AS cached_balance, v.ledger_balance
FROM ACCOUNT a
JOIN CUSTOMER c ON c.customer_id = a.customer_id
JOIN v_account_balance v ON v.account_id = a.account_id
WHERE c.email LIKE '%@demo.invalid'
ORDER BY c.email, a.account_number;
```

For TLS, test with a MySQL client using both `VERIFY_IDENTITY` and the same CA
file configured on Render. A successful session should report a non-empty
`Ssl_cipher`:

```sql
SHOW SESSION STATUS LIKE 'Ssl_cipher';
```

The API's PyMySQL connection enables CA-chain validation when
`LEDGERCORE_DB_SSL_CA` is set and rejects non-local connections without it.
Hostname verification is currently disabled for the Railway proxy mismatch;
an invalid CA or TLS handshake still fails rather than falling back to
plaintext. Test MySQL clients with `VERIFY_IDENTITY`; treat a hostname
mismatch as unresolved and use only synthetic data until a matching endpoint
certificate is available.

## Existing tests

Do not run tests against the persistent Railway demo database. The SQL/API
tests create data, call settlement, and some perform destructive integrity
checks. Use a disposable local MySQL database rebuilt from the ordinary
development order in the root [README](../README.md), then install
`db/90_dev/901_sp_dev_login_as.sql` for the SQL suites.

From the repository root:

```powershell
python -m pytest api\tests -q
python tests\qa_regression_checks.py
```

The API integration tests require the local database environment variables
and sample-loader data; the API unit/safety tests run without database
credentials. The SQL suites are run in a MySQL client on that disposable
database: run `tests/b2_unit_tests.sql` first after setting
`SET @b2_test_confirm_disposable = 1;` in the same connection, then run
`tests/full_flow_test.sql` and `tests/b1_unit_tests.sql` as needed, and
`tests/a1_unit_tests.sql` last. Review the root README for test prerequisites
and side effects. These suites were not run by this guide's installer.

## Known limitations and cautions

- This is a university demo only; it is not a real banking system and should
  contain no real personal, account, or financial data.
- The database is externally reachable through Railway TCP Proxy. The
  application accounts use `%`, which does not limit access to Render.
- TLS behavior depends on the Railway MySQL server certificate and the
  public proxy hostname. The backend validates the CA chain but currently
  does not verify the hostname. This is a residual security risk; align the
  certificate SAN with a stable endpoint hostname and then enable identity
  verification before using anything beyond synthetic demo data.
- Railway may restrict MySQL roles, user management, event scheduler changes,
  or global settings. Confirm each operation on a fresh disposable service.
- The API keeps database sessions in memory. Run one persistent Render
  instance and one worker; restarts sign out active users and multiple
  replicas can break session affinity.
- The loader is not all-or-nothing. Its settlement step may commit work before
  a later error; rebuild a fresh disposable database after a partial failure
  instead of manually editing ledger rows or balances.
- Back up the persistent volume and verify restores independently. The
  destructive installer must never be used as an upgrade procedure.
