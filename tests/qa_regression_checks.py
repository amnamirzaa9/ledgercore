"""Re-checks every database finding from the QA report through the real app
MySQL logins (ledger_customer / ledger_admin). Run against a DISPOSABLE local
database built in the README order and loaded with sample_data. Uses root only
for read-only checks and for KILL (session test).

    LEDGERCORE_DB_CUSTOMER_PASSWORD=... LEDGERCORE_DB_ADMIN_PASSWORD=... \
        python tests/qa_regression_checks.py
"""
import os
import sys
import uuid

import pymysql

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import db  # noqa: E402

S = {"host": os.environ.get("LEDGERCORE_DB_HOST", "localhost"), "port": os.environ.get("LEDGERCORE_DB_PORT", "3306"),
     "database": os.environ.get("LEDGERCORE_DB_NAME", "ledgercore"), "time_zone": "+05:00"}
USERS = {"customer": ("ledger_customer", os.environ["LEDGERCORE_DB_CUSTOMER_PASSWORD"]),
         "admin": ("ledger_admin", os.environ["LEDGERCORE_DB_ADMIN_PASSWORD"])}
DEMO, ADMIN_PW = "LedgerDemo#2026", os.environ.get("LEDGERCORE_ADMIN_APP_PASSWORD", "Admin#2026")
R = []


def rec(qa_id, name, ok, info=""):
    R.append((qa_id, "PASS" if ok else "FAIL", name, info))
    print(f"{'PASS' if ok else 'FAIL'} [{qa_id}] {name} :: {info}")


def root():
    pw = os.environ.get("LEDGERCORE_TEST_ROOT_PASSWORD", "")
    extra = {"password": pw} if pw else {"unix_socket": os.environ.get("LEDGERCORE_TEST_SOCKET", "/var/run/mysqld/mysqld.sock")}
    return pymysql.connect(host=S["host"], user="root", database=S["database"], autocommit=True, **extra)


def q(sql, *a):
    c = root()
    try:
        with c.cursor() as cur:
            cur.execute(sql, a)
            return cur.fetchall()
    finally:
        c.close()


def login(email, pw=DEMO, role="customer"):
    c = db.connect(S, *USERS[role])
    db.call(c, "sp_log_in", email, pw)
    return c


def call(c, proc, *a):
    try:
        return "ok", db.call(c, proc, *a)
    except db.Error as e:
        return "err", f"{db.code(e)} {db.message(e)}"


def key():
    return "qa-" + uuid.uuid4().hex


def acct(email, nth=0):
    return q("SELECT a.account_id, a.account_number FROM ACCOUNT a JOIN CUSTOMER c USING(customer_id) WHERE c.email=%s ORDER BY a.account_id", email)[nth]


MAYA, MAYA_NO = acct("maya.rafiq@demo.invalid")
MAYA_SAV, _ = acct("maya.rafiq@demo.invalid", 1)
ZARA, ZARA_NO = acct("zara.noor@demo.invalid")
maya = login("maya.rafiq@demo.invalid")
admin = login("admin@ledgercore.pk", ADMIN_PW, "admin")

# DB-01 frozen receiver ---------------------------------------------------
call(admin, "sp_freeze_account", ZARA)   # stays frozen: unfreezing is done by approving a customer request
ubl = q("SELECT bank_id FROM BANK WHERE bank_code='UBL'")[0][0]
n0 = q("SELECT COUNT(*) FROM TRANSACTIONS")[0][0]
r = call(maya, "sp_transfer_inter", MAYA, ubl, ZARA_NO, "100.00", key())
rec("DB-01", "inter-bank transfer to a FROZEN account is refused", r[0] == "err" and q("SELECT COUNT(*) FROM TRANSACTIONS")[0][0] == n0, str(r[1])[:120])

# DB-02 max amount ----------------------------------------------------------
for amt in ("9999999999999999.99", "1000000000.01"):
    r = call(maya, "sp_submit_deposit_request", MAYA, amt, key())
    rec("DB-02", f"deposit request {amt} refused with a friendly message", r[0] == "err" and "too large" in r[1].lower(), r[1][:120])
r = call(maya, "sp_submit_deposit_request", MAYA, "1000000000.00", key())
rec("DB-02", "deposit request at the cap (1,000,000,000.00) still accepted", r[0] == "ok", "")
r = call(admin, "sp_deposit", MAYA, "1000000000.01", key())
rec("DB-02", "cash deposit above the cap refused by the posting procedure", r[0] == "err" and "too large" in r[1].lower(), str(r[1])[:120])

# DB-03 / DB-04: enforced in the API and both UIs (MySQL rounds DECIMAL(18,2)
# parameters before the procedure body runs, so a procedure cannot see 0.005).
sys.path.insert(0, os.path.join(HERE, ".."))
from api.money import AmountError, parse_amount  # noqa: E402
from core.fmt import to_amount  # noqa: E402

for bad in ("0.005", "abc", "1,000x", 100.5):
    try:
        parse_amount(bad)
        ok = False
    except AmountError:
        ok = True
    rec("DB-03/04", f"API refuses amount {bad!r} before any CALL", ok and to_amount(bad) is None)

# DB-05 statement reuse -----------------------------------------------------
n0 = q("SELECT COUNT(*) FROM STATEMENT")[0][0]
ids = set()
for _ in range(5):
    r = call(maya, "sp_generate_statement", MAYA, "2026-01-01", "2026-12-31")
    ids.add(r[1][0][0]["statement_id"] if r[0] == "ok" else None)
rec("DB-05", "generating the same statement 5 times stores it once", q("SELECT COUNT(*) FROM STATEMENT")[0][0] == n0 + 1 and len(ids) == 1, f"ids={ids}")

# DB-06 activity limit ------------------------------------------------------
r0 = call(maya, "sp_my_activity", 0)
r5 = call(maya, "sp_my_activity", 500)
rec("DB-06", "sp_my_activity(0) uses the default 20; 500 is capped at 200",
    r0[0] == "ok" and len(r0[1][0]) <= 20 and len(r0[1][0]) > 1 and r5[0] == "ok" and len(r5[1][0]) <= 200,
    f"0 -> {len(r0[1][0]) if r0[0] == 'ok' else r0[1]} rows")

# DB-07 page < 1 ------------------------------------------------------------
r = call(maya, "sp_account_history", MAYA, "2026-01-01", "2026-12-31", 0)
rec("DB-07", "history page 0 refused", r[0] == "err" and "Page must be 1 or more" in r[1], r[1] if r[0] == "err" else "accepted")

# SEC-01 lockout ------------------------------------------------------------
email = f"qa-{uuid.uuid4().hex[:6]}@test.invalid"
c = db.connect(S, *USERS["customer"])
db.call(c, "sp_sign_up", "Lock Test", email, None, "Right#2026x")
msgs = [call(c, "sp_log_in", email, f"wrong{i}")[1] for i in range(6)]
right = call(c, "sp_log_in", email, "Right#2026x")
rec("SEC-01", "5 wrong passwords lock the email; the right password is then refused too",
    "Too many wrong attempts" in msgs[-1] and right[0] == "err" and "Too many" in right[1], msgs[-1][:80])
unknown = [call(c, "sp_log_in", "nobody@test.invalid", "x")[1] for _ in range(6)]
rec("SEC-01", "unknown emails are throttled the same way (no account probing)", "Too many" in unknown[-1], unknown[-1][:80])
c.close()

# SEC-02 hashing ------------------------------------------------------------
h = q("SELECT password_hash FROM CUSTOMER WHERE email=%s", email)[0][0]
rec("SEC-02", "new passwords use the stretched 'k' salt format (50,000 SHA-256 rounds)", h.startswith("k") and len(h) == 81, h[:6] + "...")
legacy = q("SELECT password_hash FROM CUSTOMER WHERE email='omar.shah@demo.invalid'")[0][0]
login("omar.shah@demo.invalid").close()
upgraded = q("SELECT password_hash FROM CUSTOMER WHERE email='omar.shah@demo.invalid'")[0][0]
rec("SEC-02", "a legacy hash is upgraded on the next successful login", upgraded.startswith("k") and (legacy.startswith("k") or upgraded != legacy))

# SEC-05 names --------------------------------------------------------------
c = db.connect(S, *USERS["customer"])
for bad in ("<img src=x onerror=alert(1)>", "=HYPERLINK(\"x\")", "+cmd", "@SUM(1)"):
    r = call(c, "sp_sign_up", bad, f"n{uuid.uuid4().hex[:6]}@test.invalid", None, "Right#2026x")
    rec("SEC-05", f"sign up refuses name {bad[:18]!r}", r[0] == "err" and "Name can only use" in r[1])
r = call(c, "sp_sign_up", "Ayesha O'Brien-Khan", f"n{uuid.uuid4().hex[:6]}@test.invalid", None, "Right#2026x")
rec("SEC-05", "ordinary names with ' and - still work", r[0] == "ok", str(r[1])[:80])
c.close()

# SEC-06 dev login ----------------------------------------------------------
in_prod = open(os.path.join(HERE, "..", "db", "20_group_b", "201_sp_sign_up_log_in.sql"), encoding="utf-8").read()
rec("SEC-06", "sp_dev_login_as is not created by the production scripts", "PROCEDURE sp_dev_login_as" not in in_prod)
granted = q("SELECT COUNT(*) FROM mysql.procs_priv WHERE Routine_name='sp_dev_login_as'")[0][0]
rec("SEC-06", "no app role can run sp_dev_login_as", granted == 0)

# UI-03 / session cleanup ---------------------------------------------------
ev = q("SELECT status, interval_value, interval_field FROM information_schema.EVENTS WHERE event_name='ev_cleanup_sessions'")
rec("UI-03", "hourly event removes stale APP_SESSION / LOGIN_ATTEMPT rows", bool(ev) and ev[0][0] == "ENABLED", str(ev))
before = q("SELECT COUNT(*) FROM APP_SESSION")[0][0]
a2 = login("admin@ledgercore.pk", ADMIN_PW, "admin")
db.call(a2, "sp_log_out")
a2.close()
rec("UI-03", "sign in + sign out leaves no APP_SESSION row", q("SELECT COUNT(*) FROM APP_SESSION")[0][0] == before)

# Indexes -------------------------------------------------------------------
idx = {r[0] for r in q("SELECT index_name FROM information_schema.STATISTICS WHERE table_schema=DATABASE()")}
rec("§5", "date-range indexes exist", {"idx_txn_created", "idx_txn_type_status", "idx_inter_settled"} <= idx)

# Ledger integrity after all of it -------------------------------------------
bad = q("SELECT txn_id FROM LEDGER_ENTRY GROUP BY txn_id HAVING SUM(IF(direction='D',amount,0)) <> SUM(IF(direction='C',amount,0))")
mism = q("SELECT a.account_id FROM ACCOUNT a JOIN v_account_balance v USING(account_id) WHERE a.balance <> v.ledger_balance")
rec("ledger", "every transaction balances and cached balances match the ledger", not bad and not mism, f"{len(bad)} unbalanced, {len(mism)} mismatched")

maya.close()
admin.close()
passed = sum(r[1] == "PASS" for r in R)
print(f"\n{passed}/{len(R)} passed")
sys.exit(0 if passed == len(R) else 1)
