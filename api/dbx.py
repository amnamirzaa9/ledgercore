"""Thin PyMySQL helpers (same behaviour as app/db.py)."""
import pymysql
import pymysql.cursors

Error = pymysql.MySQLError
NO_PERMISSION = (1142, 1143, 1370)
CONNECTION_LOST = (0, 2006, 2013, 2055)


def connect(s, user, password):
    tls_options = {}
    if s.ssl_ca:
        tls_options = {
            "ssl_ca": s.ssl_ca,
            "ssl_verify_cert": True,
            "ssl_verify_identity": False,
        }
    elif s.host not in ("localhost", "127.0.0.1", "::1"):
        raise RuntimeError("LEDGERCORE_DB_SSL_CA is required for non-local MySQL connections.")
    conn = pymysql.connect(host=s.host, port=s.port, user=user, password=password, database=s.database,
                           charset="utf8mb4", autocommit=True, cursorclass=pymysql.cursors.DictCursor,
                           connect_timeout=5, read_timeout=30, write_timeout=30, **tls_options)
    with conn.cursor() as cur:
        cur.execute("SET time_zone = %s", (s.time_zone,))
    return conn


def call(conn, procedure, *args):
    sql = f"CALL {procedure}({', '.join(['%s'] * len(args))})"
    out = []
    with conn.cursor() as cur:
        cur.execute(sql, args)
        while True:
            if cur.description is not None:
                out.append(list(cur.fetchall()))
            if not cur.nextset():
                break
    return out


def query(conn, sql, args=None):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return list(cur.fetchall())


def code(error):
    return error.args[0] if error.args and isinstance(error.args[0], int) else None


def message(error):
    return str(error.args[1]) if len(error.args) >= 2 else str(error)
