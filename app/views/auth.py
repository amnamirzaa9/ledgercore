"""Sign in / create account (existing sp_log_in and sp_sign_up)."""

import re

import streamlit as st

from core import config, session as S
from ui.components import html, result
from ui.icons import icon

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _panel():
    feats = [
        ("scale", "Double-entry ledger", "Every movement posts a matching debit and credit."),
        ("transfer", "Same-bank and inter-bank", "Instant internal transfers; inter-bank via settlement."),
        ("shield", "Role-based access", "Customers only ever see their own accounts."),
        ("check-circle", "Reconciled books", "Cached balances are checked against the ledger."),
    ]
    items = "".join(
        f'<div class="f"><div class="ft">{icon(ic, 16, "#4DB6AC")}{t}</div><div class="fd">{d}</div></div>'
        for ic, t, d in feats)
    html(f'<div class="lc-authpanel"><div>'
         f'<div style="display:flex;align-items:center;gap:10px"><div class="lc-logo">{icon("scale", 18, "#fff")}</div>'
         f'<div style="font-weight:700;font-size:1.05rem">LedgerCore</div></div>'
         f'<div class="h">Two sides to every<br>transaction.</div>'
         f'<div class="p">A multi-bank transaction engine where every rupee is accounted for, '
         f'from your first deposit to inter-bank settlement.</div></div>'
         f'<div class="lc-authfeat">{items}</div></div>')


def _dev_panel():
    s = config.db_settings()
    with st.expander("Database settings (developer mode)"):
        st.caption("Overrides app/.streamlit/secrets.toml for this browser session only. "
                   "Leave a password empty to keep the configured one.")
        for field, label in config.SETTING_LABELS.items():
            secret = "password" in field
            value = st.text_input(label, value="" if secret else str(s[field]), key=f"cfg_{field}",
                                  type="password" if secret else "default")
            if value or not secret:
                s[field] = value
        st.caption("Demo logins are listed in app/README.md.")


def _login_form():
    html('<div class="lc-authform-title">Sign in to LedgerCore</div>'
         '<div class="lc-authform-sub">Use the email and password you registered with.</div>')
    S.show_flash()
    with st.form("login_form", border=False):
        email = st.text_input("Email address", key="login_email", placeholder="you@example.com")
        password = st.text_input("Password", type="password", key="login_password", placeholder="Your password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        if not email.strip() or not password:
            st.error("Enter your email address and password.")
        elif not EMAIL_RE.match(email.strip()):
            st.error("Enter a valid email address.")
        else:
            with st.spinner("Signing in..."):
                err = S.log_in(email.strip(), password)
            if err:
                st.error(err)
            else:
                S.toast(f"Welcome back, {S.current_user()['full_name'].split()[0]}", ":material/waving_hand:")
                st.rerun()
    c1, c2 = st.columns([1.6, 1], vertical_alignment="center")
    c1.caption("New to LedgerCore?")
    c2.button("Create an account", key="link_register", on_click=S.set_state, args=("auth_mode", "register"))


def _register_form():
    html('<div class="lc-authform-title">Create your account</div>'
         '<div class="lc-authform-sub">It takes a minute. You can open bank accounts after signing in.</div>')
    with st.form("signup_form", border=False):
        name = st.text_input("Full name", key="su_name", placeholder="Sara Khan")
        email = st.text_input("Email address", key="su_email", placeholder="sara@example.com")
        phone = st.text_input("Phone (optional)", key="su_phone", placeholder="03xx xxxxxxx")
        c1, c2 = st.columns(2)
        pw = c1.text_input("Password", type="password", key="su_pw", help="At least 8 characters")
        pw2 = c2.text_input("Confirm password", type="password", key="su_pw2")
        submitted = st.form_submit_button("Create account", type="primary")
    if submitted:
        problems = []
        if not name.strip():
            problems.append("Full name is required.")
        if not EMAIL_RE.match(email.strip()):
            problems.append("Enter a valid email address.")
        if len(pw) < 8:
            problems.append("Password must be at least 8 characters.")
        if pw != pw2:
            problems.append("The two passwords do not match.")
        if phone.strip() and not re.fullmatch(r"[0-9+()\-\s]{7,20}", phone.strip()):
            problems.append("Phone may contain digits, spaces, +, -, ( ) only (7-20 characters).")
        if problems:
            for p in problems:
                st.error(p)
        else:
            with st.spinner("Creating your account..."):
                _, err = S.sign_up(name.strip(), email.strip(), phone.strip(), pw)
            if err:
                st.error(err)
            else:
                st.session_state["auth_mode"] = "registered"
                st.session_state["registered_email"] = email.strip().lower()
                st.rerun()
    c1, c2 = st.columns([1.6, 1], vertical_alignment="center")
    c1.caption("Already have an account?")
    c2.button("Sign in instead", key="link_login", on_click=S.set_state, args=("auth_mode", "login"))


def _registered():
    spacer = '<div style="height:3.2rem"></div>'
    html(spacer)
    with st.container(key="card_registered"):
        result("success", "Account created",
               text=f"Sign in as {st.session_state.get('registered_email', '')} to open your first bank account.")
        if st.button("Continue to sign in", key="go_login", type="primary"):
            st.session_state["login_email"] = st.session_state.get("registered_email", "")
            st.session_state["auth_mode"] = "login"
            st.rerun()


def render():
    left, right = st.columns([1.1, 1], gap="large")
    with left:
        _panel()
    with right:
        _, mid, _ = st.columns([0.08, 1, 0.08])
        with mid:
            mode = st.session_state.get("auth_mode", "login")
            if mode == "register":
                _register_form()
            elif mode == "registered":
                _registered()
            else:
                _login_form()
            if config.developer_mode():
                _dev_panel()
