"""Authentication, the per-user MySQL connection, and safe database calls.

How sessions work (unchanged from the original app):
- Every logged-in browser tab owns ONE MySQL connection. sp_log_in stores
  the login in APP_SESSION for that connection, so the connection must stay
  the same until log out.
- The app first connects with the customer MySQL login. If sp_log_in says
  the user is an ADMIN, it reconnects with the admin MySQL login and logs in
  again there. Customers therefore physically cannot run admin procedures:
  MySQL refuses them (backend-enforced authorization).
- Money only moves through the team's stored procedures.
"""

import logging
import secrets
import uuid

import streamlit as st

import db
from core.config import db_settings, missing_passwords

log = logging.getLogger("ledgercore")


# ---------------------------------------------------------------------------
# Per-run cache. Kept in session_state (NOT a module global) so two users of
# the same Streamlit server can never see each other's cached rows.
# ---------------------------------------------------------------------------
def reset_run_cache():
    st.session_state["_run_cache"] = {}


def run_cache():
    return st.session_state.setdefault("_run_cache", {})


def cached(key, loader):
    cache = run_cache()
    if key not in cache:
        cache[key] = loader()
    return cache[key]


# ---------------------------------------------------------------------------
# Connection + errors
# ---------------------------------------------------------------------------
def is_logged_in():
    return "conn" in st.session_state and "user" in st.session_state


def current_user():
    return st.session_state.get("user")


def is_admin():
    user = current_user()
    return bool(user) and user.get("role") == "ADMIN"


def conn():
    return st.session_state["conn"]


def friendly_error(error):
    """Text that is safe to show: procedure SIGNAL messages are written for
    users; anything else is summarised without server details."""
    code = db.code(error)
    if code in db.NO_PERMISSION:
        return "You don't have permission to do that."
    if code in db.CONNECTION_LOST:
        return "The connection to the database was lost."
    if code == 1644 or (isinstance(code, int) and code >= 45000):
        return db.message(error)
    if code == 1062:
        return "This action was already submitted."
    if code in (1264, 1366, 1265):
        return "That amount or value is not valid. Use up to two decimals and at most PKR 1,000,000,000."
    # Anything else: never show raw MySQL text (QA UI-10). Log it with a
    # short reference the user can quote.
    ref = secrets.token_hex(3).upper()
    log.error("db error ref=%s code=%s: %s", ref, code, db.message(error))
    return f"Something went wrong on our side. Please try again. (Ref {ref})"


def handle_error(error, where=None):
    """Show a database error. A lost connection ends the session."""
    target = where or st
    if db.code(error) in db.CONNECTION_LOST:
        end_session("The connection to MySQL was lost. Please sign in again.")
        st.rerun()
    target.error(friendly_error(error))


def call(procedure, *args, quiet=False, where=None):
    """CALL a stored procedure with parameters. Returns all result sets,
    or None after showing the error."""
    try:
        return db.call(conn(), procedure, *args)
    except db.Error as error:
        if quiet:
            if db.code(error) in db.CONNECTION_LOST:
                handle_error(error)
            return None
        handle_error(error, where)
        return None


def call_or_raise(procedure, *args):
    """CALL a procedure and let db.Error propagate (caller decides how to show it)."""
    return db.call(conn(), procedure, *args)


def read(sql, args=None, quiet_if_no_permission=False, where=None):
    """Run a parameterized SELECT. Returns rows, or None after showing the error."""
    try:
        return db.query(conn(), sql, args)
    except db.Error as error:
        if quiet_if_no_permission and db.code(error) in db.NO_PERMISSION:
            return None
        handle_error(error, where)
        return None


# ---------------------------------------------------------------------------
# Log in / sign up / log out (existing mechanism: sp_sign_up / sp_log_in)
# ---------------------------------------------------------------------------
class MissingSecrets(ValueError):
    pass


def _open(user, password):
    missing = missing_passwords()
    if missing:  # QA SEC-03: never fall back to known demo passwords
        raise MissingSecrets("Database passwords are not set (" + ", ".join(missing) +
                             "). Add them to app/.streamlit/secrets.toml - see secrets.toml.example.")
    return db.connect(db_settings(), user, password)


def _connection_error_text(error):
    if isinstance(error, db.Error):
        if db.code(error) in (1045,):
            return "The app could not sign in to MySQL. Check the database settings."
        if db.code(error) in (2003, 2005):
            return "MySQL is not reachable. Is the server running?"
        return f"Could not connect to MySQL ({db.code(error)})."
    if isinstance(error, MissingSecrets):
        return str(error)
    return "Could not connect to MySQL. Check the database settings."


def log_in(email, password):
    """Returns an error message, or None on success (session is then set)."""
    s = db_settings()
    try:
        c = _open(s["customer_user"], s["customer_password"])
    except (db.Error, ValueError) as error:
        return _connection_error_text(error)

    try:
        user = db.call(c, "sp_log_in", email, password)[0][0]
        if user["role"] == "ADMIN" and s["admin_user"] != s["customer_user"]:
            # admins need the admin MySQL login; the login lives on the
            # connection, so log in again on the new one. Log out first so the
            # customer-login connection leaves no APP_SESSION row (QA UI-03).
            try:
                db.call(c, "sp_log_out")
            except db.Error:
                pass
            c.close()
            c = _open(s["admin_user"], s["admin_password"])
            user = db.call(c, "sp_log_in", email, password)[0][0]
    except db.Error as error:
        try:
            c.close()
        except Exception:
            pass
        return friendly_error(error)

    st.session_state["conn"] = c
    st.session_state["user"] = dict(user)
    return None


def sign_up(full_name, email, phone, password):
    """Returns (customer_id, None) or (None, error message)."""
    s = db_settings()
    try:
        c = _open(s["customer_user"], s["customer_password"])
    except (db.Error, ValueError) as error:
        return None, _connection_error_text(error)
    try:
        res = db.call(c, "sp_sign_up", full_name, email, phone, password)
        return (res[0][0].get("customer_id") if res and res[0] else True), None
    except db.Error as error:
        return None, friendly_error(error)
    finally:
        try:
            c.close()
        except Exception:
            pass


def end_session(note=None):
    """Log out: tell MySQL, close the connection, forget everything
    except the database settings."""
    c = st.session_state.pop("conn", None)
    if c is not None:
        try:
            db.call(c, "sp_log_out")
        except db.Error:
            pass
        try:
            c.close()
        except Exception:
            pass
    for key in list(st.session_state.keys()):
        if key != "db_settings":
            del st.session_state[key]
    if note:
        flash("warning", note)


# ---------------------------------------------------------------------------
# Feedback that survives st.rerun()
# ---------------------------------------------------------------------------
def flash(kind, text):
    """kind: success / info / warning / error. Shown on the next run."""
    st.session_state.setdefault("_flash", []).append((kind, text))


def show_flash():
    for kind, text in st.session_state.pop("_flash", []):
        getattr(st, kind)(text)


def toast(text, icon=":material/check_circle:"):
    """Queue one toast for the next run. The same text is never queued twice,
    and the queue is emptied when shown, so reruns don't repeat it (QA UI-09)."""
    queue = st.session_state.setdefault("_toasts", [])
    if (text, icon) not in queue:
        queue.append((text, icon))


def show_toasts():
    for text, icon in st.session_state.pop("_toasts", []):
        st.toast(text, icon=icon)


# ---------------------------------------------------------------------------
# Idempotency keys: one per form, renewed only after success, so a double
# click or a retry never moves money twice (the procedures dedupe by key).
# ---------------------------------------------------------------------------
def form_key(name):
    key = f"idem_{name}"
    if key not in st.session_state:
        st.session_state[key] = f"ui-{uuid.uuid4().hex}"
    return st.session_state[key]


def renew_key(name):
    st.session_state[f"idem_{name}"] = f"ui-{uuid.uuid4().hex}"


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
def go(page, **params):
    """Open a page (usable as a button callback)."""
    st.session_state["nav"] = page
    for k, v in params.items():
        st.session_state[k] = v


def set_state(key, value):
    st.session_state[key] = value


def pop_state(*keys):
    for key in keys:
        st.session_state.pop(key, None)
