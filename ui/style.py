"""Shared look for every page, built on the mAIkers UI skill (.claude/skills/skill-ui).

ui/tokens.css is the skill's colour file, unchanged. Write colours as var(--navy), never as #0d2a52.

Use on every page, as the FIRST Streamlit call:
    from ui.style import apply_style, page_header
    apply_style("Overview")
"""

import re
import time
from contextlib import contextmanager
from html import escape
from pathlib import Path

import streamlit as st

from ui.theme import theme_button
from ui.warmup import start_loading_agents

# --- Design tokens -----------------------------------------------------------------
def _css_file(name: str) -> str:
    """Without comments and empty lines, so Markdown leaves it alone."""
    return re.sub(r"/\*.*?\*/|\n\s*(?=\n)", "", Path(__file__).with_name(name).read_text(encoding="utf-8"), flags=re.S)


TOKENS_CSS = _css_file("tokens.css")
DARK_CSS = _css_file("tokens_dark.css")
TOKENS = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-f]{6})", TOKENS_CSS))  # for Plotly, which can't read var(--navy)
NAVY, BLUE = TOKENS["navy"], TOKENS["blue"]
INK, INK_2, LINE = TOKENS["fg"], TOKENS["mute"], TOKENS["line"]

# Chart colors (validated): one per product
PRODUCT_COLORS = ["#257de0", "#f47230", "#00b894"]

# --- Icons (inline SVG, 24px grid, 2px stroke: no internet needed) ---------------------
_ICON_PATHS = {
    "check": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>',
    "customer": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
    "distributor": '<rect x="2" y="7" width="12" height="9" rx="1"/><path d="M14 10h4l3 3v3h-7"/>'
                   '<circle cx="7" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',
    "wholesaler": '<path d="M3 21V9l9-5 9 5v12"/><path d="M7 21v-7h10v7"/><path d="M7 17h10"/>',
    "manufacturer": '<path d="M3 21V11l5 3V11l5 3V7l4-3v17"/><path d="M3 21h18"/>'
                    '<path d="M7 18h2M12 18h2"/>',
    "trend": '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    "bars": '<path d="M4 20V10M10 20V4M16 20v-8M22 20H2"/>',
    "hub": '<circle cx="12" cy="12" r="3"/><circle cx="4" cy="5" r="2"/><circle cx="20" cy="5" r="2"/>'
           '<circle cx="4" cy="19" r="2"/><circle cx="20" cy="19" r="2"/>'
           '<path d="M6 6l4 4M18 6l-4 4M6 18l4-4M18 18l-4-4"/>',
    "wave": '<path d="M2 12c2-6 4-6 6 0s4 6 6 0 4-6 6 0"/>',
    "box": '<path d="M3 7l9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7"/><path d="M12 11v10"/>',
    "alert": '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17.5v.01"/>',
    "euro": '<path d="M18 6.5A7 7 0 1 0 18 17.5"/><path d="M4 10.5h9M4 14h8"/>',
    "arrow": '<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>',
}


def icon(name: str, size: int = 20, color: str = "currentColor") -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_ICON_PATHS[name]}</svg>'
    )


LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="220" height="40" viewBox="0 0 220 40">'
    f'<rect x="2" y="4" width="32" height="32" rx="10" fill="{NAVY}"/>'
    f'<path d="M8 26c3-9 5-9 8 0s5 9 8 0 4-9 6-5" fill="none" stroke="{TOKENS["teal"]}" stroke-width="2.6" '
    'stroke-linecap="round"/>'
    f'<text x="44" y="19" font-family="Segoe UI, sans-serif" font-size="15" font-weight="700" fill="{INK}">Bullwhip</text>'
    f'<text x="44" y="33" font-family="Segoe UI, sans-serif" font-size="11" fill="{INK_2}">Control Tower</text></svg>'
)

# The menu: (group, [(page, name, icon)])
MENU = [
    ("", [("Home.py", "Home", "dashboard")]),
    ("Monitor", [("pages/1_Overview.py", "Overview", "monitoring"), ("pages/2_Forecast.py", "Forecast", "trending_up"),
                 ("pages/4_Supply_chain.py", "Supply chain", "hub")]),
    ("Plan", [("pages/3_Scenario.py", "Scenario", "forum")]),
    ("Proof", [("pages/5_Results.py", "Results", "fact_check")]),
]

CSS = "<style>\n" + TOKENS_CSS + DARK_CSS + """
/* Levels of the chain, light to dark on white and the other way round on navy */
:root { --customer: #6b7890; --distributor: #5b9fe8; --wholesaler: #1a6ff0; --manufacturer: #0d2a52; }
:root[data-theme="dark"] { --customer: #93a5c1; --distributor: #3f7fd0; --wholesaler: #6fabff; --manufacturer: #bcd8ff; }
:root[data-theme="dark"] [data-testid="stSidebarHeader"] img { content: url("app/static/brand/control-tower-dark.svg"); }
.brand-dark, :root[data-theme="dark"] .brand-light { display: none !important; }
:root[data-theme="dark"] .brand-dark { display: block !important; }
iframe { color-scheme: light; }
[data-testid="stMainMenuPopover"] { display: none !important; }
.st-key-theme_button { position: fixed; top: 16px; right: 28px; width: auto !important; z-index: 999991; }
/* The charts are drawn by Python in light colours: these parts follow the theme */
.js-plotly-plot text { fill: var(--fg2) !important; }
.js-plotly-plot .gridlayer path, .js-plotly-plot .xlines-above, .js-plotly-plot .shapelayer path { stroke: var(--line) !important; }
.js-plotly-plot .shapelayer path { stroke: var(--mute) !important; }
.js-plotly-plot .hoverlayer path { fill: var(--card) !important; stroke: var(--line2) !important; }
.js-plotly-plot .hoverlayer .bg { fill: var(--card) !important; stroke: var(--line2) !important; }
/* ---------- Streamlit's own parts ---------- */
.stApp { background: var(--soft); }
.block-container { padding-top: 2.2rem; padding-bottom: 5rem; max-width: 1260px; }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
[data-baseweb="select"] > div { background: var(--card) !important; border-color: var(--line2) !important; }
/* Hide Streamlit's own buttons one by one: the toolbar also holds the button that reopens the sidebar */
[data-testid="stToolbarActions"], [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"],
[data-testid="stHeaderLogoContainer"], [data-testid="stDecoration"], #MainMenu, footer { display: none !important; }
[data-testid="stSidebarCollapseButton"] { visibility: visible !important; }
[data-testid="stExpandSidebarButton"] {
    background: var(--navy) !important; border-radius: 10px !important; width: 38px; height: 38px;
    display: grid; place-items: center; box-shadow: var(--shadow);
}
[data-testid="stExpandSidebarButton"] * { color: var(--on-acc) !important; }
h1, h2, h3, h4 { font-family: var(--display) !important; font-weight: 700 !important; letter-spacing: -0.02em !important; color: var(--fg); }
h4 { font-size: 19px !important; }
:focus-visible { outline: 2px solid var(--cyan) !important; outline-offset: 2px; }

/* Sidebar: white, like the header of the skill's pages */
section[data-testid="stSidebar"] { border-right: 1px solid var(--line); width: 248px !important; min-width: 248px !important; }
section[data-testid="stSidebar"][aria-expanded="false"] { min-width: 0 !important; }
[data-testid="stSidebarHeader"] img { height: 40px !important; width: 170px; max-width: none !important; object-fit: cover; object-position: left; }
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 4px; }
section[data-testid="stSidebar"] [data-testid="stPageLink"] a { border-radius: 10px; padding: 3px 12px; margin: 0; color: var(--fg2); }
section[data-testid="stSidebar"] [data-testid="stPageLink"] a * { color: inherit; font-size: 14px; }
section[data-testid="stSidebar"] [data-testid="stPageLink"] a:hover { background: var(--raise); color: var(--fg); }
section[data-testid="stSidebar"] [class*="st-key-menu_on"] a { background: var(--raise); color: var(--fg); box-shadow: inset 3px 0 0 var(--blue); }
section[data-testid="stSidebar"] [class*="st-key-menu_on"] a * { font-weight: 600; }
section[data-testid="stSidebar"] [class*="st-key-menu_"] { min-height: 36px; justify-content: center; }
.menu-group { font-size: 11px; font-weight: 600; letter-spacing: .12em; text-transform: uppercase; color: var(--mute); padding: 18px 12px 6px; }
.menu-foot { margin: 34px 12px 0; padding-top: 18px; border-top: 1px solid var(--line); font-size: 12px; line-height: 1.5; color: var(--mute); }
.menu-foot img { display: block; width: 150px; height: auto; margin-top: 14px; }

/* Cards from st.container(key="card_...") */
[class*="st-key-card"] { background: var(--card); border: 1px solid var(--line); border-radius: 16px; padding: 20px 22px; box-shadow: var(--shadow); }
[data-testid="stExpander"] details { background: var(--card); border: 1px solid var(--line); border-radius: 14px; }
[data-testid="stExpander"] summary { font-weight: 600; }

/* Zoom buttons on the charts: always visible, big enough to click */
.js-plotly-plot .modebar { opacity: 1 !important; }
.js-plotly-plot .modebar-group { display: flex !important; gap: 6px; background: transparent !important; padding: 0 !important; }
.js-plotly-plot .modebar-btn { display: grid !important; place-items: center; width: 32px; height: 32px; padding: 0 !important;
                               background: var(--soft) !important; border-radius: 10px; }
.js-plotly-plot .modebar-btn:hover { background: var(--line) !important; }
.js-plotly-plot .modebar-btn svg { width: 16px; height: 16px; position: static !important; }
.js-plotly-plot .modebar-btn path { fill: var(--fg2) !important; }

/* Buttons, in the brand's own style (skill-ui .btn.pri and the glass of its sticky header):
   the one main action carries the gradient with a soft glow, everything else is frosted glass. */
:root { --glass: rgba(255,255,255,.62); --glass-line: rgba(207,217,230,.9); --glass-hi: rgba(255,255,255,.85);
        --glow: 0 6px 18px -8px rgba(26,111,240,.6); --glow-lg: 0 12px 26px -8px rgba(26,111,240,.65); }
:root[data-theme="dark"] { --glass: rgba(26,43,73,.55); --glass-line: rgba(91,155,255,.28); --glass-hi: rgba(255,255,255,.08);
        --glow: 0 6px 18px -8px rgba(91,155,255,.55); --glow-lg: 0 12px 26px -8px rgba(91,155,255,.7); }

.stButton > button { border: 1px solid var(--glass-line); background: var(--glass); color: var(--fg); font-weight: 600;
                     -webkit-backdrop-filter: saturate(1.4) blur(12px); backdrop-filter: saturate(1.4) blur(12px);
                     box-shadow: inset 0 1px 0 var(--glass-hi), var(--shadow);
                     transition: transform .15s ease, box-shadow .2s ease, border-color .2s ease, background .2s ease; }
.stButton > button:hover { border-color: var(--cyan); color: var(--fg); transform: translateY(-1px);
                           box-shadow: inset 0 1px 0 var(--glass-hi), var(--shadow-lg); }
.stButton > button:active { transform: translateY(0); }
.stButton > button[kind="primary"] { background: var(--grad); border-color: transparent; color: var(--on-acc); padding: 10px 20px;
                                     -webkit-backdrop-filter: none; backdrop-filter: none;
                                     box-shadow: inset 0 1px 0 rgba(255,255,255,.25), var(--glow); }
.stButton > button[kind="primary"]:hover { background: var(--grad); border-color: transparent; color: var(--on-acc);
                                           box-shadow: inset 0 1px 0 rgba(255,255,255,.3), var(--glow-lg); filter: saturate(1.1); }
.stButton > button[kind="primary"] * { color: var(--on-acc) !important; }

/* "Ask the agents": bottom right on every page except Scenario. Frosted glass, so the page shows through it */
.st-key-ask_button { position: fixed; right: 28px; bottom: 24px; width: auto !important; z-index: 100; }
.st-key-ask_button a { background: var(--glass) !important; border: 1px solid var(--glass-line) !important; border-radius: 999px !important;
                       padding: 12px 20px !important; -webkit-backdrop-filter: saturate(1.4) blur(14px); backdrop-filter: saturate(1.4) blur(14px);
                       box-shadow: inset 0 1px 0 var(--glass-hi), var(--shadow-lg);
                       transition: transform .15s ease, box-shadow .2s ease, border-color .2s ease; }
.st-key-ask_button a:hover { border-color: var(--cyan) !important; transform: translateY(-2px);
                             box-shadow: inset 0 1px 0 var(--glass-hi), var(--glow-lg); }
.st-key-ask_button a * { color: var(--fg) !important; font-weight: 600; }
.st-key-ask_button a [data-testid="stIconMaterial"] { color: var(--blue) !important; }

/* ---------- Parts from the skill ---------- */
.eyebrow { color: var(--blue); font-size: 12px; font-weight: 600; letter-spacing: .16em; text-transform: uppercase; }
.page-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px 32px; flex-wrap: wrap; margin-bottom: 8px; }
.page-head h1 { font-size: 36px !important; font-weight: 800 !important; line-height: 1.1; margin: 8px 0 8px !important; padding: 0 !important; }
.page-head .lead { font-size: 15px; line-height: 1.6; color: var(--fg2); max-width: 68ch; }
.page-head .facts { display: flex; gap: 8px; flex-wrap: wrap; padding-bottom: 4px; }
.pill { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 999px;
        border: 1px solid var(--line2); color: var(--fg2); background: var(--card); white-space: nowrap; }
.pill.dot::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.p-ok { color: var(--ink); border-color: var(--ok); background: var(--ok); }
.p-warn { color: var(--ink); border-color: var(--warn); background: var(--warn); }
.p-bad { color: var(--ink); border-color: var(--bad); background: var(--bad); }
.p-grey { color: var(--mute); }

.card-head { margin-bottom: 0; }
.card-head h3 { font-size: 18px !important; margin: 0 !important; padding: 0 !important; }
.card-head p { font-size: 13px; color: var(--mute); margin: 4px 0 0 !important; }

.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; }
.kpi { border: 1px solid var(--line); background: var(--card); border-radius: 14px; padding: 16px 18px; box-shadow: var(--shadow); }
.kpi, .node, .tbl tbody tr { transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease, background .15s ease; }
.kpi:hover { transform: translateY(-2px); box-shadow: var(--shadow-lg); border-color: rgba(10,133,212,.35); }
.tbl tbody tr:hover { background: var(--soft); }
.kpi .label { display: flex; justify-content: space-between; align-items: center; font-size: 13px; color: var(--mute); font-weight: 600; }
.kpi .label svg { color: var(--blue); }
.kpi .val { font-family: var(--display); font-size: 32px; font-weight: 800; letter-spacing: -.02em; line-height: 1.2; margin-top: 6px; width: fit-content;
            background: var(--grad); -webkit-background-clip: text; background-clip: text; color: transparent; }
.kpi .note { font-size: 12px; color: var(--mute); margin-top: 2px; }

.tbl-wrap { overflow-x: auto; border: 1px solid var(--line); border-radius: 14px; background: var(--card); box-shadow: var(--shadow); }
[class*="st-key-card"] .tbl-wrap { box-shadow: none; }
.tbl { width: 100%; border-collapse: collapse; font-size: 14px; color: var(--fg); margin: 0 !important; }
.tbl tr { border: 0 !important; }
.tbl th { text-align: left; font-size: 11px; letter-spacing: .1em; text-transform: uppercase; color: var(--mute); font-weight: 600;
          padding: 10px 14px !important; background: var(--raise); white-space: nowrap; border: 0 !important; }
.tbl td { padding: 10px 14px !important; border: 0 !important; border-top: 1px solid var(--line) !important; vertical-align: middle; }
.tbl th.r, .tbl td.r { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.tbl td small { display: block; font-size: 12px; color: var(--mute); }

.notice { display: flex; gap: 12px; align-items: flex-start; border-radius: 12px; padding: 12px 16px; font-size: 14px; line-height: 1.5; font-weight: 500;
          color: var(--ink); border: 1px solid var(--warn); background: var(--warn); }
.notice svg { flex: none; margin-top: 2px; }
/* Alert on Home: the yellow card holds the text and the button */
[class*="st-key-alert_"] { background: var(--warn); border-radius: 12px; padding: 8px 10px; gap: 12px; }
[class*="st-key-alert_"] .notice { border: 0; background: none; padding: 6px 0 6px 6px; }
[class*="st-key-alert_"] [data-testid="stElementContainer"]:has(.notice) { flex: 1 1 260px; }
.notice.info { border-color: rgba(10,133,212,.25); background: rgba(10,133,212,.06); color: var(--fg2); font-weight: 400; }
.notice.ok { border-color: var(--ok); background: var(--ok); }

/* Loader in the center of the page, see loading(). It only appears after 0.15 s, so quick updates never flash */
.loader-spot { height: 0; padding-left: 50%; }
.loader { position: fixed; top: 42vh; width: 240px; margin-left: -120px; z-index: 50; text-align: center;
          font-size: 14px; font-weight: 600; color: var(--fg2); opacity: 0; animation: loader-in .2s .15s forwards; }
.loader .ic { width: 64px; height: 64px; margin: 0 auto 16px; border-radius: 18px; background: var(--navy); color: var(--teal);
              display: grid; place-items: center; box-shadow: var(--shadow-lg); }
.loader .ic path { stroke-dasharray: 30; animation: loader-wave 1.4s ease-in-out infinite; }
.loader .track { height: 6px; margin-top: 14px; border-radius: 99px; background: var(--line2); overflow: hidden; }
.loader .track i { display: block; width: 40%; height: 100%; border-radius: 99px; background: var(--blue); animation: loader-bar 1.2s ease-in-out infinite; }
/* The same bar inside a card, for one slow part of a page */
.loader-in-card { padding: 34px 12px; text-align: center; font-size: 14px; font-weight: 600; color: var(--fg2); }
.loader-in-card .track { width: 240px; max-width: 100%; height: 6px; margin: 12px auto 0; border-radius: 99px; background: var(--line2); overflow: hidden; }
.loader-in-card .track i { display: block; width: 40%; height: 100%; border-radius: 99px; background: var(--blue); animation: loader-bar 1.2s ease-in-out infinite; }
@keyframes loader-in { to { opacity: 1; } }
@keyframes loader-wave { 0% { stroke-dashoffset: 30; } 50% { stroke-dashoffset: 0; } 100% { stroke-dashoffset: -30; } }
@keyframes loader-bar { from { transform: translateX(-100%); } to { transform: translateX(250%); } }

/* Numbers that count up from 0 when the page opens, see count_up() */
@property --n { syntax: "<integer>"; inherits: false; initial-value: 0; }
@keyframes count-up { from { --n: 0; } }
.count { --n: var(--to); animation: count-up .9s cubic-bezier(.2,.7,.2,1); font-weight: inherit !important;
         font-variant-numeric: tabular-nums; counter-reset: whole var(--n); }
.count::after { content: counter(whole); }
.count.dec { counter-reset: whole round(down, var(--n) / 10, 1) tenth mod(var(--n), 10); }
.count.dec::after { content: counter(whole) "." counter(tenth); }

/* Supply chain strip */
.chain { display: grid; grid-template-columns: var(--columns); align-items: stretch; background: var(--card);
         border: 1px solid var(--line); border-radius: 16px; padding: 18px; box-shadow: var(--shadow); margin-bottom: 22px; }
[class*="st-key-card"] .chain { border: 0; padding: 0; margin: 0; box-shadow: none; }
.node { border-radius: 12px; padding: 14px 14px 12px; border: 1px solid var(--line); }
.node .top { display: flex; align-items: center; gap: 10px; font-size: 13px; font-weight: 600; }
.node .ic { width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; background: var(--soft); }
.node .ratio { font-family: var(--display); font-size: 28px; font-weight: 800; letter-spacing: -.02em; margin: 8px 0 2px; }
.node .sub { font-size: 12px; color: var(--mute); }
.node .bar { height: 6px; border-radius: 99px; background: var(--line); margin-top: 10px; overflow: hidden; }
.node .bar b { display: block; height: 100%; border-radius: 99px; }
.link { display: grid; place-items: center; color: var(--mute); position: relative; }
.link small { position: absolute; top: 14px; font-size: 11px; font-weight: 700; color: var(--fg2); }
@media (max-width: 900px) {
    .chain { grid-template-columns: 1fr; gap: 8px; } .link { grid-auto-flow: column; gap: 8px; } .link svg { transform: rotate(90deg); } .link small { position: static; }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation-duration: .01s !important; transition: none !important; } }
</style>
"""


def apply_style(page_title: str) -> None:
    """Page config + shared CSS + menu. Call once, first thing on every page."""
    st.set_page_config(page_title=f"{page_title} · Bullwhip Control Tower", page_icon=str(Path(__file__).with_name("icon.svg")), layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    logo = Path(__file__).with_name("logo.svg")
    if not logo.exists() or logo.read_text(encoding="utf-8") != LOGO_SVG:
        logo.write_text(LOGO_SVG, encoding="utf-8")
    st.logo(str(logo))
    theme_button()
    _menu(page_title)
    start_loading_agents()  # in the background, so the Scenario page opens quickly
    if page_title != "Scenario":
        with st.container(key="ask_button"):  # a link, so the answer on the Scenario page is not lost
            st.page_link("pages/3_Scenario.py", label="Ask the agents", icon=":material/forum:")


def _menu(current: str) -> None:
    with st.sidebar:
        for group, pages in MENU:
            if group:
                html(f'<div class="menu-group">{group}</div>')
            for page, name, symbol in pages:
                with st.container(key=f"menu_{'on' if name == current else 'off'}_{name.replace(' ', '_')}"):
                    st.page_link(page, label=name, icon=f":material/{symbol}:")
        html('<div class="menu-foot">Practice data and practice SAP system.'
             '<img class="brand-light" src="app/static/brand/logo-hell.png" alt="AI Impact Network by mAIkers Munich">'
             '<img class="brand-dark" src="app/static/brand/logo.png" alt="AI Impact Network by mAIkers Munich"></div>')


def page_header(eyebrow: str, title: str, text: str = "", facts: tuple = ()) -> None:
    """The top of every page. facts: short labels on the right, for example the week of the data."""
    # "Week of …" gets its own class: the live replay on Home changes it while it plays
    pills = "".join(f'<span class="pill{" week-fact" if fact.startswith(("Week of", "Replay")) else ""}">{escape(fact)}</span>'
                    for fact in facts)
    html(f'<div class="page-head"><div><div class="eyebrow">{escape(eyebrow)}</div><h1>{escape(title)}</h1>'
         f'<div class="lead">{escape(text)}</div></div><div class="facts">{pills}</div></div>')


def card_head(title: str, text: str = "") -> None:
    html(f'<div class="card-head"><h3>{escape(title)}</h3><p>{escape(text)}</p></div>')


def pill(text: str, tone: str) -> str:
    """tone: ok, warn, bad or grey."""
    return f'<span class="pill p-{tone} dot">{escape(text)}</span>'


def table(columns: list, rows: list) -> str:
    """HTML table. columns: names, right-aligned when they start with ">". rows: lists of HTML cells."""
    side = [' class="r"' if c.startswith(">") else "" for c in columns]
    head = "".join(f"<th{r}>{c.lstrip('>')}</th>" for c, r in zip(columns, side))
    body = "".join("<tr>" + "".join(f"<td{r}>{cell}</td>" for cell, r in zip(row, side)) + "</tr>" for row in rows)
    return f'<div class="tbl-wrap"><table class="tbl"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def html(markup: str) -> None:
    """Render an HTML block. Lines are stripped so Markdown never treats them as code."""
    st.markdown("\n".join(line.strip() for line in markup.splitlines()), unsafe_allow_html=True)


@contextmanager
def loading(text: str = "Loading", at_least: float = 0.0, once: bool = True):
    """Show the loader in the center of the page while the code inside `with loading("..."):` runs.

    Each text is shown once per visit: after that the data is cached, and the page must not jump.
    at_least: seconds it stays visible, so a quick start doesn't look like a flicker.
    once=False: shown on every run, for work that changes with the user's choice. Cached runs end before
    the loader fades in (0.15 s), so they never flash.
    """
    spot = st.empty()
    if once and st.session_state.get(f"loaded: {text}"):
        yield
        return
    spot.markdown(
        f'<div class="loader-spot"><div class="loader" role="status"><div class="ic">{icon("wave", 34)}</div>'
        f'{text}<div class="track"><i></i></div></div></div>',
        unsafe_allow_html=True,
    )
    began = time.time()
    time.sleep(0.05)  # lets the browser draw the loader before the heavy work starts
    try:
        yield
        time.sleep(max(0.0, at_least - (time.time() - began)))
        st.session_state[f"loaded: {text}"] = True
    finally:
        spot.empty()


def loader_in_card(text: str) -> str:
    return f'<div class="loader-in-card" role="status">{escape(text)}<div class="track"><i></i></div></div>'


def count_up(text: str) -> str:
    """Make the first number in a text count up from 0: "×1.7", "104 weeks", "3"."""
    def animated(match):
        number = match.group()
        kind = "count dec" if "." in number else "count"
        return f'<b class="{kind}" role="img" aria-label="{number}" style="--to:{int(number.replace(".", ""))}"></b>'
    return re.sub(r"\d+(\.\d)?", animated, text, count=1)


# --- Building blocks ----------------------------------------------------------------------
def kpi_row(items) -> str:
    """HTML of the key figures. items = list of (icon, label, value, note)."""
    cards = "".join(f'<div class="kpi"><div class="label">{label}{icon(ic, 18)}</div><div class="val">{count_up(value)}</div>'
                    f'<div class="note">{note}</div></div>' for ic, label, value, note in items)
    return f'<div class="kpis">{cards}</div>'


def chain_markup(level_ratios: dict, step_ratios: dict, animate: bool = False) -> str:
    """HTML of the supply chain as connected nodes, customer first. level_ratios: level -> avg ratio."""
    number = count_up if animate else str
    levels = list(level_ratios)
    icons = {"Customer": "customer", "Distributor": "distributor",
             "Wholesaler": "wholesaler", "Manufacturer": "manufacturer"}
    top = max(level_ratios.values()) or 1
    parts = []
    for i, lvl in enumerate(levels):
        r = level_ratios[lvl]
        color = f"var(--{lvl.lower()})"
        sub = "real demand" if lvl == "Customer" else "order swing vs. demand"
        parts.append(
            f'<div class="node"><div class="top"><div class="ic">'
            f'{icon(icons[lvl], 18, color)}</div>{lvl}</div>'
            f'<div class="ratio" style="color:{color if lvl != "Customer" else "var(--fg)"}">{number(f"{r:.1f}×")}</div>'
            f'<div class="sub">{sub}</div>'
            f'<div class="bar"><b style="width:{min(r / top, 1) * 100:.0f}%;background:{color}"></b></div></div>'
        )
        if i < len(levels) - 1:
            nxt = levels[i + 1]
            parts.append(f'<div class="link"><small>×{step_ratios[nxt]:.1f}</small>{icon("arrow", 20)}</div>')
    columns = " 44px ".join(["1fr"] * len(levels))
    return f'<div class="chain" style="--columns:{columns}">{"".join(parts)}</div>'


def style_fig(fig, height: int):
    """Plotly look that matches the cards."""
    fig.update_layout(
        height=height,
        margin=dict(l=4, r=4, t=36, b=4),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family="'Inter Variable', system-ui, sans-serif", color=INK, size=13),
        hoverlabel=dict(bgcolor="#ffffff", font_color=INK, bordercolor=LINE),
        legend=dict(orientation="h", y=1.1, x=0, font_color=INK_2),
    )
    fig.update_xaxes(showgrid=False, linecolor=LINE, tickfont_color=INK_2)
    fig.update_yaxes(gridcolor=LINE, zeroline=False, tickfont_color=INK_2, title_font_color=INK_2)
    return fig


# Drag on a chart to zoom in; these three buttons (top right) zoom in, zoom out and reset
PLOT_CONFIG = {
    "displayModeBar": True,
    "displaylogo": False,
    "modeBarButtons": [["zoomIn2d", "zoomOut2d", "resetScale2d"]],
}