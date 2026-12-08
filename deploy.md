# Deployment guide: Vercel, FastAPI, and MySQL

> **Important:** LedgerCore is a coursework/demo application, not production
> banking software. It uses a custom SHA-256 password scheme, ships with a
> known application-admin password, and has not been designed or certified for
> real financial or personal data. Deploy only for a controlled demo with
> synthetic data. Do not connect real customers, funds, or production records.

This repository deploys as three parts:

1. **Web UI:** the Vite/React app in `web/`, hosted as static files on Vercel.
2. **API:** the FastAPI app in `api/`, hosted on a long-running Python service.
3. **Database:** MySQL 8.0.16+ reachable from the API host.

Do not deploy the API as a Vercel Function. `api/sessions.py` keeps each
signed-in user's MySQL connection and session in process memory. Serverless
instances, multiple API workers, or multiple replicas can route a request to a
different process and lose that session. Run one persistent API process; an
API restart will sign out active users.

## 1. Prepare MySQL

Provision a **new, dedicated** MySQL 8.0.16+ database for the demo. Allow
connections only from the API host, preferably over the provider's private
network. Do not expose MySQL to the public internet.

The API opens one MySQL connection per signed-in browser, plus short-lived
connections for sign-up and sign-in. Set database connection limits with that
in mind.

### Configure database accounts

The SQL script `db/20_group_b/299_security_roles.sql` creates the application
database users with `@localhost` host restrictions and demo passwords. For a
remote MySQL service, the API cannot use those `@localhost` accounts. Use a
private, untracked deployment copy of this SQL file and the installer:

1. Copy `install_all.sql` to `install_prod.sql` and copy
   `db/20_group_b/299_security_roles.sql` to a separate private SQL file.
2. In the private security-script copy, replace the demo passwords with
   strong, unique values and replace **every** `@localhost` occurrence for
   `ledger_customer` and `ledger_admin` with the API host's permitted source
   host/IP. Keep account definitions, role grants, and default-role statements
   consistent. Prefer a stable API egress IP or private network. If the
   provider requires a wildcard host, use it only with a strict database
   network allowlist.
3. In `install_prod.sql`, change the `SOURCE` path for `299_security_roles.sql`
   to the private copy and remove the final sample-data `SOURCE` line.
4. Keep both copies out of source control and remove them after installation.
   Store the resulting MySQL passwords in the API host's environment, not in
   Vercel or source control.

If these MySQL users already exist, `CREATE USER IF NOT EXISTS` will not change
their passwords. Update the MySQL accounts separately and keep the API
environment values in sync.

The API's current MySQL connection helper does not configure TLS options. Do
not send database credentials over an untrusted public network or use a
TLS-required database endpoint until TLS support is added and verified. Use a
trusted private network for a synthetic-data demo.

### Run the install scripts

`install_all.sql` is for a **fresh, disposable install only**:

- It sources `db/00_shared/001_core_tables.sql`, which drops and recreates the
  entire `ledgercore` database. It is not an upgrade script.
- Its final line loads `sample_data/load_sample_data.sql`, which inserts demo
  users and transactions and calls global settlement.
- It requires a privileged MySQL account that can create databases, tables,
  routines, triggers, events, roles, users, and grants. Use a deployment
  administrator account; the API users do not have these privileges.

For a real production database or an existing database, **do not run
`install_all.sql` as-is**. Back up the database, follow the upgrade/setup
instructions in the root `README.md`, and omit the sample-data loader. For a
fresh synthetic-data deployment, prepare the private copies described above
and confirm the target database contains nothing you need before running them.

To run either installer in the MySQL command-line client, start the client
with the repository root as its working directory so the relative `SOURCE`
paths resolve. For example, open a terminal in the repository root and
connect to the target server:

```sh
mysql --host=DB_HOST --port=3306 --user=DB_DEPLOY_ADMIN --password
```

Replace `DB_HOST` and `DB_DEPLOY_ADMIN` with the actual MySQL endpoint and
deployment-administrator account. Enter the administrator password at the
prompt, then run one of these commands:

```text
SOURCE install_all.sql;
```

Use that command **only for a disposable database where demo sample data is
wanted**. For a fresh synthetic-data deployment without sample fixtures, run
the edited copy instead:

```text
SOURCE install_prod.sql;
```

Review the output and stop if any script reports an error; do not continue
with a partially installed database.

`db/00_shared/009_starting_data.sql` also seeds the application administrator
`admin@ledgercore.pk` with the known password `Admin#2026`. The repository has
no supported administrator password-reset workflow. Do not treat this seeded
account as a production credential or use this application for real users.

The database creates scheduled-payment and cleanup events. The MySQL server's
event scheduler must be enabled for them to run; managed providers may restrict
this. Verify the setting with:

```sql
SHOW VARIABLES LIKE 'event_scheduler';
```

## 2. Deploy the FastAPI backend

Choose a Python hosting service that runs a persistent web process and can
reach the MySQL server. Do not choose a serverless or scale-to-zero runtime for
this API. Use the repository root as the service's working directory.

Configure the service with:

- **Python:** 3.10 or newer.
- **Build/install command:** `pip install -r api/requirements.txt`
- **Start command:** `uvicorn api.main:app --host 0.0.0.0 --port $PORT`
- **Instances/workers:** one instance and one Uvicorn worker.

Set these variables in the backend provider's secret/environment settings:

| Variable | Production value |
|---|---|
| `LEDGERCORE_DB_HOST` | MySQL private hostname or approved endpoint |
| `LEDGERCORE_DB_PORT` | MySQL port, usually `3306` |
| `LEDGERCORE_DB_NAME` | `ledgercore` |
| `LEDGERCORE_DB_CUSTOMER_USER` | `ledger_customer` (or the configured MySQL account name) |
| `LEDGERCORE_DB_CUSTOMER_PASSWORD` | The matching MySQL password set in `299_security_roles.sql` |
| `LEDGERCORE_DB_ADMIN_USER` | `ledger_admin` (or the configured MySQL account name) |
| `LEDGERCORE_DB_ADMIN_PASSWORD` | The matching MySQL password set in `299_security_roles.sql` |
| `LEDGERCORE_TIME_ZONE` | The intended database/application timezone, e.g. `+05:00` |
| `LEDGERCORE_IDLE_MINUTES` | `15`, or the desired inactive-session timeout |
| `LEDGERCORE_LOGIN_PER_MINUTE` | `10`, or the desired per-IP sign-in limit |
| `LEDGERCORE_COOKIE_SECURE` | `true` when served behind HTTPS |
| `LEDGERCORE_ALLOWED_ORIGINS` | Comma-separated Vercel production and custom-domain origins, with no spaces or trailing slash |

Both database passwords are required; the API refuses to start without them.
`LEDGERCORE_DB_ADMIN_PASSWORD` is the password for the **MySQL login**
`ledger_admin`, not the web-app administrator's password. Do not put database
credentials in Vercel `VITE_*` variables: Vite variables are public in the
built browser bundle.

After deployment, check the API process at
`https://YOUR_API_HOST/api/health`. This confirms the API is responding; it
does not check database connectivity. Verify database connectivity by loading
the web app and completing a sign-in against the installed demo database.

## 3. Deploy the web app to Vercel

Create a Vercel project connected to this repository and set:

- **Root Directory:** `web`
- **Framework Preset:** Vite
- **Install Command:** `npm ci`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **Node.js:** 20 or newer (Node 22 is the tested version)

The web app calls `/api/...` on its own origin and uses same-origin cookies.
Proxy those requests through Vercel to the deployed API. Add
`web/vercel.json` with the following content, replacing the destination with
the backend's HTTPS origin:

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "rewrites": [
    {
      "source": "/api/:path*",
      "destination": "https://YOUR_API_HOST.example.com/api/:path*"
    },
    {
      "source": "/(.*)",
      "destination": "/index.html"
    }
  ]
}
```

Keep the API rewrite before the SPA fallback. The proxy keeps browser requests
on the Vercel origin, which is important because the UI uses an HttpOnly,
SameSite=Strict session cookie and `credentials: "same-origin"`. Add the
production Vercel URL and any custom UI domain to
`LEDGERCORE_ALLOWED_ORIGINS` on the API host.

No Vercel environment variables are required by the current web client. Do not
add database passwords, API secrets, or MySQL credentials to the Vercel
project. If preview deployments use the same rewrite, they will call the
configured backend too; do not use production customer data for previews.

Deploy from the Vercel dashboard or CLI. For a CLI deployment, run it from
`web/` after linking the project:

```sh
npm ci
npm run build
npx vercel
npx vercel --prod
```

## 4. Verify the deployment

1. Confirm the Vercel site loads at `/signin` and that refreshing a nested route
   still serves the React app.
2. Open `https://YOUR_VERCEL_HOST/api/health`; the Vercel rewrite should return
   the API health response.
3. Sign in with a demo account on a database containing only synthetic demo
   data. Confirm the browser receives an `lc_session` cookie marked
   `HttpOnly`, `Secure`, and `SameSite=Strict`.
4. Confirm a sign-out, then sign in again and check a read-only page and one
   non-destructive workflow. Do not test money movement against real data.
5. Check backend logs and MySQL grants if the API starts but database-backed
   requests fail. A healthy `/api/health` response alone does not prove that
   MySQL is reachable.

For changes to an existing database, use the repository's documented upgrade
steps instead of rerunning the full installer. In particular, never rerun
`install_all.sql` against a database containing records you need to preserve.
