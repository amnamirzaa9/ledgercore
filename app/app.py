"""LedgerCore - Streamlit interface (banking-app style).

Run (from this folder):
    python -m pip install -r requirements.txt
    python -m streamlit run app.py

How it works
- Every user (browser tab) gets ONE MySQL connection for as long as they
  are logged in. sp_log_in remembers the user on that connection, so the
  connection must stay the same until log out.
- Customers connect with the MySQL login 'ledger_customer'. If sp_log_in
  says the user is an ADMIN, the app reconnects with 'ledger_admin' and
  logs in again there (customers can't call admin procedures).
- The app never changes money with its own SQL. It only CALLs the team's
  stored procedures, so every rule (balance, limits, locking, security)
  is checked by the database.
- Tables are drawn with plain HTML (no pandas), because some Windows
  security settings block pandas' files.
"""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from html import escape

import streamlit as st

import db

st.set_page_config(page_title="LedgerCore Bank", page_icon="🏦", layout="wide")

# MySQL logins made by B1's 299_security_roles.sql. Can be changed on the
# login page ("Database settings") or in .streamlit/secrets.toml.
DEFAULT_SETTINGS = {
    "host": "localhost",
    "port": "3306",
    "database": "ledgercore",
    "customer_user": "ledger_customer",
    "customer_password": "Customer#2026",
    "admin_user": "ledger_admin",
    "admin_password": "Admin#2026",
}

SETTING_LABELS = {
    "host": "Host",
    "port": "Port",
    "database": "Database",
    "customer_user": "Customer MySQL login",
    "customer_password": "Customer MySQL password",
    "admin_user": "Admin MySQL login",
    "admin_password": "Admin MySQL password",
}

# Page names (also used by the quick-action buttons)
P_HOME = "🏠  Home"
P_SEND = "💸  Send money"
P_ACCOUNTS = "🏦  My accounts"
P_ACTIVITY = "📜  Activity"
P_STATEMENT = "🧾  Statement"
P_A_OVERVIEW = "📊  Overview"
P_A_CASH = "💵  Cash desk"
P_A_ACCOUNTS = "👥  Accounts"
P_A_REQUESTS = "📋  Request review"
P_A_SETTLE = "🔁  Settlement"
P_A_RECON = "✅  Reconciliation"
P_A_SCHED = "⏰  Scheduled payments"

# Money that arrives without the customer doing it (used for notifications):
# transfers from others, inter-bank credits, refunds, and cash paid in at the cash desk
INCOMING_TYPES = {"INTRA_TRANSFER", "SETTLEMENT", "REVERSAL", "DEPOSIT"}
INCOMING_ICON = {"REVERSAL": "🔄", "DEPOSIT": "💵"}
STATE_COLOR = {"Completed": "green", "Delivered": "green", "On its way": "amber", "Failed, refunded": "red"}
STATUS_COLOR = {"ACTIVE": "green", "FROZEN": "blue", "CLOSED": "grey"}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, .stApp, .stMarkdown, button, input, textarea { font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif; }
.stApp { background: #f4f6fb; }
#MainMenu, footer, .stDeployButton, [data-testid="stAppDeployButton"] { display: none !important; }
.block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1180px; }

[data-testid="stSidebar"] { background: linear-gradient(180deg, #0b1f3a 0%, #12345f 100%); }
[data-testid="stSidebar"] * { color: #dbe6f5; }
[data-testid="stSidebar"] .stButton button { background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.25); }
[data-testid="stSidebar"] .stButton button:hover { background: rgba(255,255,255,0.18); border-color: rgba(255,255,255,0.45); }
[data-testid="stSidebar"] [role="radiogroup"] label { padding: 0.55rem 0.75rem; border-radius: 10px; margin: 2px 0; width: 100%; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: rgba(255,255,255,0.08); }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: rgba(255,255,255,0.17); }
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child { display: none; }

.stButton > button, [data-testid="stFormSubmitButton"] > button { border-radius: 12px; font-weight: 600; width: 100%; }
button[kind="primary"], [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(135deg, #2f6fed, #5b4ff5) !important; border: none !important; color: #fff !important;
  box-shadow: 0 6px 16px rgba(47,111,237,0.28); }
[data-testid="stForm"] { background: #fff; border: 1px solid #e5eaf3; border-radius: 18px; padding: 1.2rem 1.3rem 0.8rem; box-shadow: 0 4px 18px rgba(16,35,63,0.05); }
.stTabs [data-baseweb="tab"] { font-weight: 600; }

.lc-title { font-size: 1.85rem; font-weight: 800; color: #10233f; letter-spacing: -0.02em; }
.lc-subtitle { color: #6b7a90; margin: 2px 0 18px; }
.lc-section { font-weight: 700; color: #10233f; font-size: 1.08rem; margin: 22px 0 10px; }
.lc-day { font-size: 0.75rem; font-weight: 700; color: #7a889c; text-transform: uppercase; letter-spacing: 0.06em; margin: 14px 0 0; }

.lc-hero { background: linear-gradient(135deg, #1d4ed8 0%, #6d28d9 100%); color: #fff; border-radius: 22px; padding: 26px 28px;
  box-shadow: 0 14px 34px rgba(45,64,180,0.30); position: relative; overflow: hidden; margin-bottom: 14px; }
.lc-hero:after { content: ""; position: absolute; right: -70px; top: -70px; width: 230px; height: 230px; border-radius: 50%; background: rgba(255,255,255,0.09); }
.lc-hero .label { opacity: 0.85; font-size: 0.9rem; }
.lc-hero .amount { font-size: 2.5rem; font-weight: 800; margin: 4px 0 6px; letter-spacing: -0.03em; }
.lc-hero .sub { opacity: 0.85; font-size: 0.9rem; }

.lc-card { background: #fff; border: 1px solid #e7ecf4; border-radius: 18px; padding: 8px 18px; box-shadow: 0 4px 16px rgba(16,35,63,0.05); margin-bottom: 14px; }
.lc-pad { padding: 18px 20px; }
.lc-acc { background: #fff; border-radius: 18px; padding: 18px 20px; border: 1px solid #e7ecf4; box-shadow: 0 4px 16px rgba(16,35,63,0.05); margin-bottom: 14px; }
.lc-acc .top { display: flex; justify-content: space-between; align-items: center; }
.lc-acc .bank { font-weight: 700; color: #10233f; }
.lc-acc .type { font-size: 0.8rem; color: #6b7a90; }
.lc-acc .num { font-family: ui-monospace, Consolas, monospace; color: #55657c; letter-spacing: 0.06em; margin: 12px 0 4px; font-size: 0.95rem; }
.lc-acc .bal { font-size: 1.55rem; font-weight: 800; color: #10233f; }

.lc-chip { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 0.74rem; font-weight: 600; }
.lc-chip.green { background: #e6f7ef; color: #0f8a5f; }
.lc-chip.amber { background: #fff4db; color: #a86400; }
.lc-chip.red { background: #fde8e8; color: #c22727; }
.lc-chip.blue { background: #e7efff; color: #2f5fd0; }
.lc-chip.grey { background: #eef1f6; color: #55657c; }

.lc-row { display: flex; align-items: center; gap: 14px; padding: 12px 2px; border-bottom: 1px solid #eef1f6; }
.lc-row:last-child { border-bottom: none; }
.lc-icon { width: 42px; height: 42px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 1.15rem; font-weight: 700; flex-shrink: 0; }
.lc-icon.in { background: #e6f7ef; color: #0f8a5f; }
.lc-icon.out { background: #fdecec; color: #c22727; }
.lc-icon.wait { background: #fff4db; color: #a86400; }
.lc-row .main { flex: 1; min-width: 0; }
.lc-row .title { font-weight: 600; color: #10233f; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.lc-row .meta { font-size: 0.8rem; color: #7a889c; margin-top: 2px; }
.lc-row .amt { font-weight: 700; white-space: nowrap; }
.lc-row .amt.in { color: #0f8a5f; }
.lc-row .amt.out { color: #10233f; }
.lc-new { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #2f6fed; margin-left: 7px; vertical-align: middle; }

.lc-notice { background: linear-gradient(135deg, #ecfdf5, #eef6ff); border: 1px solid #c9eedf; border-radius: 18px; padding: 14px 18px; margin-bottom: 10px; }
.lc-notice .t { font-weight: 700; color: #0b6b4a; margin-bottom: 4px; }
.lc-notice .n { display: flex; justify-content: space-between; gap: 10px; padding: 6px 0; border-top: 1px solid rgba(15,138,95,0.12); color: #10233f; font-size: 0.9rem; }
.lc-notice .n:first-of-type { border-top: none; }
.lc-calm { background: #fff; border: 1px dashed #d6deea; border-radius: 18px; padding: 22px 18px; text-align: center; color: #6b7a90; margin-bottom: 10px; }

.lc-receipt { background: #fff; border-radius: 22px; border: 1px solid #e7ecf4; padding: 28px; text-align: center; box-shadow: 0 10px 30px rgba(16,35,63,0.08); max-width: 470px; margin: 6px auto 16px; }
.lc-receipt .tick { width: 64px; height: 64px; border-radius: 50%; background: linear-gradient(135deg, #12b886, #0ca678); color: #fff; font-size: 2rem; display: flex; align-items: center; justify-content: center; margin: 0 auto 12px; box-shadow: 0 8px 20px rgba(18,184,134,0.35); }
.lc-receipt .tick.wait { background: linear-gradient(135deg, #f59f00, #f08c00); box-shadow: 0 8px 20px rgba(245,159,0,0.35); }
.lc-receipt .big { font-size: 2.1rem; font-weight: 800; color: #10233f; }
.lc-receipt .what { color: #55657c; margin-bottom: 14px; }
.lc-receipt table { width: 100%; font-size: 0.9rem; border-collapse: collapse; }
.lc-receipt td { padding: 7px 0; border-top: 1px dashed #e3e8f0; }
.lc-receipt td:first-child { color: #7a889c; text-align: left; }
.lc-receipt td:last-child { text-align: right; font-weight: 600; color: #10233f; }

.lc-stat { background: #fff; border: 1px solid #e7ecf4; border-radius: 18px; padding: 16px 18px; box-shadow: 0 4px 16px rgba(16,35,63,0.05); margin-bottom: 12px; }
.lc-stat .k { font-size: 0.8rem; color: #7a889c; }
.lc-stat .v { font-size: 1.45rem; font-weight: 800; color: #10233f; margin-top: 2px; }
.lc-stat .i { float: right; font-size: 1.3rem; }

.lc-steps { display: flex; gap: 8px; margin: 0 0 16px; }
.lc-step { flex: 1; text-align: center; padding: 8px; border-radius: 10px; background: #eef1f6; color: #7a889c; font-size: 0.85rem; font-weight: 600; }
.lc-step.on { background: #e7efff; color: #2f5fd0; }
.lc-step.done { background: #e6f7ef; color: #0f8a5f; }

.lc-confirm .line { display: flex; justify-content: space-between; padding: 10px 0; border-top: 1px solid #eef1f6; }
.lc-confirm .line:first-child { border-top: none; }
.lc-confirm .k { color: #7a889c; }
.lc-confirm .v { font-weight: 600; color: #10233f; text-align: right; }
.lc-confirm .amount { font-size: 2rem; font-weight: 800; color: #10233f; text-align: center; padding: 6px 0 12px; }

.lc-brand { display: flex; align-items: center; gap: 10px; }
.lc-logo { width: 40px; height: 40px; border-radius: 12px; background: linear-gradient(135deg, #2f6fed, #7c3aed); color: #fff !important; font-weight: 800; display: flex; align-items: center; justify-content: center; }
.lc-brand .name { font-weight: 800; font-size: 1.15rem; }
.lc-brand .tag { font-size: 0.75rem; opacity: 0.7; }
.lc-profile { display: flex; align-items: center; gap: 10px; padding: 12px; border-radius: 14px; background: rgba(255,255,255,0.08); margin: 16px 0 12px; }
.lc-avatar { width: 38px; height: 38px; border-radius: 50%; background: linear-gradient(135deg, #60a5fa, #a78bfa); color: #fff !important; font-weight: 700; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.lc-profile .who { font-weight: 700; color: #fff !important; }
.lc-profile .role { font-size: 0.75rem; opacity: 0.75; }

.lc-login-hero { background: linear-gradient(140deg, #0b1f3a 0%, #1d4ed8 60%, #6d28d9 100%); color: #fff; border-radius: 26px; padding: 38px 34px; min-height: 500px; box-shadow: 0 20px 44px rgba(29,78,216,0.28); }
.lc-login-hero .head { font-size: 2.3rem; font-weight: 800; line-height: 1.15; margin: 26px 0 10px; letter-spacing: -0.02em; }
.lc-login-hero .lead { color: rgba(255,255,255,0.85); margin-bottom: 8px; }
.lc-feature { display: flex; gap: 12px; align-items: flex-start; margin-top: 18px; }
.lc-feature .fi { width: 38px; height: 38px; border-radius: 11px; background: rgba(255,255,255,0.14); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.lc-feature .ft { font-weight: 700; }
.lc-feature .fd { color: rgba(255,255,255,0.78); font-size: 0.88rem; }

.lc-tablewrap { overflow-x: auto; margin-bottom: 14px; }
table.lc-table { width: 100%; border-collapse: collapse; background: #fff; border-radius: 14px; overflow: hidden; font-size: 0.88rem; border: 1px solid #e7ecf4; }
table.lc-table th { background: #f1f4fa; color: #55657c; font-weight: 600; text-align: left; padding: 9px 12px; white-space: nowrap; }
table.lc-table td { padding: 9px 12px; border-top: 1px solid #eef1f6; color: #10233f; }
table.lc-table .num { text-align: right; white-space: nowrap; }
</style>
"""


# =====================================================================
# Small helpers
# =====================================================================
def h(text):
    """Escape text before putting it into HTML (names come from users)."""
    return escape("" if text is None else str(text))


def html(markup):
    """Show HTML. Lines are joined first, so Markdown never turns
    indented HTML into a code block."""
    st.markdown(" ".join(line.strip() for line in markup.splitlines()), unsafe_allow_html=True)


def settings():
    """Database settings: defaults, then .streamlit/secrets.toml if present."""
    if "db_settings" not in st.session_state:
        s = dict(DEFAULT_SETTINGS)
        try:
            s.update({k: str(v) for k, v in dict(st.secrets["mysql"]).items()})
        except Exception:
            pass  # no secrets file: use the defaults
        st.session_state["db_settings"] = s
    return st.session_state["db_settings"]


def money(value):
    if value is None:
        return "-"
    return f"Rs {Decimal(value):,.2f}"


def to_amount(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def mask(number):
    number = str(number or "").strip()
    return f"•••• {number[-4:]}" if len(number) > 4 else number


def spaced(number):
    number = str(number or "").strip()
    return " ".join(number[i:i + 4] for i in range(0, len(number), 4))


def time_ago(moment):
    if not isinstance(moment, datetime):
        return str(moment)
    now = datetime.now()
    seconds = (now - moment).total_seconds()
    if seconds < 60:
        return "Just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if moment.date() == now.date():
        return f"Today, {moment:%H:%M}"
    if moment.date() == (now - timedelta(days=1)).date():
        return f"Yesterday, {moment:%H:%M}"
    return f"{moment:%d %b %Y, %H:%M}"


def day_label(day):
    today = date.today()
    if day == today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    return f"{day:%d %B %Y}"


def greeting():
    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def initials(name):
    parts = [p for p in str(name or "?").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def first_name(user):
    return (str(user.get("full_name") or "there").split() or ["there"])[0]


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def table(rows, labels=None):
    """Draw rows (list of dicts) as a styled HTML table (no pandas)."""
    if not rows:
        return
    labels = labels or {}
    columns = list(rows[0].keys())
    numeric = set()
    for c in columns:
        first = next((r[c] for r in rows if r.get(c) is not None), None)
        if isinstance(first, (int, float, Decimal)) and not isinstance(first, bool):
            numeric.add(c)

    def cls(c):
        return ' class="num"' if c in numeric else ""

    head = "".join(f"<th{cls(c)}>{h(labels.get(c, c.replace('_', ' ').capitalize()))}</th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td{cls(c)}>{h(_cell(r.get(c)))}</td>" for c in columns) + "</tr>"
                   for r in rows)
    html(f'<div class="lc-tablewrap"><table class="lc-table"><thead><tr>{head}</tr></thead>'
         f'<tbody>{body}</tbody></table></div>')


def chip(text, color):
    return f'<span class="lc-chip {color}">{h(text)}</span>'


def page_title(title, subtitle=""):
    html(f'<div class="lc-title">{h(title)}</div><div class="lc-subtitle">{h(subtitle)}</div>')


def section(title):
    html(f'<div class="lc-section">{h(title)}</div>')


def stat(label, value, icon=""):
    html(f'<div class="lc-stat"><span class="i">{h(icon)}</span><div class="k">{h(label)}</div>'
         f'<div class="v">{h(value)}</div></div>')


def steps(current):
    names = ["1 · Details", "2 · Confirm", "3 · Done"]
    parts = []
    for i, name in enumerate(names, start=1):
        state = "done" if i < current else ("on" if i == current else "")
        parts.append(f'<div class="lc-step {state}">{h(name)}</div>')
    html(f'<div class="lc-steps">{"".join(parts)}</div>')


def receipt(big, what, details, waiting=False):
    rows = "".join(f"<tr><td>{h(k)}</td><td>{h(v)}</td></tr>" for k, v in details)
    html(f'<div class="lc-receipt"><div class="tick {"wait" if waiting else ""}">{"⏳" if waiting else "✓"}</div>'
         f'<div class="big">{h(big)}</div><div class="what">{h(what)}</div><table>{rows}</table></div>')


def account_card(a):
    color = STATUS_COLOR.get(a["status"], "grey")
    html(f'<div class="lc-acc"><div class="top"><div><div class="bank">{h(a["bank_name"])}</div>'
         f'<div class="type">{h(str(a["type_name"]).title())} account</div></div>'
         f'{chip(str(a["status"]).title(), color)}</div>'
         f'<div class="num">{h(spaced(a["account_number"]))}</div>'
         f'<div class="bal">{h(money(a["balance"]))}</div></div>')


def activity_html(r, show_account=True):
    money_in = r["direction"] == "C"
    waiting = r["state"] == "On its way"
    icon_class = "wait" if waiting else ("in" if money_in else "out")
    icon = "⏳" if waiting else ("↓" if money_in else "↑")
    meta = [time_ago(r["posted_at"])]
    if show_account:
        meta.append(f"Account {mask(r['my_account'])}")
    state_chip = "" if r["state"] == "Completed" else " " + chip(r["state"], STATE_COLOR.get(r["state"], "grey"))
    new_dot = '<span class="lc-new"></span>' if r.get("is_new") and money_in else ""
    sign = "+" if money_in else "−"
    return (f'<div class="lc-row"><div class="lc-icon {icon_class}">{icon}</div>'
            f'<div class="main"><div class="title">{h(r["title"])}{new_dot}</div>'
            f'<div class="meta">{h(" · ".join(meta))}{state_chip}</div></div>'
            f'<div class="amt {"in" if money_in else "out"}">{sign} {h(money(r["amount"]))}</div></div>')


def activity_list(rows, show_account=True, group_by_day=False):
    if not rows:
        return
    if not group_by_day:
        html(f'<div class="lc-card">{"".join(activity_html(r, show_account) for r in rows)}</div>')
        return
    groups = {}
    for r in rows:
        d = r["posted_at"].date() if isinstance(r["posted_at"], datetime) else r["posted_at"]
        groups.setdefault(d, []).append(r)
    for d, items in groups.items():
        html(f'<div class="lc-day">{h(day_label(d))}</div>')
        html(f'<div class="lc-card">{"".join(activity_html(r, show_account) for r in items)}</div>')


def empty(icon, text):
    html(f'<div class="lc-calm"><div style="font-size:1.8rem">{h(icon)}</div>{h(text)}</div>')


# ---------- messages, toasts, keys, navigation ----------
def flash(kind, text):
    """Message to show after the page reloads (kind: success/info/warning/error)."""
    st.session_state["flash"] = (kind, text)


def show_flash():
    if "flash" in st.session_state:
        kind, text = st.session_state.pop("flash")
        getattr(st, kind)(text)


def notify(text, icon="✅"):
    """Pop-up message, shown after the next reload."""
    st.session_state.setdefault("toasts", []).append((text, icon))


def show_toasts():
    for text, icon in st.session_state.pop("toasts", []):
        st.toast(text, icon=icon)


def form_key(name):
    """Idempotency key for one form. It stays the same until the action
    succeeds, so pressing the button twice can never move money twice."""
    key = f"idem_{name}"
    if key not in st.session_state:
        st.session_state[key] = f"ui-{uuid.uuid4().hex}"
    return st.session_state[key]


def renew_key(name):
    st.session_state[f"idem_{name}"] = f"ui-{uuid.uuid4().hex}"


def go(page):
    """Button callback: open another page."""
    st.session_state["nav"] = page


def set_value(key, value):
    """Button callback: fill in a form field (quick amounts)."""
    st.session_state[key] = value


def clear(key):
    """Button callback: forget a receipt / preview."""
    st.session_state.pop(key, None)


# =====================================================================
# Database calls
# =====================================================================
def conn():
    return st.session_state["conn"]


def handle_error(error):
    if db.code(error) in db.CONNECTION_LOST:
        end_session("The connection to MySQL was lost. Please log in again.")
        st.rerun()
    elif db.code(error) in db.NO_PERMISSION:
        st.error(f"No permission: {db.message(error)}")
    else:
        st.error(db.message(error))


def run(procedure, *args):
    """CALL a procedure. Returns its result sets, or None after showing the error."""
    try:
        return db.call(conn(), procedure, *args)
    except db.Error as error:
        handle_error(error)
        return None


def read(sql, args=None, quiet_if_no_permission=False):
    """Run a SELECT. Returns rows, or None after showing the error."""
    try:
        return db.query(conn(), sql, args)
    except db.Error as error:
        if quiet_if_no_permission and db.code(error) in db.NO_PERMISSION:
            return None
        handle_error(error)
        return None


_RUN_CACHE = {}   # filled once per page load (Streamlit re-runs this file each time)


def my_accounts(active_only=False):
    if "accounts" not in _RUN_CACHE:
        rows = read("SELECT account_id, account_number, bank_name, type_name, balance, status, opened_at "
                    "FROM v_my_accounts ORDER BY account_id")
        _RUN_CACHE["accounts"] = rows or []
    rows = _RUN_CACHE["accounts"]
    return [r for r in rows if r["status"] == "ACTIVE"] if active_only else rows


def activity():
    """The logged-in customer's activity (sp_my_activity), or None if that
    procedure isn't loaded / allowed yet."""
    if "activity" not in _RUN_CACHE:
        try:
            result = db.call(conn(), "sp_my_activity", 100)
            _RUN_CACHE["activity"] = result[0] if result else []
        except db.Error as error:
            if db.code(error) in db.CONNECTION_LOST:
                handle_error(error)
            _RUN_CACHE["activity"] = None
            _RUN_CACHE["activity_error"] = db.message(error)
    return _RUN_CACHE["activity"]


def new_incoming(rows):
    return [r for r in (rows or [])
            if r.get("is_new") and r["direction"] == "C" and r["txn_type"] in INCOMING_TYPES]


def mark_all_read():
    """Button callback."""
    try:
        db.call(conn(), "sp_mark_activity_seen")
    except db.Error as error:
        flash("error", db.message(error))


def toast_new_money():
    """Pop up 'Received Rs ... from ...' once per new payment."""
    rows = activity()
    if not rows:
        return
    done = st.session_state.setdefault("toasted", set())
    fresh = [r for r in new_incoming(rows) if r["entry_id"] not in done]
    for r in fresh[:3]:
        icon = INCOMING_ICON.get(r["txn_type"], "💰")
        st.toast(f"{r['title']} · {money(r['amount'])}", icon=icon)
    if len(fresh) > 3:
        st.toast(f"…and {len(fresh) - 3} more new payments. See Activity.", icon="🔔")
    done.update(r["entry_id"] for r in fresh)


def pick_account(label, key, active_only=True):
    """Drop-down of the user's own accounts. Returns the chosen row."""
    rows = my_accounts(active_only)
    if not rows:
        empty("🏦", "You have no active account yet. Open one on the My accounts page.")
        st.button("Open an account", key=f"{key}_open", on_click=go, args=(P_ACCOUNTS,))
        return None
    by_id = {r["account_id"]: r for r in rows}
    chosen = st.selectbox(
        label, list(by_id), key=key,
        format_func=lambda i: f"{by_id[i]['bank_name']} · {mask(by_id[i]['account_number'])} · {money(by_id[i]['balance'])}",
    )
    return by_id[chosen]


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


# =====================================================================
# Log in / sign up
# =====================================================================
def open_connection(user, password):
    return db.connect(settings(), user, password)


def log_in(email, password):
    s = settings()
    try:
        c = open_connection(s["customer_user"], s["customer_password"])
    except (db.Error, ValueError) as error:
        st.error(f"Could not connect to MySQL: {db.message(error) if isinstance(error, db.Error) else error}")
        return

    try:
        user = db.call(c, "sp_log_in", email, password)[0][0]
        if user["role"] == "ADMIN" and s["admin_user"] != s["customer_user"]:
            # admins need the admin MySQL login; the login lives on the
            # connection, so log in again on the new one
            c.close()
            c = open_connection(s["admin_user"], s["admin_password"])
            user = db.call(c, "sp_log_in", email, password)[0][0]
    except db.Error as error:
        try:
            c.close()
        except Exception:
            pass
        st.error(db.message(error))
        return

    st.session_state["conn"] = c
    st.session_state["user"] = user
    notify(f"Welcome back, {first_name(user)}!", "👋")
    st.rerun()


def sign_up(full_name, email, phone, password, password_again):
    if password != password_again:
        st.error("The two passwords are different.")
        return
    s = settings()
    try:
        c = open_connection(s["customer_user"], s["customer_password"])
        try:
            db.call(c, "sp_sign_up", full_name, email, phone, password)
        finally:
            c.close()
    except (db.Error, ValueError) as error:
        st.error(db.message(error) if isinstance(error, db.Error) else str(error))
        return
    st.success("🎉 Welcome aboard! Your login is ready. Open the **Log in** tab to sign in.")


def settings_box():
    s = settings()
    with st.expander("⚙️ Database settings (for developers)"):
        st.caption("The MySQL logins the app uses. Before B1's 299_security_roles.sql "
                   "is loaded, put root for both.")
        for field, label in SETTING_LABELS.items():
            widget_key = f"cfg_{field}"
            if widget_key not in st.session_state:
                st.session_state[widget_key] = str(s[field])
            kind = "password" if "password" in field else "default"
            s[field] = st.text_input(label, key=widget_key, type=kind)


def login_page():
    left, right = st.columns([1.1, 1], gap="large")
    with left:
        html("""
        <div class="lc-login-hero">
          <div class="lc-brand"><div class="lc-logo">LC</div>
            <div><div class="name">LedgerCore Bank</div><div class="tag">Database Systems project</div></div></div>
          <div class="head">Banking that<br>always adds up.</div>
          <div class="lead">Open accounts, move money and track every rupee, safely.</div>
          <div class="lc-feature"><div class="fi">⚡</div><div><div class="ft">Instant same-bank transfers</div>
            <div class="fd">Money arrives the moment you press send.</div></div></div>
          <div class="lc-feature"><div class="fi">🌍</div><div><div class="ft">Send to other banks</div>
            <div class="fd">Settled bank-to-bank, then credited to the receiver.</div></div></div>
          <div class="lc-feature"><div class="fi">🛡️</div><div><div class="ft">Every rupee double-checked</div>
            <div class="fd">Double-entry ledger: debits always equal credits.</div></div></div>
          <div class="lc-feature"><div class="fi">🔒</div><div><div class="ft">Only your own accounts</div>
            <div class="fd">You can only ever move money out of accounts you own.</div></div></div>
        </div>""")
    with right:
        page_title("Welcome 👋", "Log in, or create your free account in a minute.")
        show_flash()
        tab_login, tab_signup = st.tabs(["Log in", "Sign up"])
        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Email", key="login_email", placeholder="you@example.com")
                password = st.text_input("Password", type="password", key="login_password")
                submitted = st.form_submit_button("Log in", type="primary")
            if submitted:
                log_in(email, password)
        with tab_signup:
            with st.form("signup_form"):
                full_name = st.text_input("Full name", key="signup_name", placeholder="Sara Khan")
                email = st.text_input("Email", key="signup_email", placeholder="sara@example.com")
                phone = st.text_input("Phone (optional)", key="signup_phone", placeholder="03xx xxxxxxx")
                password = st.text_input("Password (at least 8 characters)", type="password",
                                         key="signup_password")
                password_again = st.text_input("Type the password again", type="password",
                                               key="signup_password_again")
                submitted = st.form_submit_button("Create my login", type="primary")
            if submitted:
                sign_up(full_name, email, phone, password, password_again)
        with st.expander("🔑 Demo logins"):
            st.caption("Admin: admin@ledgercore.pk / Admin#2026. Customers: use Sign up. "
                       "(Class demo passwords only.)")
        settings_box()


# =====================================================================
# Customer pages
# =====================================================================
def page_home(user):
    page_title(f"{greeting()}, {first_name(user)} 👋", "Here's what's happening with your money.")
    accounts = my_accounts()
    active = [a for a in accounts if a["status"] == "ACTIVE"]
    total = sum((a["balance"] for a in active), Decimal("0"))
    rows = activity()
    news = new_incoming(rows)

    left, right = st.columns([1.35, 1], gap="large")
    with left:
        plural = "s" if len(active) != 1 else ""
        html(f'<div class="lc-hero"><div class="label">Total balance</div>'
             f'<div class="amount">{h(money(total))}</div>'
             f'<div class="sub">{len(active)} active account{plural} · LedgerCore Bank</div></div>')
        q = st.columns(4)
        q[0].button("💸 Send", key="q_send", on_click=go, args=(P_SEND,))
        q[1].button("🏦 Accounts", key="q_acc", on_click=go, args=(P_ACCOUNTS,))
        q[2].button("📜 Activity", key="q_act", on_click=go, args=(P_ACTIVITY,))
        q[3].button("🧾 Statement", key="q_stmt", on_click=go, args=(P_STATEMENT,))
    with right:
        section("🔔 Notifications")
        if news:
            items = "".join(f'<div class="n"><span>{INCOMING_ICON.get(r["txn_type"], "💰")} '
                            f'{h(r["title"])}<br><small style="color:#7a889c">{h(time_ago(r["posted_at"]))}</small>'
                            f'</span><b style="color:#0f8a5f;white-space:nowrap">+ {h(money(r["amount"]))}</b></div>'
                            for r in news[:4])
            more = f'<div style="font-size:.8rem;color:#55657c;margin-top:4px">+ {len(news) - 4} more</div>' \
                if len(news) > 4 else ""
            html(f'<div class="lc-notice"><div class="t">Money received</div>{items}{more}</div>')
            st.button("Mark all as read", key="mark_read", on_click=mark_all_read)
        elif rows is None:
            empty("🔔", "Notifications will appear here once sp_my_activity is loaded.")
        else:
            empty("✨", "You're all caught up. New payments to you will show up here.")

    section("Your accounts")
    if accounts:
        cols = st.columns(3)
        for i, a in enumerate(accounts):
            with cols[i % 3]:
                account_card(a)
    else:
        empty("🏦", "You don't have an account yet.")
        st.button("Open my first account", key="home_open", on_click=go, args=(P_ACCOUNTS,), type="primary")

    section("Recent activity")
    if rows:
        activity_list(rows[:6])
        st.button("See all activity →", key="home_all", on_click=go, args=(P_ACTIVITY,))
    elif rows is None:
        st.caption("Activity needs the procedure sp_my_activity (db/10_group_a/109_sp_my_activity.sql).")
    else:
        empty("🧾", "No activity yet. Make your first deposit!")


def page_send(user):
    page_title("Send money", "To anyone with a LedgerCore account number, at any bank.")
    done = st.session_state.get("receipt_send")
    preview = st.session_state.get("send_preview")

    # --- step 3: receipt ---
    if done:
        steps(4)
        receipt(money(done["amount"]), done["what"], done["details"], waiting=done["waiting"])
        c1, c2 = st.columns(2)
        c1.button("Send more money", key="send_again", on_click=clear, args=("receipt_send",), type="primary")
        c2.button("Back to home", key="send_home", on_click=go, args=(P_HOME,))
        return

    # --- step 2: confirm ---
    if preview:
        p = preview
        same_bank = p["to_bank_id"] == p["from_bank_id"]
        steps(2)
        arrival = "Instantly" if same_bank else "After the bank runs settlement"
        html(f'<div class="lc-card lc-pad lc-confirm" style="max-width:520px">'
             f'<div class="amount">{h(money(p["amount"]))}</div>'
             f'<div class="line"><span class="k">To</span><span class="v">{h(p["to_name"])}</span></div>'
             f'<div class="line"><span class="k">Account</span><span class="v">{h(spaced(p["to_number"]))}</span></div>'
             f'<div class="line"><span class="k">Bank</span><span class="v">{h(p["to_bank"])}</span></div>'
             f'<div class="line"><span class="k">From</span><span class="v">{h(p["from_bank"])} · {h(mask(p["from_number"]))}</span></div>'
             f'<div class="line"><span class="k">Arrives</span><span class="v">{h(arrival)}</span></div></div>')
        c1, c2, _ = st.columns([1, 1, 1.2])
        confirm = c1.button("Confirm and send", key="send_confirm", type="primary")
        c2.button("Back", key="send_back", on_click=clear, args=("send_preview",))
        if confirm:
            key = form_key("send")
            if same_bank:
                res = run("sp_transfer_intra", p["from_id"], p["to_id"], p["amount"], key)
            else:
                res = run("sp_transfer_inter", p["from_id"], p["to_bank_id"], p["to_number"], p["amount"], key)
            if res is not None:
                row = res[0][0] if res and res[0] else {}
                renew_key("send")
                st.session_state.pop("send_preview", None)
                replayed = row.get("result") == "REPLAYED"
                st.session_state["receipt_send"] = {
                    "amount": p["amount"],
                    "what": (f"was already sent to {p['to_name']}. Nothing was sent twice." if replayed
                             else f"sent to {p['to_name']}" if same_bank
                             else f"is on its way to {p['to_name']}"),
                    "waiting": not same_bank and not replayed,
                    "details": [("To", f"{p['to_name']} · {mask(p['to_number'])}"),
                                ("Bank", p["to_bank"]),
                                ("From", f"{p['from_bank']} · {mask(p['from_number'])}"),
                                ("Reference", f"#{row.get('txn_id', '')}"),
                                ("Time", datetime.now().strftime("%d %b %Y, %H:%M")),
                                ("Status", "Completed" if same_bank else "On its way (arrives after settlement)")],
                }
                notify(f"Sent {money(p['amount'])} to {p['to_name']}" if same_bank
                       else f"{money(p['amount'])} to {p['to_name']} is on its way", "✅")
                st.rerun()
        return

    # --- step 1: details ---
    steps(1)
    account = pick_account("Send from", "send_from")
    if not account:
        return
    with st.form("send_form"):
        to_number = st.text_input("Receiver's account number", placeholder="16-digit account number")
        amount = st.number_input("Amount (Rs)", min_value=0.0, step=500.0, format="%.2f")
        go_next = st.form_submit_button("Continue", type="primary")
    st.caption("Same bank: arrives instantly. Other bank: arrives when the bank runs settlement.")
    if not go_next:
        return

    amt = to_amount(amount)
    if not to_number.strip():
        st.warning("Type the receiver's account number.")
        return
    if amt <= 0:
        st.warning("Enter an amount more than 0.")
        return
    if amt > account["balance"]:
        st.warning(f"You only have {money(account['balance'])} in this account.")
        return
    receiver = run("sp_find_account", to_number.replace(" ", "").strip())
    sender = run("sp_find_account", account["account_number"])
    if not receiver or not receiver[0] or not sender or not sender[0]:
        return
    r, me = receiver[0][0], sender[0][0]
    if r["account_id"] == account["account_id"]:
        st.warning("That's the same account you are sending from.")
        return
    st.session_state["send_preview"] = {
        "from_id": account["account_id"], "from_number": account["account_number"],
        "from_bank": account["bank_name"], "from_bank_id": me["bank_id"],
        "to_id": r["account_id"], "to_number": r["account_number"],
        "to_bank_id": r["bank_id"], "to_bank": r["bank_name"], "to_name": r["holder_name"],
        "amount": amt,
    }
    st.rerun()


def page_accounts(user):
    page_title("My accounts", "Share your account number to receive money.")
    done = st.session_state.get("receipt_open")
    if done:
        receipt("Account opened", f"at {done['bank']}", done["details"])
        st.button("Great!", key="open_done", on_click=clear, args=("receipt_open",), type="primary")

    accounts = my_accounts()
    if accounts:
        cols = st.columns(3)
        for i, a in enumerate(accounts):
            with cols[i % 3]:
                account_card(a)
    else:
        empty("🏦", "You don't have an account yet. Open your first one below.")

    section("Open a new account")
    banks = read("SELECT bank_id, bank_name FROM BANK ORDER BY bank_id", quiet_if_no_permission=True)
    types = read("SELECT account_type_id, type_name, daily_limit FROM ACCOUNT_TYPE "
                 "WHERE type_name <> 'SYSTEM' ORDER BY account_type_id", quiet_if_no_permission=True)
    with st.form("open_account_form"):
        c1, c2 = st.columns(2)
        if banks:
            bank_names = {b["bank_id"]: b["bank_name"] for b in banks}
            bank_id = c1.selectbox("Bank", list(bank_names), format_func=bank_names.get)
        else:
            bank_names = {}
            bank_id = c1.number_input("Bank id", min_value=1, step=1)
        if types:
            type_names = {t["account_type_id"]:
                          f"{str(t['type_name']).title()} · daily limit "
                          f"{money(t['daily_limit']) if t['daily_limit'] is not None else 'none'}"
                          for t in types}
            type_id = c2.selectbox("Account type", list(type_names), format_func=type_names.get)
        else:
            type_id = c2.number_input("Account type id", min_value=1, step=1)
        submitted = st.form_submit_button("Open account", type="primary")
    if banks is None or types is None:
        st.caption("Bank and type names are hidden because customers can't read the BANK and "
                   "ACCOUNT_TYPE tables yet (B1 can add a GRANT SELECT for them).")
    if submitted:
        res = run("sp_open_account", user["customer_id"], int(bank_id), int(type_id))
        if res is not None:
            new = res[0][0] if res and res[0] else {}
            bank = bank_names.get(bank_id, f"bank {bank_id}")
            st.session_state["receipt_open"] = {
                "bank": bank,
                "details": [("Account number", spaced(new.get("account_number", ""))),
                            ("Bank", bank), ("Status", "Active"), ("Balance", money(0))],
            }
            notify(f"New account opened at {bank}", "🎉")
            st.rerun()

    section("Request cash or account changes")
    request_tabs = st.tabs(["Cash requests", "Freeze / closure"])
    with request_tabs[0]:
        account = pick_account("Account", "request_cash_account", active_only=True)
        if account:
            c1, c2 = st.columns(2)
            with c1:
                with st.form("deposit_request_form", clear_on_submit=True):
                    amount = st.number_input("Deposit amount (Rs)", min_value=0.0, step=500.0,
                                             format="%.2f", key="deposit_request_amount")
                    submitted_deposit = st.form_submit_button("Submit deposit request", type="primary")
                if submitted_deposit:
                    amt = to_amount(amount)
                    if amt <= 0:
                        st.warning("Enter an amount more than 0.")
                    elif run("sp_submit_deposit_request", account["account_id"], amt,
                             form_key("deposit_request")) is not None:
                        renew_key("deposit_request")
                        notify("Deposit request submitted for admin review", "💵")
                        st.rerun()
            with c2:
                with st.form("withdraw_request_form", clear_on_submit=True):
                    amount = st.number_input("Withdrawal amount (Rs)", min_value=0.0, step=500.0,
                                             format="%.2f", key="withdraw_request_amount")
                    st.caption("Submitting a request does not reserve funds. Available funds are checked again when an administrator approves it.")
                    submitted_withdraw = st.form_submit_button("Submit withdrawal request", type="primary")
                if submitted_withdraw:
                    amt = to_amount(amount)
                    if amt <= 0:
                        st.warning("Enter an amount more than 0.")
                    elif run("sp_submit_withdrawal_request", account["account_id"], amt,
                             form_key("withdraw_request")) is not None:
                        renew_key("withdraw_request")
                        notify("Withdrawal request submitted for admin review", "💸")
                        st.rerun()

    with request_tabs[1]:
        account = pick_account("Account", "request_account_action", active_only=False)
        if account:
            c1, c2, c3 = st.columns(3)
            if c1.button("Freeze this account", key="customer_freeze", type="primary"):
                if run("sp_freeze_account", account["account_id"]) is not None:
                    notify("Account frozen", "❄️")
                    st.rerun()
            if c2.button("Request unfreezing", key="customer_unfreeze"):
                if run("sp_request_account_unfreeze", account["account_id"],
                       form_key("unfreeze_request")) is not None:
                    renew_key("unfreeze_request")
                    notify("Unfreeze request submitted", "🔓")
                    st.rerun()
            if c3.button("Request closure", key="customer_close"):
                if run("sp_request_account_closure", account["account_id"],
                       form_key("close_request")) is not None:
                    renew_key("close_request")
                    notify("Closure request submitted", "🗂️")
                    st.rerun()

    section("My submitted requests")
    requests = read("""
        SELECT request_id, request_type, amount, status, reason, requested_at, reviewed_at,
               account_number
        FROM v_my_account_requests
        WHERE customer_id = fn_current_customer()
        ORDER BY requested_at DESC, request_id DESC
        LIMIT 50""")
    if requests:
        table(requests, labels={"request_id": "Request #", "account_number": "Account"})
        with st.form("cancel_request_form"):
            request_id = st.number_input("Pending request # to cancel", min_value=1, step=1,
                                         key="cancel_request_id")
            cancel_requested = st.form_submit_button("Cancel pending request", type="secondary")
        if cancel_requested:
            if run("sp_cancel_account_request", int(request_id)) is not None:
                notify("Request cancelled", "🗂️")
                st.rerun()
    elif requests is not None:
        empty("📋", "No requests submitted yet.")


def page_activity(user):
    page_title("Activity", "Every rupee in and out of your accounts.")
    tab_all, tab_dates = st.tabs(["All activity", "Search by date"])

    with tab_all:
        rows = activity()
        if rows is None:
            st.info("Activity needs the procedure sp_my_activity "
                    "(db/10_group_a/109_sp_my_activity.sql). Use **Search by date** meanwhile.")
        else:
            accounts = my_accounts()
            names = {0: "All accounts"}
            names.update({a["account_id"]: f"{a['bank_name']} · {mask(a['account_number'])}" for a in accounts})
            c1, c2 = st.columns(2)
            which = c1.selectbox("Account", list(names), format_func=names.get, key="act_account")
            kind = c2.radio("Show", ["All", "Money in", "Money out"], horizontal=True, key="act_kind")
            shown = [r for r in rows
                     if (which == 0 or r["my_account_id"] == which)
                     and (kind == "All" or (r["direction"] == "C") == (kind == "Money in"))]
            if new_incoming(rows):
                st.button("Mark all as read", key="act_mark_read", on_click=mark_all_read)
            if shown:
                activity_list(shown, show_account=(which == 0), group_by_day=True)
            else:
                empty("🧾", "Nothing to show yet.")

    with tab_dates:
        account = pick_account("Account", "hist_account", active_only=False)
        if not account:
            return
        c1, c2, c3 = st.columns(3)
        from_d = c1.date_input("From", date.today() - timedelta(days=30), key="hist_from")
        to_d = c2.date_input("To", date.today(), key="hist_to")
        page_no = c3.number_input("Page", min_value=1, value=1, step=1, key="hist_page")
        balance = run("sp_balance_at", account["account_id"], to_d)
        if balance and balance[0]:
            stat(f"Balance at the end of {to_d:%d %b %Y}", money(balance[0][0]["balance"]), "💼")
        res = run("sp_account_history", account["account_id"], from_d, to_d, int(page_no))
        if res is None:
            return
        lines = res[0] if res else []
        info = res[1][0] if len(res) > 1 and res[1] else None
        if lines:
            table([{"date": l["posted_at"], "type": str(l["txn_type"]).replace("_", " ").title(),
                    "status": str(l["status"]).title(), "amount": l["amount"], "transaction": l["txn_id"]}
                   for l in lines],
                  labels={"amount": "Amount (+ in / − out)", "transaction": "Ref #"})
        else:
            empty("📭", "No money moved in this period.")
        if info:
            pages = max(int(info["total_pages"] or 0), 1)
            st.caption(f"Page {info['page']} of {pages} · {info['total_lines']} lines in total")


def page_statement(user):
    page_title("Statement", "A printable summary for any period.")
    account = pick_account("Account", "stmt_account", active_only=False)
    if not account:
        return
    with st.form("statement_form"):
        c1, c2 = st.columns(2)
        start = c1.date_input("From", date.today().replace(day=1))
        end = c2.date_input("To", date.today())
        go_make = st.form_submit_button("Make statement", type="primary")
    if not go_make:
        return
    res = run("sp_generate_statement", account["account_id"], start, end)
    if not res:
        return
    head = res[0][0] if res[0] else None
    if head:
        html(f'<div class="lc-card lc-pad"><b>{h(account["bank_name"])}</b> · '
             f'{h(spaced(account["account_number"]))}<br>'
             f'<span style="color:#7a889c">{start:%d %b %Y} – {end:%d %b %Y} · '
             f'statement #{h(head.get("statement_id"))}</span></div>')
        c1, c2, c3 = st.columns(3)
        with c1:
            stat("Opening balance", money(head["opening_balance"]), "📂")
        with c2:
            stat("Closing balance", money(head["closing_balance"]), "📕")
        with c3:
            stat("Change", money(Decimal(head["closing_balance"]) - Decimal(head["opening_balance"])), "📈")
    lines = res[1] if len(res) > 1 else []
    if lines:
        table([{"date": l["posted_at"],
                "money_in": l["amount"] if l["direction"] == "C" else None,
                "money_out": l["amount"] if l["direction"] == "D" else None,
                "balance": l["running_balance"]} for l in lines],
              labels={"money_in": "Money in", "money_out": "Money out"})
        st.caption("Tip: press Ctrl + P to print it or save it as a PDF.")
    else:
        empty("📭", "No money moved in this period.")


# =====================================================================
# Admin pages
# =====================================================================
def admin_overview(user):
    page_title(f"{greeting()}, {first_name(user)} 👋", "Bank overview")
    s = read("""
        SELECT (SELECT COUNT(*) FROM CUSTOMER WHERE role = 'CUSTOMER') AS customers,
               (SELECT COUNT(*) FROM ACCOUNT WHERE account_kind = 'CUSTOMER' AND status <> 'CLOSED') AS accounts,
               (SELECT COALESCE(SUM(balance), 0) FROM ACCOUNT WHERE account_kind = 'CUSTOMER') AS customer_money,
               (SELECT COUNT(*) FROM TRANSACTIONS WHERE txn_type = 'INTER_TRANSFER' AND status = 'PENDING') AS pending,
               (SELECT COALESCE(SUM(amount), 0) FROM TRANSACTIONS
                 WHERE txn_type = 'INTER_TRANSFER' AND status = 'PENDING') AS pending_amount,
               (SELECT COUNT(*) FROM TRANSACTIONS WHERE created_at >= CURDATE()) AS today""")
    if not s:
        return
    s = s[0]
    cols = st.columns(4)
    with cols[0]:
        stat("Customers", f"{s['customers']:,}", "👥")
    with cols[1]:
        stat("Open accounts", f"{s['accounts']:,}", "🏦")
    with cols[2]:
        stat("Customer money", money(s["customer_money"]), "💰")
    with cols[3]:
        stat("Transactions today", f"{s['today']:,}", "📈")
    if s["pending"]:
        st.warning(f"{s['pending']} inter-bank transfer(s) worth {money(s['pending_amount'])} are waiting "
                   "for settlement.")
        st.button("Go to settlement →", key="ov_settle", on_click=go, args=(P_A_SETTLE,), type="primary")
    c1, c2, _ = st.columns([1, 1, 1.4])
    c1.button("💵 Open the cash desk", key="ov_cash", on_click=go, args=(P_A_CASH,))
    c2.button("✅ Run reconciliation", key="ov_recon", on_click=go, args=(P_A_RECON,))

    section("Latest transactions")
    rows = read("""
        SELECT t.txn_id, t.created_at, t.txn_type, fa.account_number AS from_account,
               ta.account_number AS to_account, t.amount, t.status
        FROM TRANSACTIONS t
        JOIN ACCOUNT fa ON fa.account_id = t.from_account_id
        JOIN ACCOUNT ta ON ta.account_id = t.to_account_id
        ORDER BY t.txn_id DESC LIMIT 12""")
    if rows:
        table([{"ref": r["txn_id"], "time": r["created_at"],
                "type": str(r["txn_type"]).replace("_", " ").title(),
                "from": r["from_account"], "to": r["to_account"], "amount": r["amount"],
                "status": str(r["status"]).title()} for r in rows],
              labels={"ref": "Ref #"})
    elif rows is not None:
        empty("🧾", "No transactions yet.")


def desk_reset():
    """Button callback: start with the next customer."""
    for key in ("desk_account", "receipt_desk"):
        st.session_state.pop(key, None)


def desk_form(kind, procedure, verb, customer, cashier):
    """Deposit or withdraw form for the cash desk."""
    amount_key = f"desk_{kind}_amount"
    quick = st.columns(4)
    for col, value in zip(quick, (1000, 5000, 10000, 25000)):
        col.button(f"Rs {value:,}", key=f"q_desk_{kind}_{value}", on_click=set_value,
                   args=(amount_key, float(value)))
    with st.form(f"desk_{kind}_form", clear_on_submit=True):
        amount = st.number_input("Amount (Rs)", min_value=0.0, step=500.0, format="%.2f", key=amount_key)
        submitted = st.form_submit_button(verb, type="primary")
    if not submitted:
        return
    amt = to_amount(amount)
    if amt <= 0:
        st.warning("Enter an amount more than 0.")
        return
    res = run(procedure, customer["account_id"], amt, form_key(f"desk_{kind}"))
    if res is None:
        return
    txn = res[0][0].get("txn_id") if res and res[0] else None
    renew_key(f"desk_{kind}")
    new_balance = None
    if customer.get("balance") is not None:
        new_balance = customer["balance"] + amt if kind == "deposit" else customer["balance"] - amt
        customer["balance"] = new_balance
    st.session_state["desk_account"] = customer
    st.session_state["receipt_desk"] = {
        "amount": amt,
        "what": (f"cash deposited for {customer['holder_name']}" if kind == "deposit"
                 else f"cash paid out to {customer['holder_name']}"),
        "details": [("Customer", customer["holder_name"]),
                    ("Account", f"{customer['bank_name']} · {mask(customer['account_number'])}"),
                    ("New balance", money(new_balance) if new_balance is not None else "-"),
                    ("Reference", f"#{txn}" if txn else "-"),
                    ("Time", datetime.now().strftime("%d %b %Y, %H:%M")),
                    ("Cashier", cashier)],
    }
    notify(f"{money(amt)} {'deposited for' if kind == 'deposit' else 'paid out to'} {customer['holder_name']}",
           "💵")
    st.rerun()


def admin_cash(user):
    page_title("Cash desk", "Record cash a customer pays in or takes out at the counter.")
    done = st.session_state.get("receipt_desk")
    if done:
        receipt(money(done["amount"]), done["what"], done["details"])
        c1, c2, _ = st.columns([1, 1, 1.2])
        c1.button("Next customer", key="desk_next", on_click=desk_reset, type="primary")
        c2.button("Same customer again", key="desk_same", on_click=clear, args=("receipt_desk",))
        return

    customer = st.session_state.get("desk_account")
    if not customer:
        with st.form("desk_find_form"):
            number = st.text_input("Customer's account number", key="desk_number",
                                   placeholder="16-digit account number")
            find = st.form_submit_button("Find account", type="primary")
        st.caption("Ask the customer for their account number. They can see it on their My accounts page.")
        if not find:
            return
        if not number.strip():
            st.warning("Type the customer's account number.")
            return
        res = run("sp_find_account", number.replace(" ", "").strip())
        if not res or not res[0]:
            return
        customer = dict(res[0][0])
        balance = read("SELECT balance FROM ACCOUNT WHERE account_id = %s", (customer["account_id"],))
        customer["balance"] = balance[0]["balance"] if balance else None
        st.session_state["desk_account"] = customer
        st.rerun()

    html(f'<div class="lc-card lc-pad" style="display:flex;align-items:center;gap:14px">'
         f'<div class="lc-avatar" style="width:48px;height:48px;font-size:1.1rem">{h(initials(customer["holder_name"]))}</div>'
         f'<div style="flex:1"><div style="font-weight:700;color:#10233f;font-size:1.1rem">{h(customer["holder_name"])}</div>'
         f'<div style="color:#7a889c">{h(customer["bank_name"])} · {h(spaced(customer["account_number"]))}</div></div>'
         f'<div style="text-align:right"><div style="color:#7a889c;font-size:.8rem">Balance</div>'
         f'<div style="font-weight:800;color:#10233f;font-size:1.3rem">{h(money(customer.get("balance")))}</div></div></div>')
    st.button("Change customer", key="desk_change", on_click=desk_reset)
    tab_in, tab_out = st.tabs(["⬇️ Cash in (deposit)", "⬆️ Cash out (withdraw)"])
    with tab_in:
        desk_form("deposit", "sp_deposit", "Deposit cash", customer, user["full_name"])
    with tab_out:
        desk_form("withdraw", "sp_withdraw", "Pay out cash", customer, user["full_name"])
        st.caption("The database checks the balance and the account type's daily withdrawal limit.")


def admin_accounts(user):
    page_title("Accounts", "Every account in the bank. Freeze or close one below.")
    c1, c2 = st.columns([2, 1])
    search = c1.text_input("Search by name or account number", key="adm_search", placeholder="e.g. Sara or 1234")
    show_bank = c2.checkbox("Show the banks' own CASH / CLEARING accounts", key="adm_show_bank")
    rows = read("""
        SELECT a.account_id, a.account_number,
               COALESCE(c.full_name, '(bank account)') AS owner,
               b.bank_code AS bank, a.account_kind AS kind, t.type_name AS type,
               a.balance, a.status, a.opened_at
        FROM ACCOUNT a
        JOIN BANK b         ON b.bank_id = a.bank_id
        JOIN ACCOUNT_TYPE t ON t.account_type_id = a.account_type_id
        LEFT JOIN CUSTOMER c ON c.customer_id = a.customer_id
        ORDER BY a.account_id""")
    if rows is None:
        return
    if not show_bank:
        rows = [r for r in rows if r["kind"] == "CUSTOMER"]
    if search.strip():
        needle = search.strip().lower()
        rows = [r for r in rows if needle in str(r["owner"]).lower() or needle in str(r["account_number"])]
    if rows:
        table(rows, labels={"account_id": "Id"})
    else:
        empty("🔍", "No accounts match.")

    section("Freeze or close an account")
    with st.form("status_form"):
        c1, c2 = st.columns(2)
        account_id = c1.number_input("Account id", min_value=1, step=1)
        action = c2.radio("Action", ["Freeze", "Close"], horizontal=True)
        go_apply = st.form_submit_button("Apply", type="primary")
    if go_apply:
        procedure = "sp_freeze_account" if action == "Freeze" else "sp_close_account"
        if run(procedure, int(account_id)) is not None:
            notify(f"Account {int(account_id)}: {action.lower()} done", "🔒" if action == "Freeze" else "🗂️")
            st.rerun()


def admin_requests(user):
    page_title("Request review", "Review customer cash and account-change requests.")
    pending = read("""
        SELECT r.request_id, r.requested_at, r.customer_id, c.full_name AS customer,
               r.account_id, a.account_number, r.request_type, r.amount, r.status, r.reason
        FROM ACCOUNT_REQUEST r
        JOIN CUSTOMER c ON c.customer_id = r.customer_id
        JOIN ACCOUNT a ON a.account_id = r.account_id
        WHERE r.status = 'PENDING'
        ORDER BY r.requested_at, r.request_id""")
    if pending is None:
        return

    stat("Pending requests", f"{len(pending)}", "📋")
    if pending:
        table(pending, labels={"request_id": "Request #", "account_number": "Account"})
    else:
        empty("✅", "No requests are waiting for review.")

    section("Approve or reject")
    with st.form("request_review_form"):
        c1, c2 = st.columns(2)
        request_id = c1.number_input("Request #", min_value=1, step=1)
        action = c2.radio("Decision", ["Approve", "Reject"], horizontal=True)
        reason = st.text_input("Reason (required when rejecting)")
        submitted = st.form_submit_button("Submit decision", type="primary")
    if submitted:
        if action == "Reject" and not reason.strip():
            st.warning("Enter a rejection reason.")
        else:
            res = run("sp_review_account_request", int(request_id),
                      action.upper(), reason.strip() if reason.strip() else None)
            if res is not None:
                renew_key("request_review")
                notify(f"Request #{int(request_id)} {action.lower()}d", "✅")
                st.rerun()

    section("Recent request history")
    history = read("""
        SELECT r.request_id, r.request_type, r.amount, r.status, r.reason,
               r.requested_at, r.reviewed_at, r.txn_id,
               c.full_name AS customer, a.account_number
        FROM ACCOUNT_REQUEST r
        JOIN CUSTOMER c ON c.customer_id = r.customer_id
        JOIN ACCOUNT a ON a.account_id = r.account_id
        WHERE r.status <> 'PENDING'
        ORDER BY r.requested_at DESC, r.request_id DESC
        LIMIT 50""")
    if history:
        table(history, labels={"request_id": "Request #", "account_number": "Account"})
    elif history is not None:
        empty("📋", "No reviewed requests yet.")


def admin_settlement(user):
    page_title("Inter-bank settlement", "Move waiting transfers bank to bank and credit the receivers.")
    pending = read("""
        SELECT t.txn_id, t.created_at,
               fa.account_number AS from_account, sb.bank_code AS from_bank,
               i.dest_account_number AS to_account, dbk.bank_code AS to_bank,
               t.amount
        FROM TRANSACTIONS t
        JOIN INTERBANK_TRANSFER i ON i.txn_id = t.txn_id
        JOIN ACCOUNT fa ON fa.account_id = t.from_account_id
        JOIN BANK sb    ON sb.bank_id = i.source_bank_id
        JOIN BANK dbk   ON dbk.bank_id = i.dest_bank_id
        WHERE t.txn_type = 'INTER_TRANSFER' AND t.status = 'PENDING'
        ORDER BY t.txn_id""")
    if pending is None:
        return

    c1, c2 = st.columns(2)
    with c1:
        stat("Waiting transfers", f"{len(pending)}", "⏳")
    with c2:
        stat("Waiting amount", money(sum((r["amount"] for r in pending), Decimal("0"))), "💰")
    if pending:
        table(pending, labels={"txn_id": "Ref #"})
    else:
        empty("✅", "Nothing is waiting. All transfers are settled.")

    if st.button("Run settlement now", key="run_settle", type="primary"):
        res = run("sp_run_settlement")
        if res is not None:
            st.session_state["settle_result"] = res
            notify("Settlement finished", "🔁")
            st.rerun()

    res = st.session_state.get("settle_result")
    if res:
        section("Last settlement run")
        settled = res[0] if res else []
        if settled and "result" in settled[0]:
            st.info(settled[0]["result"])
        else:
            if settled:
                st.success("Settled: one bank-to-bank payment per bank pair, and every receiver credited.")
                table(settled)
            problems = res[1] if len(res) > 1 else []
            if problems:
                st.warning("These could NOT be settled because the receiver's account is not valid. "
                           "Refund them below.")
                table(problems)

    section("Refund a failed transfer")
    with st.form("refund_form"):
        c1, c2 = st.columns([1, 2])
        txn_id = c1.number_input("Ref # (txn_id)", min_value=1, step=1)
        reason = c2.text_input("Reason", "Receiver account not found")
        go_refund = st.form_submit_button("Refund to sender", type="primary")
    if go_refund:
        if run("sp_fail_transfer", int(txn_id), reason.strip()) is not None:
            notify(f"Transfer #{int(txn_id)} refunded to the sender", "🔄")
            st.rerun()


def admin_reconciliation(user):
    page_title("Reconciliation", "Check that every rupee adds up: debits = credits, and every saved "
                                 "balance matches its ledger lines.")
    if st.button("Run reconciliation now", key="run_recon", type="primary"):
        res = run("sp_run_reconciliation")
        if res is not None:
            st.session_state["recon_result"] = res
            st.rerun()

    res = st.session_state.get("recon_result")
    if res and res[0]:
        summary = res[0][0]
        problems = int(summary["discrepancy_count"])
        if bool(summary["ledger_is_balanced"]) and problems == 0:
            st.success("✅ Everything matches. The books are balanced.")
        else:
            st.error("Problems found. See the list below.")
        c1, c2, c3 = st.columns(3)
        with c1:
            stat("Total debits", money(summary["total_debits"]), "➖")
        with c2:
            stat("Total credits", money(summary["total_credits"]), "➕")
        with c3:
            stat("Accounts that don't match", f"{problems}", "⚠️" if problems else "✅")
        if len(res) > 1 and res[1]:
            table(res[1])

    section("Past runs")
    runs = read("SELECT recon_id, run_at, status FROM RECON_RUN ORDER BY recon_id DESC LIMIT 10")
    if runs:
        table(runs, labels={"recon_id": "Run #"})
    elif runs is not None:
        empty("🗂️", "No runs yet.")


def admin_scheduled(user):
    page_title("Scheduled payments", "Standing orders that pay automatically.")
    rows = read("""
        SELECT s.schedule_id, fa.account_number AS from_account, ta.account_number AS to_account,
               s.amount, s.frequency, s.next_run_at, s.is_active
        FROM SCHEDULED_PAYMENT s
        JOIN ACCOUNT fa ON fa.account_id = s.from_account_id
        JOIN ACCOUNT ta ON ta.account_id = s.to_account_id
        ORDER BY s.next_run_at""")
    if rows is None:
        return
    if rows:
        table([dict(r, is_active="Yes" if r["is_active"] else "No") for r in rows],
              labels={"schedule_id": "Id", "is_active": "Active"})
    else:
        empty("⏰", "No scheduled payments yet.")
    if st.button("Pay all due payments now", key="run_sched", type="primary"):
        if run("sp_run_scheduled_payments") is not None:
            notify("Due payments were paid (any that failed will be tried again)", "⏰")
            st.rerun()
    st.caption("This also runs by itself once a day (MySQL EVENT) when the event scheduler is on: "
               "SET GLOBAL event_scheduler = ON;")


CUSTOMER_PAGES = {
    P_HOME: page_home,
    P_SEND: page_send,
    P_ACCOUNTS: page_accounts,
    P_ACTIVITY: page_activity,
    P_STATEMENT: page_statement,
}

ADMIN_PAGES = {
    P_A_OVERVIEW: admin_overview,
    P_A_CASH: admin_cash,
    P_A_ACCOUNTS: admin_accounts,
    P_A_REQUESTS: admin_requests,
    P_A_SETTLE: admin_settlement,
    P_A_RECON: admin_reconciliation,
    P_A_SCHED: admin_scheduled,
}


# =====================================================================
# Main
# =====================================================================
def main():
    html(CSS)
    show_toasts()

    if "conn" not in st.session_state:
        login_page()
        return

    user = st.session_state["user"]
    is_admin = user["role"] == "ADMIN"
    pages = ADMIN_PAGES if is_admin else CUSTOMER_PAGES
    if st.session_state.get("nav") not in pages:
        st.session_state["nav"] = next(iter(pages))

    with st.sidebar:
        html('<div class="lc-brand"><div class="lc-logo">LC</div><div><div class="name">LedgerCore</div>'
             '<div class="tag">Bank</div></div></div>')
        html(f'<div class="lc-profile"><div class="lc-avatar">{h(initials(user["full_name"]))}</div>'
             f'<div><div class="who">{h(user["full_name"])}</div>'
             f'<div class="role">{"Administrator" if is_admin else "Customer"}</div></div></div>')
        st.radio("Menu", list(pages), key="nav", label_visibility="collapsed")
        st.write("")
        logout = st.button("Log out", key="logout")

    if logout:
        end_session()
        st.rerun()

    show_flash()
    pages[st.session_state["nav"]](user)

    if not is_admin:
        toast_new_money()


main()
