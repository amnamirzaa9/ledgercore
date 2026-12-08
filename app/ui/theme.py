"""LedgerCore design tokens and global CSS (from the Figma design foundations).

Colours: navy #112B4F (sidebar, hero cards), secondary blue #004979, teal
#009688 (primary actions), page #F5F7FA, cards #FFFFFF with light borders.
"""

import streamlit as st

NAVY = "#112B4F"
BLUE = "#004979"
TEAL = "#009688"
BG = "#F5F7FA"
CARD = "#FFFFFF"
BORDER = "#E3E8EF"
TEXT = "#14233A"
MUTED = "#526073"   # 6.0:1 on the page, 6.5:1 on cards (QA UI-05; was #64748B)
SUCCESS = "#16A34A"
WARNING = "#D97706"
DANGER = "#DC2626"
INFO = "#2563EB"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
:root {{
  --lc-navy:{NAVY}; --lc-blue:{BLUE}; --lc-teal:{TEAL}; --lc-bg:{BG}; --lc-card:{CARD};
  --lc-border:{BORDER}; --lc-text:{TEXT}; --lc-muted:{MUTED};
  --lc-success:{SUCCESS}; --lc-warning:{WARNING}; --lc-danger:{DANGER}; --lc-info:{INFO};
}}
html, body, .stApp, .stMarkdown, button, input, textarea, select, [data-baseweb] {{
  font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
}}
.stApp {{ background: {BG}; color: {TEXT}; }}
#MainMenu, footer, .stDeployButton, [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"] {{ display: none !important; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container, [data-testid="stMainBlockContainer"] {{ padding: 1.1rem 2rem 3rem; max-width: 1320px; }}
.stMarkdown p {{ margin-bottom: 0; }}
div[data-testid="stElementContainer"]:has(> div > div > style),
div.element-container:has(style) {{ display: none; }}

/* ---------- headings ---------- */
.lc-h1 {{ font-size: 1.55rem; font-weight: 700; color: {TEXT}; letter-spacing: -0.01em; line-height: 1.25; }}
.lc-sub {{ color: {MUTED}; font-size: 0.9rem; margin-top: 2px; }}
.lc-h2 {{ font-size: 1rem; font-weight: 600; color: {TEXT}; }}
.lc-h2-sub {{ font-size: 0.8rem; color: {MUTED}; margin-top: 1px; }}
.lc-label {{ font-size: 0.72rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: {MUTED}; }}
.lc-muted {{ color: {MUTED}; }}
.lc-mono {{ font-family: 'JetBrains Mono', ui-monospace, Consolas, monospace; letter-spacing: 0.02em; }}
.lc-ico {{ vertical-align: middle; flex-shrink: 0; }}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] {{ background: {NAVY}; border-right: none; }}
section[data-testid="stSidebar"] > div {{ background: {NAVY}; }}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {{ padding-top: 0; }}
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {{ height: 2.2rem; padding: 0.4rem 0.8rem 0; margin-bottom: 0; }}
section[data-testid="stSidebar"] [data-testid="stLogoSpacer"] {{ display: none; }}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button {{ color: #8FA6C4; }}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{ padding: 0.6rem 0.9rem 1rem; }}
section[data-testid="stSidebar"] .stMarkdown, section[data-testid="stSidebar"] p {{ color: #C9D6E8; }}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{ gap: 0.12rem; }}
section[data-testid="stSidebar"] .stButton button {{
  width: 100%; justify-content: flex-start; background: transparent; border: none; color: #C9D6E8;
  font-weight: 500; font-size: 0.88rem; padding: 0.42rem 0.7rem; min-height: 2.1rem; border-radius: 8px; box-shadow: none;
}}
section[data-testid="stSidebar"] .stButton button > div, section[data-testid="stSidebar"] .stButton button p {{
  justify-content: flex-start; text-align: left; color: inherit; font-size: 0.88rem; }}
section[data-testid="stSidebar"] .stButton button:hover {{ background: rgba(255,255,255,0.07); color: #fff; }}
section[data-testid="stSidebar"] .stButton button:focus:not(:active) {{ color: #fff; border: none; }}
section[data-testid="stSidebar"] .stButton button[kind="primary"],
section[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {{
  background: rgba(255,255,255,0.10) !important; color: #fff !important; font-weight: 600;
  box-shadow: inset 3px 0 0 {TEAL} !important; border: none !important;
}}
section[data-testid="stSidebar"] [class*="st-key-nav_"] button {{ position: relative; }}
.lc-brand {{ display: flex; align-items: center; gap: 10px; padding: 0.35rem 0.3rem 0.9rem; border-bottom: 1px solid rgba(255,255,255,0.09); margin-bottom: 0.6rem; }}
.lc-logo {{ width: 34px; height: 34px; border-radius: 8px; background: {TEAL}; display: flex; align-items: center; justify-content: center; color: #fff; }}
.lc-brand .n {{ font-weight: 700; color: #fff; font-size: 1rem; line-height: 1.1; }}
.lc-brand .t {{ font-size: 0.72rem; color: #8FA6C4; }}
.lc-navsec {{ font-size: 0.66rem; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: #7F95B3; padding: 0.8rem 0.7rem 0.35rem; margin-bottom: 4px; }}
.lc-sideuser {{ display: flex; gap: 10px; align-items: center; padding: 0.7rem 0.55rem; margin-top: 1rem; border-top: 1px solid rgba(255,255,255,0.09); }}
.lc-sideuser .n {{ color: #fff; font-weight: 600; font-size: 0.85rem; }}
.lc-sideuser .r {{ color: #8FA6C4; font-size: 0.72rem; }}

/* ---------- top bar ---------- */
.lc-topbar {{ display: flex; align-items: center; justify-content: space-between; padding: 0.15rem 0 0.9rem; border-bottom: 1px solid {BORDER}; margin-bottom: 1.1rem; }}
.lc-crumb {{ font-size: 0.82rem; color: {MUTED}; display: flex; align-items: center; gap: 8px; }}
.lc-crumb b {{ color: {TEXT}; font-weight: 600; }}
.lc-env {{ font-size: 0.68rem; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: #FEF3C7; color: #92400E; letter-spacing: 0.03em; }}
.lc-topright {{ display: flex; align-items: center; gap: 14px; }}
.lc-bell {{ position: relative; color: {MUTED}; display: flex; }}
.lc-bell .dot {{ position: absolute; top: -5px; right: -7px; background: {DANGER}; color: #fff; border-radius: 999px; font-size: 0.6rem; font-weight: 700; padding: 1px 5px; }}
.lc-avatar {{ width: 32px; height: 32px; border-radius: 50%; background: {BLUE}; color: #fff; font-weight: 600; font-size: 0.78rem; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
.lc-avatar.teal {{ background: {TEAL}; }}
.lc-who .n {{ font-size: 0.82rem; font-weight: 600; color: {TEXT}; line-height: 1.15; }}
.lc-who .r {{ font-size: 0.72rem; color: {MUTED}; }}

/* ---------- cards (st.container(key="card_...")) ---------- */
[class*="st-key-card"] {{
  background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; padding: 1rem 1.15rem 1.05rem;
  box-shadow: 0 1px 2px rgba(16,35,63,0.04);
}}
.lc-card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; padding: 1rem 1.15rem; box-shadow: 0 1px 2px rgba(16,35,63,0.04); margin-bottom: 0.9rem; }}
.lc-cardhead {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 0.6rem; }}

/* ---------- KPI ---------- */
.lc-kpi {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; padding: 0.95rem 1.05rem; box-shadow: 0 1px 2px rgba(16,35,63,0.04); height: 100%; margin-bottom: 0.9rem; }}
.lc-kpi .top {{ display: flex; justify-content: space-between; align-items: center; }}
.lc-kpi .k {{ font-size: 0.78rem; color: {MUTED}; font-weight: 500; }}
.lc-kpi .v {{ font-size: 1.35rem; font-weight: 700; color: {TEXT}; margin-top: 6px; letter-spacing: -0.01em; }}
.lc-kpi .s {{ font-size: 0.74rem; color: {MUTED}; margin-top: 2px; }}
.lc-kpi .ic {{ width: 30px; height: 30px; border-radius: 8px; display: flex; align-items: center; justify-content: center; }}
.tone-teal {{ background: #E0F2F1; color: {TEAL}; }}
.tone-blue {{ background: #E0ECF5; color: {BLUE}; }}
.tone-amber {{ background: #FEF3C7; color: #B45309; }}
.tone-red {{ background: #FEE2E2; color: {DANGER}; }}
.tone-green {{ background: #DCFCE7; color: #15803D; }}
.tone-grey {{ background: #EEF2F6; color: #475569; }}
.tone-navy {{ background: #E3E9F2; color: {NAVY}; }}

/* ---------- hero (navy) ---------- */
.lc-hero {{ background: {NAVY}; color: #fff; border-radius: 12px; padding: 1.25rem 1.4rem; margin-bottom: 0.9rem; display: flex; gap: 2rem; flex-wrap: wrap; }}
.lc-hero .l {{ font-size: 0.75rem; color: #9FB3CE; font-weight: 500; letter-spacing: 0.02em; }}
.lc-hero .big {{ font-size: 1.9rem; font-weight: 700; letter-spacing: -0.02em; margin-top: 2px; }}
.lc-hero .s {{ font-size: 0.78rem; color: #9FB3CE; margin-top: 2px; }}
.lc-hero .col {{ flex: 1; min-width: 180px; }}
.lc-hero .sep {{ border-left: 1px solid rgba(255,255,255,0.12); padding-left: 1.4rem; }}
.lc-dist {{ display: flex; height: 8px; border-radius: 999px; overflow: hidden; background: rgba(255,255,255,0.12); margin: 10px 0 8px; }}
.lc-dist span {{ display: block; height: 100%; }}
.lc-legend {{ display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 0.75rem; color: #C9D6E8; }}
.lc-legend i {{ display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 6px; }}
.lc-hero .mval {{ font-size: 1.05rem; font-weight: 600; margin-top: 4px; }}

/* ---------- badges ---------- */
.lc-badge {{ display: inline-flex; align-items: center; gap: 5px; padding: 2px 9px; border-radius: 999px; font-size: 0.72rem; font-weight: 600; white-space: nowrap; }}
.lc-badge::before {{ content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; opacity: 0.85; }}
.lc-badge.green {{ background: #DCFCE7; color: #15803D; }}
.lc-badge.teal {{ background: #E0F2F1; color: #00796B; }}
.lc-badge.amber {{ background: #FEF3C7; color: #B45309; }}
.lc-badge.red {{ background: #FEE2E2; color: #B91C1C; }}
.lc-badge.blue {{ background: #DBEAFE; color: #1D4ED8; }}
.lc-badge.grey {{ background: #EEF2F6; color: #475569; }}

/* ---------- tables ---------- */
.stMarkdown table.lc-table {{ display: table; width: 100%; margin: 0; border: none; }}
.stMarkdown table.lc-table th, .stMarkdown table.lc-table td {{ border: none; border-top: 1px solid #EEF2F6; }}
.stMarkdown table.lc-table th {{ border-top: none; border-bottom: 1px solid {BORDER}; }}
table.lc-table td.nw {{ white-space: nowrap; }}
.lc-tablewrap {{ overflow-x: auto; border: 1px solid {BORDER}; border-radius: 10px; background: {CARD}; margin-bottom: 0.6rem; }}
table.lc-table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
table.lc-table th {{ background: #F8FAFC; color: {MUTED}; font-weight: 600; font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.04em; text-align: left; padding: 9px 12px; white-space: nowrap; border-bottom: 1px solid {BORDER}; }}
table.lc-table td {{ padding: 10px 12px; border-top: 1px solid #EEF2F6; color: {TEXT}; vertical-align: middle; }}
table.lc-table tr:first-child td {{ border-top: none; }}
table.lc-table tr:hover td {{ background: #FAFBFD; }}
table.lc-table .num {{ text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }}
table.lc-table .pos {{ color: #15803D; font-weight: 600; }}
table.lc-table .neg {{ color: {TEXT}; font-weight: 600; }}
table.lc-table .sm {{ font-size: 0.74rem; color: {MUTED}; }}
table.lc-table tr.hl td {{ background: #FFFBEB; }}

/* ---------- list rows (transactions) ---------- */
.lc-row {{ display: flex; align-items: center; gap: 12px; padding: 10px 0; border-bottom: 1px solid #EEF2F6; }}
.lc-row:last-child {{ border-bottom: none; }}
.lc-row .ri {{ width: 36px; height: 36px; border-radius: 9px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
.lc-row .m {{ flex: 1; min-width: 0; }}
.lc-row .t {{ font-weight: 600; font-size: 0.88rem; color: {TEXT}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.lc-row .mt {{ font-size: 0.75rem; color: {MUTED}; margin-top: 1px; }}
.lc-row .a {{ text-align: right; font-weight: 600; font-size: 0.88rem; white-space: nowrap; }}
.lc-row .a.in {{ color: #15803D; }}
.lc-row .a .sm {{ display: block; margin-top: 3px; }}
.lc-newdot {{ display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: {TEAL}; margin-left: 6px; vertical-align: middle; }}
.lc-day {{ font-size: 0.7rem; font-weight: 600; color: {MUTED}; text-transform: uppercase; letter-spacing: 0.06em; margin: 0.4rem 0 0.1rem; }}

/* ---------- account tiles ---------- */
.lc-acct {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; padding: 1rem 1.1rem; box-shadow: 0 1px 2px rgba(16,35,63,0.04); margin-bottom: 0.5rem; }}
.lc-acct .top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }}
.lc-acct .bank {{ font-weight: 600; font-size: 0.9rem; color: {TEXT}; }}
.lc-acct .type {{ font-size: 0.74rem; color: {MUTED}; }}
.lc-acct .num {{ font-family: ui-monospace, Consolas, monospace; color: {MUTED}; font-size: 0.82rem; margin: 0.8rem 0 0.15rem; letter-spacing: 0.05em; }}
.lc-acct .bal {{ font-size: 1.3rem; font-weight: 700; color: {TEXT}; letter-spacing: -0.01em; }}
.lc-acct .foot {{ font-size: 0.72rem; color: {MUTED}; margin-top: 0.3rem; }}
.lc-acct.frozen {{ border-color: #BFDBFE; background: linear-gradient(0deg, #F8FBFF, #F8FBFF); }}
.lc-acct.closed {{ opacity: 0.7; }}

/* ---------- details list ---------- */
.lc-dl {{ display: grid; grid-template-columns: max-content 1fr; gap: 8px 18px; font-size: 0.86rem; }}
.lc-dl .k {{ color: {MUTED}; }}
.lc-dl .v {{ color: {TEXT}; font-weight: 500; text-align: right; overflow-wrap: anywhere; }}
.lc-kv {{ display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px dashed #E5EAF0; font-size: 0.86rem; gap: 12px; }}
.lc-kv:last-child {{ border-bottom: none; }}
.lc-kv .k {{ color: {MUTED}; }}
.lc-kv .v {{ font-weight: 600; color: {TEXT}; text-align: right; }}

/* ---------- alerts ---------- */
.lc-alert {{ display: flex; gap: 10px; padding: 0.7rem 0.9rem; border-radius: 10px; font-size: 0.85rem; margin-bottom: 0.8rem; border: 1px solid; align-items: flex-start; }}
.lc-alert .tt {{ font-weight: 600; }}
.lc-alert.info {{ background: #EFF6FF; border-color: #BFDBFE; color: #1E3A8A; }}
.lc-alert.warning {{ background: #FFFBEB; border-color: #FDE68A; color: #78350F; }}
.lc-alert.danger {{ background: #FEF2F2; border-color: #FECACA; color: #7F1D1D; }}
.lc-alert.success {{ background: #F0FDF4; border-color: #BBF7D0; color: #14532D; }}

/* ---------- empty state ---------- */
.lc-empty {{ text-align: center; padding: 1.8rem 1rem; color: {MUTED}; }}
.lc-empty .ic {{ width: 44px; height: 44px; border-radius: 50%; background: #EEF2F6; color: {MUTED}; display: inline-flex; align-items: center; justify-content: center; margin-bottom: 0.6rem; }}
.lc-empty .t {{ font-weight: 600; color: {TEXT}; font-size: 0.95rem; }}
.lc-empty .d {{ font-size: 0.84rem; margin-top: 2px; }}

/* ---------- stepper ---------- */
.lc-steps {{ display: flex; align-items: center; gap: 10px; margin: 0.2rem 0 1rem; flex-wrap: wrap; }}
.lc-step {{ display: flex; align-items: center; gap: 8px; font-size: 0.82rem; color: {MUTED}; font-weight: 500; }}
.lc-step .c {{ width: 24px; height: 24px; border-radius: 50%; border: 1.5px solid #CBD5E1; display: flex; align-items: center; justify-content: center; font-size: 0.72rem; font-weight: 700; background: #fff; }}
.lc-step.on {{ color: {TEXT}; font-weight: 600; }}
.lc-step.on .c {{ border-color: {TEAL}; background: {TEAL}; color: #fff; }}
.lc-step.done .c {{ border-color: {TEAL}; color: {TEAL}; background: #E0F2F1; }}
.lc-step-line {{ width: 40px; height: 1.5px; background: #CBD5E1; }}

/* ---------- result (receipt) ---------- */
.lc-result {{ text-align: center; padding: 1.2rem 0.6rem 0.6rem; }}
.lc-result .ic {{ width: 56px; height: 56px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; margin-bottom: 0.6rem; }}
.lc-result .t {{ font-size: 1.1rem; font-weight: 700; color: {TEXT}; }}
.lc-result .amt {{ font-size: 1.7rem; font-weight: 700; color: {TEXT}; margin: 0.25rem 0; letter-spacing: -0.02em; }}
.lc-result .d {{ font-size: 0.86rem; color: {MUTED}; }}

/* ---------- charts ---------- */
.lc-bars {{ display: flex; align-items: flex-end; gap: 10px; height: 170px; padding: 6px 2px 0; border-bottom: 1px solid {BORDER}; }}
.lc-bars .b {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; }}
.lc-bars .bar {{ width: 70%; max-width: 34px; background: {BLUE}; border-radius: 4px 4px 0 0; min-height: 2px; }}
.lc-bars .bar.teal {{ background: {TEAL}; }}
.lc-bars .bv {{ font-size: 0.68rem; color: {MUTED}; margin-bottom: 3px; white-space: nowrap; }}
.lc-barlabels {{ display: flex; gap: 10px; padding: 5px 2px 0; }}
.lc-barlabels span {{ flex: 1; text-align: center; font-size: 0.7rem; color: {MUTED}; white-space: nowrap; }}
.lc-prog {{ margin-bottom: 0.7rem; }}
.lc-prog .row {{ display: flex; justify-content: space-between; font-size: 0.8rem; margin-bottom: 4px; }}
.lc-prog .row .v {{ font-weight: 600; }}
.lc-prog .track {{ height: 6px; background: #EEF2F6; border-radius: 999px; overflow: hidden; }}
.lc-prog .fill {{ height: 100%; border-radius: 999px; background: {TEAL}; }}

/* ---------- timeline ---------- */
.lc-tl {{ position: relative; }}
.lc-tl .it {{ display: flex; gap: 10px; padding: 7px 0; }}
.lc-tl .dt {{ width: 26px; height: 26px; border-radius: 50%; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
.lc-tl .tx {{ font-size: 0.83rem; color: {TEXT}; font-weight: 500; }}
.lc-tl .mt {{ font-size: 0.72rem; color: {MUTED}; }}

/* ---------- auth ---------- */
.lc-authpanel {{ background: {NAVY}; border-radius: 16px; color: #fff; padding: 2.2rem 2.2rem 2rem; min-height: 590px; display: flex; flex-direction: column; justify-content: space-between; }}
.lc-authpanel .h {{ font-size: 2.05rem; font-weight: 700; line-height: 1.15; letter-spacing: -0.02em; margin: 2.5rem 0 0.8rem; }}
.lc-authpanel .p {{ color: #B8C7DB; font-size: 0.95rem; max-width: 420px; line-height: 1.55; }}
.lc-authfeat {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-top: 2rem; }}
.lc-authfeat .f {{ border-top: 1px solid rgba(255,255,255,0.14); padding-top: 0.7rem; }}
.lc-authfeat .ft {{ font-weight: 600; font-size: 0.88rem; display: flex; gap: 8px; align-items: center; }}
.lc-authfeat .fd {{ color: #9FB3CE; font-size: 0.78rem; margin-top: 3px; }}
.lc-authform-title {{ font-size: 1.45rem; font-weight: 700; color: {TEXT}; margin-top: 3.2rem; }}
.lc-authform-sub {{ color: {MUTED}; font-size: 0.9rem; margin: 0.2rem 0 1.2rem; }}

/* ---------- native widgets ---------- */
.stButton > button, [data-testid="stFormSubmitButton"] > button, .stDownloadButton > button {{
  border-radius: 8px; font-weight: 600; font-size: 0.86rem; min-height: 2.45rem; width: 100%;
  border: 1px solid #CBD5E1; color: {TEXT}; background: #fff; box-shadow: none;
}}
.stButton button p, .stFormSubmitButton button p, .stDownloadButton button p {{ font-size: 0.86rem; }}
.stButton > button:hover, .stDownloadButton > button:hover {{ border-color: {TEAL}; color: {TEAL}; }}
button[kind="primary"], button[kind="primaryFormSubmit"],
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {{
  background: {TEAL} !important; border: 1px solid {TEAL} !important; color: #fff !important;
}}
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover,
[data-testid="stBaseButton-primaryFormSubmit"]:hover {{ background: #00796B !important; border-color: #00796B !important; color: #fff !important; }}
button[kind="primary"] p, [data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primaryFormSubmit"] p {{ color: #fff !important; }}
[class*="st-key-danger"] button {{ background: {DANGER} !important; border-color: {DANGER} !important; color: #fff !important; }}
[class*="st-key-danger"] button p {{ color: #fff !important; }}
[class*="st-key-danger"] button:hover {{ background: #B91C1C !important; }}
[class*="st-key-link"] button {{ border: none !important; background: transparent !important; color: {TEAL} !important; min-height: 1.6rem; padding: 0 0.2rem; width: auto; }}
[class*="st-key-link"] button p {{ color: {TEAL} !important; font-size: 0.84rem; }}
button:disabled {{ opacity: 0.55; }}
/* buttons fill their column (Streamlit >= 1.4x sizes element containers to content) */
[data-testid="stElementContainer"]:has(.stButton), [data-testid="stElementContainer"]:has(.stFormSubmitButton),
[data-testid="stElementContainer"]:has(.stDownloadButton), .stButton, .stFormSubmitButton, .stDownloadButton,
.stButton > div, .stFormSubmitButton > div, .stDownloadButton > div {{ width: 100% !important; }}
[data-testid="stElementContainer"][class*="st-key-link"], [class*="st-key-link"] .stButton {{ width: auto !important; }}
[data-testid="stElementContainer"][class*="st-key-linkr_"] {{ margin-left: auto; }}
[data-testid="stForm"] {{ border: none; padding: 0; background: transparent; }}
.stTextInput input, .stNumberInput input, .stDateInput input, .stTextArea textarea {{ font-size: 0.9rem; }}
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"], [data-baseweb="base-input"] {{
  border-radius: 8px !important; background: #fff !important; }}
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {{ border: 1px solid #CBD5E1 !important; }}
[data-baseweb="input"] input, [data-baseweb="base-input"] input, [data-baseweb="textarea"] textarea {{ background: #fff !important; }}
.stNumberInput button {{ background: #fff !important; }}
[data-baseweb="input"]:focus-within, [data-baseweb="select"] > div:focus-within {{ border-color: {TEAL} !important; box-shadow: 0 0 0 3px rgba(0,150,136,0.35) !important; }}
/* QA UI-04: a visible 3 px focus ring for keyboard users on every control */
button:focus-visible, a:focus-visible, [role="tab"]:focus-visible, [role="radio"]:focus-visible,
[role="checkbox"]:focus-visible, [data-baseweb="checkbox"] input:focus-visible + div, summary:focus-visible {{
  outline: 3px solid {TEAL} !important; outline-offset: 2px !important; box-shadow: none !important;
}}
/* QA UI-05: captions are full-strength muted text, not 60 % opacity */
[data-testid="stCaptionContainer"], .stCaption, small {{ color: {MUTED} !important; opacity: 1 !important; }}
.stTextInput label p, .stNumberInput label p, .stSelectbox label p, .stDateInput label p, .stTextArea label p,
.stRadio > label p, .stMultiSelect label p {{ font-size: 0.8rem; font-weight: 600; color: #334155; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 1.2rem; border-bottom: 1px solid {BORDER}; }}
.stTabs [data-baseweb="tab"] {{ font-weight: 600; font-size: 0.86rem; padding: 0.45rem 0.1rem; }}
.stTabs [aria-selected="true"] {{ color: {TEAL}; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: {TEAL}; }}
div[data-testid="stAlert"] {{ border-radius: 10px; }}
div[role="dialog"] {{ border-radius: 14px; }}
[data-testid="stCaptionContainer"] {{ color: {MUTED}; }}
@media print {{ section[data-testid="stSidebar"], .lc-topbar, .stButton, .stDownloadButton, [data-testid="stForm"] {{ display: none !important; }} }}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def inject_badges(counts):
    """Teal count pills on sidebar items via ::after (keeps nav native buttons)."""
    rules = []
    for key, n in counts.items():
        if n:
            rules.append(
                f'section[data-testid="stSidebar"] .st-key-nav_{key} button::after '
                f'{{ content: "{int(n)}"; margin-left: auto; background: {TEAL}; color: #fff; '
                f'border-radius: 999px; font-size: 0.68rem; font-weight: 700; padding: 1px 7px; }}')
    if rules:
        st.markdown("<style>" + "\n".join(rules) + "</style>", unsafe_allow_html=True)
