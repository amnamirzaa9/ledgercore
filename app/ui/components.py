"""Reusable LedgerCore UI components (matching the Figma shared components).

All text that may come from users or the database is escaped with h()."""

from datetime import datetime
from decimal import Decimal

import streamlit as st

from core.fmt import (dt, h, initials, mask, money, signed_money, spaced, time_ago, title_case,
                      txn_type_label, day_label)
from ui.icons import icon


def html(markup):
    """Render HTML. Lines are joined first so Markdown never turns indented
    HTML into a code block."""
    st.markdown(" ".join(line.strip() for line in str(markup).splitlines()), unsafe_allow_html=True)


# --------------------------------------------------------------- statuses
STATUS_TONE = {
    "ACTIVE": "green", "FROZEN": "blue", "CLOSED": "grey",
    "PENDING": "amber", "POSTED": "green", "SETTLED": "teal", "FAILED": "red", "REVERSED": "grey",
    "APPROVED": "green", "REJECTED": "red", "CANCELLED": "grey",
    "COMPLETED": "green", "UNBALANCED": "red",
    "Completed": "green", "Delivered": "teal", "On its way": "amber", "Failed, refunded": "red",
}


def badge(text, tone=None):
    tone = tone or STATUS_TONE.get(str(text), "grey")
    label = str(text) if str(text) in ("On its way", "Failed, refunded") else title_case(text)
    return f'<span class="lc-badge {tone}">{h(label)}</span>'


# ------------------------------------------------------------- headings
def page_header(title, subtitle="", actions=None):
    """Title on the left; optional list of (label, callback/args...) handled by caller.
    Returns right-hand column for action buttons when actions=True."""
    if actions:
        left, right = st.columns([3, 2], vertical_alignment="bottom")
        with left:
            html(f'<div class="lc-h1">{h(title)}</div><div class="lc-sub">{h(subtitle)}</div>')
        return right
    html(f'<div class="lc-h1">{h(title)}</div><div class="lc-sub" style="margin-bottom:1rem">{h(subtitle)}</div>')
    return None


def section(title, subtitle=""):
    sub = f'<div class="lc-h2-sub">{h(subtitle)}</div>' if subtitle else ""
    html(f'<div style="margin:0.2rem 0 0.6rem"><div class="lc-h2">{h(title)}</div>{sub}</div>')


def spacer(px=12):
    html(f'<div style="height:{int(px)}px"></div>')


def card(key):
    """A white bordered card container. Usage: with card("x"): ..."""
    return st.container(key=f"card_{key}")


# ------------------------------------------------------------------ KPI
def kpi(label, value, sub="", ic="activity", tone="teal"):
    html(f'<div class="lc-kpi"><div class="top"><span class="k">{h(label)}</span>'
         f'<span class="ic tone-{tone}">{icon(ic, 16)}</span></div>'
         f'<div class="v">{h(value)}</div><div class="s">{h(sub)}</div></div>')


def kpi_row(items):
    cols = st.columns(len(items))
    for col, item in zip(cols, items):
        with col:
            kpi(*item)


# ---------------------------------------------------------------- alerts
_ALERT_ICON = {"info": "info", "warning": "alert", "danger": "x-circle", "success": "check-circle"}


def alert(tone, title, text=""):
    body = f'<div><div class="tt">{h(title)}</div>{h(text)}</div>' if text else f'<div class="tt">{h(title)}</div>'
    html(f'<div class="lc-alert {tone}">{icon(_ALERT_ICON.get(tone, "info"), 18)}{body}</div>')


def empty_state(title, text="", ic="inbox"):
    html(f'<div class="lc-empty"><div class="ic">{icon(ic, 20)}</div><div class="t">{h(title)}</div>'
         f'<div class="d">{h(text)}</div></div>')


# ------------------------------------------------------------------ tables
def _cell(value, kind):
    if kind == "money":
        return money(value), "num"
    if kind == "signed":
        if value is None:
            return "-", "num"
        cls = "num pos" if Decimal(value) > 0 else "num neg"
        return signed_money(value), cls
    if kind == "number":
        return ("-" if value is None else f"{value:,}"), "num"
    if kind == "datetime":
        return dt(value), "nw"
    if kind == "date":
        return (value.strftime("%d %b %Y") if hasattr(value, "strftime") else str(value or "-")), "nw"
    if kind == "mono":
        return str(value or "-"), "lc-mono"
    if kind == "type":
        return txn_type_label(value), ""
    if kind == "title":
        return title_case(value), ""
    return ("-" if value is None or value == "" else str(value)), ""


def table(rows, columns, highlight=None, raw=None):
    """rows: list of dicts. columns: list of (key, label, kind).
    kind: text|money|signed|number|datetime|date|mono|badge|type|title|html.
    highlight(row)->bool marks rows. raw: dict key->callable(row) returning safe HTML."""
    if not rows:
        return
    head = "".join(
        f'<th class="{"num" if kind in ("money", "signed", "number") else ""}">{h(label)}</th>'
        for _, label, kind in columns)
    body = []
    for r in rows:
        cells = []
        for key, _, kind in columns:
            if raw and key in raw:
                cells.append(f"<td>{raw[key](r)}</td>")
            elif kind == "badge":
                cells.append(f"<td>{badge(r.get(key))}</td>")
            else:
                text, cls = _cell(r.get(key), kind)
                cells.append(f'<td class="{cls}">{h(text)}</td>')
        tr = ' class="hl"' if highlight and highlight(r) else ""
        body.append(f"<tr{tr}>{''.join(cells)}</tr>")
    html(f'<div class="lc-tablewrap"><table class="lc-table"><thead><tr>{head}</tr></thead>'
         f'<tbody>{"".join(body)}</tbody></table></div>')


def details(pairs, style="kv"):
    """pairs: list of (label, value-text) or (label, value, True) where value is safe HTML."""
    out = []
    for p in pairs:
        label, value = p[0], p[1]
        safe = len(p) > 2 and p[2]
        v = value if safe else h(value if value not in (None, "") else "-")
        out.append(f'<div class="lc-kv"><span class="k">{h(label)}</span><span class="v">{v}</span></div>')
    html("".join(out))


# ------------------------------------------------------- customer pieces
def balance_hero(accounts, total_label="Total balance"):
    active = [a for a in accounts if a["status"] != "CLOSED"]
    total = sum((a["balance"] for a in active), Decimal("0"))
    palette = ["#009688", "#4FC3F7", "#9FB3CE", "#F59E0B", "#A78BFA", "#F472B6"]
    segs, legend = [], []
    for i, a in enumerate(active):
        share = (a["balance"] / total * 100) if total > 0 else 0
        color = palette[i % len(palette)]
        if share > 0:
            segs.append(f'<span style="width:{share:.2f}%;background:{color}"></span>')
        legend.append(f'<span><i style="background:{color}"></i>{h(title_case(a["type_name"]))} '
                      f'{h(mask(a["account_number"]))} · {h(money(a["balance"]))}</span>')
    n_active = sum(1 for a in accounts if a["status"] == "ACTIVE")
    n_frozen = sum(1 for a in accounts if a["status"] == "FROZEN")
    sub = f"{n_active} active account{'s' if n_active != 1 else ''}"
    if n_frozen:
        sub += f" · {n_frozen} frozen"
    html(f'<div class="lc-hero"><div class="col" style="flex:0 0 auto">'
         f'<div class="l">{h(total_label)}</div><div class="big">{h(money(total))}</div>'
         f'<div class="s">{h(sub)}</div></div>'
         f'<div class="col sep" style="flex:1"><div class="l">Balance distribution</div>'
         f'<div class="lc-dist">{"".join(segs)}</div><div class="lc-legend">{"".join(legend)}</div></div></div>')


def account_tile(a, footer=""):
    status = a["status"]
    cls = "frozen" if status == "FROZEN" else ("closed" if status == "CLOSED" else "")
    html(f'<div class="lc-acct {cls}"><div class="top"><div><div class="bank">{h(a["bank_name"])}</div>'
         f'<div class="type">{h(title_case(a["type_name"]))} account</div></div>{badge(status)}</div>'
         f'<div class="num">{h(spaced(a["account_number"]))}</div>'
         f'<div class="bal">{h(money(a["balance"]))}</div>'
         f'<div class="foot">{h(footer)}</div></div>')


def _activity_icon(r):
    waiting = r.get("state") == "On its way"
    failed = r.get("state") == "Failed, refunded"
    money_in = r["direction"] == "C"
    if waiting:
        return f'<div class="ri tone-amber">{icon("hourglass", 17)}</div>'
    if failed and not money_in:
        return f'<div class="ri tone-red">{icon("x-circle", 17)}</div>'
    if r["txn_type"] == "REVERSAL":
        return f'<div class="ri tone-blue">{icon("undo", 17)}</div>'
    if money_in:
        return f'<div class="ri tone-green">{icon("arrow-in", 17)}</div>'
    return f'<div class="ri tone-grey">{icon("arrow-out", 17)}</div>'


def activity_row(r, show_account=True):
    money_in = r["direction"] == "C"
    meta = [time_ago(r["posted_at"]), txn_type_label(r["txn_type"])]
    if show_account:
        meta.append(mask(r["my_account"]))
    state = r.get("state") or "Completed"
    state_badge = badge(state) if state != "Completed" else ""
    new = '<span class="lc-newdot" title="New"></span>' if r.get("is_new") and money_in else ""
    sign = "+" if money_in else "−"
    return (f'<div class="lc-row">{_activity_icon(r)}<div class="m"><div class="t">{h(r["title"])}{new}</div>'
            f'<div class="mt">{h(" · ".join(meta))} · Ref #{h(r["txn_id"])}</div></div>'
            f'<div class="a {"in" if money_in else ""}">{sign}{h(money(r["amount"]))}'
            f'<span class="sm">{state_badge}</span></div></div>')


def activity_list(rows, show_account=True, group_by_day=False):
    if not rows:
        return
    if not group_by_day:
        html("".join(activity_row(r, show_account) for r in rows))
        return
    groups = {}
    for r in rows:
        day = r["posted_at"].date() if isinstance(r["posted_at"], datetime) else r["posted_at"]
        groups.setdefault(day, []).append(r)
    for day, items in groups.items():
        html(f'<div class="lc-day">{h(day_label(day))}</div>' + "".join(activity_row(r, show_account) for r in items))


# --------------------------------------------------------------- flows
def stepper(labels, current):
    parts = []
    for i, label in enumerate(labels, start=1):
        state = "done" if i < current else ("on" if i == current else "")
        mark = icon("check", 13, stroke=3) if i < current else str(i)
        if i > 1:
            parts.append('<span class="lc-step-line"></span>')
        parts.append(f'<span class="lc-step {state}"><span class="c">{mark}</span>{h(label)}</span>')
    html(f'<div class="lc-steps">{"".join(parts)}</div>')


def result(kind, title, amount=None, text=""):
    """kind: success | pending | error."""
    tone, ic = {"success": ("green", "check"), "pending": ("amber", "clock"),
                "error": ("red", "x")}.get(kind, ("grey", "info"))
    amt = f'<div class="amt">{h(money(amount))}</div>' if amount is not None else ""
    html(f'<div class="lc-result"><div class="ic tone-{tone}">{icon(ic, 26, stroke=2.5)}</div>'
         f'<div class="t">{h(title)}</div>{amt}<div class="d">{h(text)}</div></div>')


# --------------------------------------------------------------- charts
def _short(n):
    n = float(n)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return f"{n / div:.1f}{suf}"
    return f"{n:,.0f}"


def bar_chart(labels, values, highlight_last=False):
    top = max([float(v) for v in values] + [0])
    bars = []
    for i, v in enumerate(values):
        pct = (float(v) / top * 100) if top > 0 else 0
        cls = "bar teal" if highlight_last and i == len(values) - 1 else "bar"
        label = _short(v) if float(v) else ""
        bars.append(f'<div class="b"><span class="bv">{h(label)}</span>'
                    f'<div class="{cls}" style="height:{max(pct, 1):.1f}%"></div></div>')
    labs = "".join(f"<span>{h(x)}</span>" for x in labels)
    html(f'<div class="lc-bars">{"".join(bars)}</div><div class="lc-barlabels">{labs}</div>')


def progress_list(items, fmt=money):
    """items: list of (label, value, sub)."""
    total = sum((float(v) for _, v, _ in items), 0.0)
    out = []
    colors = ["#009688", "#004979", "#4FC3F7", "#F59E0B", "#A78BFA", "#94A3B8"]
    for i, (label, value, sub) in enumerate(items):
        pct = (float(value) / total * 100) if total else 0
        out.append(f'<div class="lc-prog"><div class="row"><span>{h(label)} '
                   f'<span class="lc-muted" style="font-size:.72rem">{h(sub)}</span></span>'
                   f'<span class="v">{h(fmt(value))}</span></div><div class="track">'
                   f'<div class="fill" style="width:{pct:.1f}%;background:{colors[i % len(colors)]}"></div></div></div>')
    html("".join(out))


def timeline(items):
    """items: list of (icon, tone, text, meta)."""
    out = [f'<div class="it"><div class="dt tone-{tone}">{icon(ic, 14)}</div>'
           f'<div><div class="tx">{h(text)}</div><div class="mt">{h(meta)}</div></div></div>'
           for ic, tone, text, meta in items]
    html(f'<div class="lc-tl">{"".join(out)}</div>')


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def avatar(name, cls=""):
    return f'<div class="lc-avatar {cls}">{h(initials(name))}</div>'
