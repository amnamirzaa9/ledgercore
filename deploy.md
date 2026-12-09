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

For the Railway MySQL + Render API demo, follow
[`docs/production_database_setup.md`](docs/production_database_setup.md).
That guide covers the public TCP proxy, persistent storage, TLS verification,
separate remote application accounts, private password placeholders, and the
destructive installer.

`install_prod.sql` is specifically for a **fresh, disposable synthetic demo
database** and includes `sample_data/load_sample_data.sql` once at the end.
Both `install_prod.sql` and `install_all.sql` source
`001_core_tables.sql`, which drops and recreates the complete `ledgercore`
database; neither is an upgrade script. Never run either installer against a
database containing records you need to preserve.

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
| `LEDGERCORE_DB_HOST` | Railway TCP proxy hostname for the Render connection |
| `LEDGERCORE_DB_PORT` | Railway TCP proxy port |
| `LEDGERCORE_DB_NAME` | `ledgercore` |
| `LEDGERCORE_DB_CUSTOMER_USER` | `ledger_customer` (or the configured MySQL account name) |
| `LEDGERCORE_DB_CUSTOMER_PASSWORD` | The matching password in the private production security-script copy |
| `LEDGERCORE_DB_ADMIN_USER` | `ledger_admin` (or the configured MySQL account name) |
| `LEDGERCORE_DB_ADMIN_PASSWORD` | The matching password in the private production security-script copy |
| `LEDGERCORE_DB_SSL_CA` | Render secret-file path to a trusted MySQL CA; enables CA-chain verification |
| `LEDGERCORE_TIME_ZONE` | The intended database/application timezone, e.g. `+05:00` |
| `LEDGERCORE_IDLE_MINUTES` | `15`, or the desired inactive-session timeout |
| `LEDGERCORE_LOGIN_PER_MINUTE` | `10`, or the desired per-IP sign-in limit |
| `LEDGERCORE_COOKIE_SECURE` | `true` when served behind HTTPS |
| `LEDGERCORE_ALLOWED_ORIGINS` | Browser origins allowed when calling the API directly; not needed by the same-origin Vercel proxy |

Both database passwords are required; the API refuses to start without them.
For Railway's external TCP proxy, also set `LEDGERCORE_DB_SSL_CA` to the CA
file path. The current connector verifies the certificate chain but has
hostname verification disabled because the Railway proxy certificate did not
match the configured proxy hostname. This is a known security limitation, not
fully verified TLS. Use only synthetic demo data. The long-term fix is a stable
database endpoint whose certificate SAN matches its hostname, then enable
hostname verification and confirm the handshake before public use.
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
The programmatic Vercel config in `web/vercel.mjs` proxies `/api/*` to the API
and sends all other paths to `index.html`, so both API calls and direct refresh
on React routes work. Set this environment variable in Vercel for every
environment that should deploy:

| Variable | Value |
|---|---|
| `LEDGERCORE_API_ORIGIN` | API's public HTTPS origin only, e.g. `https://api.example.com` (no path, credentials, query, or route) |

The config rejects a missing, non-HTTPS, or malformed origin rather than
silently sending API requests to the SPA. `LEDGERCORE_API_ORIGIN` is used by
Vercel's config and is not a `VITE_*` browser variable. Do not add database
passwords, API secrets, or MySQL credentials to Vercel. The frontend client
uses only relative `/api` paths; do not set `VITE_API_URL`.

The API rewrite keeps requests on the Vercel origin, which is important
because the UI uses an HttpOnly, SameSite=Strict session cookie and
`credentials: "same-origin"`. With this proxy, the API's
`LEDGERCORE_ALLOWED_ORIGINS` does not need the Vercel URL; configure it only if
the browser will call the API directly from a different origin.

If the API is exposed through a Cloudflare Quick Tunnel, its hostname changes
when the tunnel restarts. Update `LEDGERCORE_API_ORIGIN` and redeploy when it
changes. A stable API hostname or named tunnel is preferable for a continuing
demo. Preview deployments proxy to the configured API too; keep them on the
synthetic demo database.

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
   `HttpOnly`, `Secure`, and `SameSite=Strict` (the API must have
   `LEDGERCORE_COOKIE_SECURE=true`).
4. Confirm a sign-out, then sign in again and check a read-only page and one
   non-destructive workflow. Do not test money movement against real data.
5. Check backend logs and MySQL grants if the API starts but database-backed
   requests fail. A healthy `/api/health` response alone does not prove that
   MySQL is reachable.

The API login limiter uses the socket peer address. Verify its behavior behind
the Vercel rewrite: proxying can make multiple visitors share the backend's
observed address, and Vercel does not forward external IPs through an arbitrary
upstream proxy. Do not assume the per-IP limit distinguishes each browser.

For changes to an existing database, use the repository's documented upgrade
steps instead of rerunning the full installer. In particular, never rerun
`install_all.sql` against a database containing records you need to preserve.

This remains a university demo only. The backend currently validates the
MySQL CA chain but not the certificate hostname for the Railway TCP Proxy;
treat that as a residual transport security risk until the endpoint
certificate and hostname can be aligned.
