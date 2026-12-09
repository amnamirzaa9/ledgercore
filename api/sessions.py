"""One MySQL connection per signed-in browser session. No shared pool.

The database ties a login to CONNECTION_ID() (sp_log_in writes APP_SESSION
for this connection), and every customer view/procedure trusts only that.
So each session keeps its own connection for its whole life:
  * opened at sign-in with the customer MySQL login, re-opened with the
    admin login when sp_log_in says the user is an ADMIN;
  * used by one request at a time (a lock per session);
  * closed with sp_log_out on sign-out, after `idle_minutes` with no
    request, or when the connection drops (QA UI-02, UI-03).
The browser only holds a random session id in an HttpOnly cookie.
"""
import logging
import secrets
import threading
import time
from dataclasses import dataclass, field

from . import dbx

log = logging.getLogger("ledgercore.api")

COOKIE = "lc_session"


@dataclass
class Session:
    sid: str
    conn: object
    user: dict
    lock: threading.Lock = field(default_factory=threading.Lock)
    last_used: float = field(default_factory=time.monotonic)
    lookups: list = field(default_factory=list)   # timestamps of account lookups (QA SEC-04)

    @property
    def is_admin(self):
        return self.user.get("role") == "ADMIN"


class SessionStore:
    def __init__(self, settings):
        self.s = settings
        self._items = {}
        self._mutex = threading.Lock()
        self._stop = threading.Event()
        self._reaper = threading.Thread(target=self._reap_loop, daemon=True)
        self._reaper.start()

    # ---------------------------------------------------------------- open
    def _open(self, admin=False):
        s = self.s
        return dbx.connect(s, s.admin_user if admin else s.customer_user,
                           s.admin_password if admin else s.customer_password)

    def sign_in(self, email, password):
        conn = self._open()
        try:
            user = dbx.call(conn, "sp_log_in", email, password)[0][0]
            if user["role"] == "ADMIN" and self.s.admin_user != self.s.customer_user:
                # leave no APP_SESSION row behind for the customer-login connection
                try:
                    dbx.call(conn, "sp_log_out")
                except Exception:
                    log.warning("Could not clear the customer database session before reopening as admin", exc_info=True)
                _close(conn)
                conn = self._open(admin=True)
                user = dbx.call(conn, "sp_log_in", email, password)[0][0]
        except Exception:
            _close(conn)
            raise
        sid = secrets.token_urlsafe(32)
        with self._mutex:
            self._items[sid] = Session(sid, conn, dict(user))
        return self._items[sid]

    def sign_up(self, full_name, email, phone, password):
        conn = self._open()
        try:
            res = dbx.call(conn, "sp_sign_up", full_name, email, phone, password)
            if not res or not res[0] or not isinstance(res[0][0], dict) or "customer_id" not in res[0][0]:
                raise RuntimeError("sp_sign_up returned no customer id")
            return res[0][0]["customer_id"]
        finally:
            _close(conn)

    def public_call(self, procedure, *args):
        conn = self._open()
        try:
            return dbx.call(conn, procedure, *args)
        finally:
            _close(conn)

    # ----------------------------------------------------------------- use
    def get(self, sid):
        if not sid:
            return None
        with self._mutex:
            sess = self._items.get(sid)
        if sess and time.monotonic() - sess.last_used > self.s.idle_minutes * 60:
            self.end(sid)
            return None
        return sess

    def touch(self, sess):
        sess.last_used = time.monotonic()

    def end(self, sid):
        with self._mutex:
            sess = self._items.pop(sid, None)
        if sess:
            with sess.lock:
                try:
                    dbx.call(sess.conn, "sp_log_out")
                except Exception:
                    log.warning("Could not clear the database session during logout", exc_info=True)
                _close(sess.conn)

    def count(self):
        return len(self._items)

    def close_all(self):
        self._stop.set()
        for sid in list(self._items):
            self.end(sid)

    def _reap_loop(self):
        while not self._stop.wait(30):
            limit = self.s.idle_minutes * 60
            now = time.monotonic()
            for sid, sess in list(self._items.items()):
                if now - sess.last_used > limit:
                    self.end(sid)


def _close(conn):
    try:
        conn.close()
    except Exception:
        log.warning("Could not close a database connection", exc_info=True)
