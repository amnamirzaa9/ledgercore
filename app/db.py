"""Small helper for talking to the LedgerCore MySQL database.

The app never writes SQL that changes money. It only CALLs the team's
stored procedures (sp_deposit, sp_transfer_intra, ...) and reads a few
views/tables to show lists. All the rules live in the database.
"""

import pymysql
import pymysql.cursors

# Every MySQL error the app can get (wrong password, SIGNAL from a
# procedure, lost connection, no permission, ...)
Error = pymysql.MySQLError

# MySQL error codes we treat specially
NO_PERMISSION = (1142, 1143, 1370)   # table / column / procedure access denied
CONNECTION_LOST = (0, 2006, 2013)    # closed, "server has gone away", "lost connection"


def connect(settings, user, password):
    """Open one connection. autocommit=True because every procedure
    already does its own START TRANSACTION / COMMIT."""
    return pymysql.connect(
        host=settings["host"],
        port=int(settings["port"]),
        user=user,
        password=password,
        database=settings["database"],
        charset="utf8mb4",
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        # one clock for "today": daily limits, statements and history all use
        # the database's CURDATE() in Pakistan time (QA SEC-07)
        init_command="SET time_zone = '%s'" % settings.get("time_zone", "+05:00").replace("'", ""),
    )


def call(conn, procedure, *args):
    """CALL a stored procedure and return ALL its result sets.

    Returns a list of result sets; each result set is a list of rows
    (dicts). Example: sp_run_settlement returns 2 result sets, so
    call(conn, "sp_run_settlement") -> [[...settled...], [...problems...]]
    """
    placeholders = ", ".join(["%s"] * len(args))
    sql = f"CALL {procedure}({placeholders})"
    results = []
    with conn.cursor() as cur:
        cur.execute(sql, args)
        while True:
            if cur.description is not None:
                results.append(list(cur.fetchall()))
            if not cur.nextset():
                break
    return results


def query(conn, sql, args=None):
    """Run one SELECT and return its rows (list of dicts)."""
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return list(cur.fetchall())


def code(error):
    """MySQL error number, or None."""
    if error.args and isinstance(error.args[0], int):
        return error.args[0]
    return None


def message(error):
    """The human-readable part of a MySQL error. For a SIGNAL in a
    procedure this is exactly the MESSAGE_TEXT we wrote,
    e.g. 'Not enough money in the account'."""
    if len(error.args) >= 2:
        return str(error.args[1])
    return str(error)
