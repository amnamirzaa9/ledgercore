"""App shell: navy sidebar navigation and the top bar."""

import streamlit as st

from core import session as S
from core.fmt import h, initials
from ui.components import html
from ui.icons import icon


def sidebar(pages, sections, user, portal_label, active):
    """pages: dict id -> Page. sections: list of (title or None, [page ids])."""
    with st.sidebar:
        html(f'<div class="lc-brand"><div class="lc-logo">{icon("scale", 18, "#fff")}</div>'
             f'<div><div class="n">LedgerCore</div><div class="t">{h(portal_label)}</div></div></div>')
        for title, ids in sections:
            if title:
                html(f'<div class="lc-navsec">{h(title)}</div>')
            for pid in ids:
                page = pages[pid]
                st.button(page.label, key=f"nav_{pid}", icon=page.icon,
                          type="primary" if pid == active else "secondary",
                          on_click=S.go, args=(pid,))
        role = "Administrator" if user["role"] == "ADMIN" else "Customer"
        html(f'<div class="lc-sideuser"><div class="lc-avatar teal">{h(initials(user["full_name"]))}</div>'
             f'<div><div class="n">{h(user["full_name"])}</div><div class="r">{role}</div></div></div>')
        return st.button("Sign out", key="nav_logout", icon=":material/logout:")


def topbar(portal, page_label, user, notifications=0, env_label=None):
    bell = ""
    if notifications is not None:
        dot = f'<span class="dot">{int(notifications)}</span>' if notifications else ""
        bell = f'<span class="lc-bell" title="New incoming payments">{icon("bell", 19)}{dot}</span>'
    env = f'<span class="lc-env">{h(env_label)}</span>' if env_label else ""
    role = "Administrator" if user["role"] == "ADMIN" else "Customer"
    html(f'<div class="lc-topbar"><div class="lc-crumb">{h(portal)} <span>/</span> <b>{h(page_label)}</b>{env}</div>'
         f'<div class="lc-topright">{bell}<div style="display:flex;gap:9px;align-items:center">'
         f'<div class="lc-avatar">{h(initials(user["full_name"]))}</div>'
         f'<div class="lc-who"><div class="n">{h(user["full_name"])}</div><div class="r">{role}</div></div>'
         f'</div></div></div>')
