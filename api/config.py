"""API settings, read from environment variables only.

There are NO default passwords (QA SEC-03). The server refuses to start
when a required setting is missing. Copy api/.env.example to api/.env (git-ignored)
or export the variables in your shell.
"""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    database: str
    customer_user: str
    customer_password: str
    admin_user: str
    admin_password: str
    time_zone: str          # every connection uses this zone, so "today" is the DB's today (QA SEC-07)
    idle_minutes: int       # a session with no request for this long is closed
    cookie_secure: bool     # True behind HTTPS
    allowed_origins: tuple  # dev server origins for CORS
    login_per_minute: int = 10  # sign-in / sign-up attempts per minute per IP (QA SEC-01)
    ssl_ca: str = ""


REQUIRED = ("LEDGERCORE_DB_CUSTOMER_PASSWORD", "LEDGERCORE_DB_ADMIN_PASSWORD")


def _load_dotenv():
    path = os.path.join(os.path.dirname(__file__), ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def load() -> Settings:
    _load_dotenv()
    missing = [k for k in REQUIRED if not os.environ.get(k)]
    if missing:
        raise RuntimeError("Missing settings: " + ", ".join(missing) +
                           ". Set them in the environment or in api/.env (see api/.env.example).")
    e = os.environ.get
    host = e("LEDGERCORE_DB_HOST", "localhost")
    ssl_ca = e("LEDGERCORE_DB_SSL_CA", "")
    if host.lower() not in ("localhost", "127.0.0.1", "::1") and not ssl_ca:
        raise RuntimeError("LEDGERCORE_DB_SSL_CA is required for non-local MySQL connections.")
    return Settings(
        host=host,
        port=int(e("LEDGERCORE_DB_PORT", "3306")),
        database=e("LEDGERCORE_DB_NAME", "ledgercore"),
        customer_user=e("LEDGERCORE_DB_CUSTOMER_USER", "ledger_customer"),
        customer_password=e("LEDGERCORE_DB_CUSTOMER_PASSWORD"),
        admin_user=e("LEDGERCORE_DB_ADMIN_USER", "ledger_admin"),
        admin_password=e("LEDGERCORE_DB_ADMIN_PASSWORD"),
        time_zone=e("LEDGERCORE_TIME_ZONE", "+05:00"),
        idle_minutes=int(e("LEDGERCORE_IDLE_MINUTES", "15")),
        cookie_secure=e("LEDGERCORE_COOKIE_SECURE", "false").lower() == "true",
        allowed_origins=tuple(o for o in e("LEDGERCORE_ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o),
        login_per_minute=int(e("LEDGERCORE_LOGIN_PER_MINUTE", "10")),
        ssl_ca=ssl_ca,
    )
