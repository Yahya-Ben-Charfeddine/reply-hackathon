"""Shared look for every page: navy sidebar, white cards, pill shapes, icons.

Use on every page, as the FIRST Streamlit call:
    from ui.style import apply_style
    apply_style("Overview")
"""

import re
from contextlib import contextmanager
from pathlib import Path

import streamlit as st

from ui.warmup import start_loading_agents

# --- Design tokens -----------------------------------------------------------------
NAVY = "#14284b"
NAVY_2 = "#1f3f78"       # lighter navy for gradients
NAVY_SOFT = "#e8edf6"
ACCENT = "#ffb547"       # warm accent on navy (manufacturer line in the hero)
INK = "#111827"
INK_2 = "#6b7280"
LINE = "#e7e9ee"
BG = "#f4f6f9"
CARD = "#ffffff"
GRID = "#eef0f3"

# Chart colors (validated): products = identity, levels = order along the chain
PRODUCT_COLORS = ["#257de0", "#f47230", "#00b894"]
LEVEL_COLORS = {
    "Customer": "#9aa1ad",
    "Distributor": "#84b9f3",
    "Wholesaler": "#2370cd",
    "Manufacturer": "#0e3d7e",
}
# Icon tile tints for KPI cards
TONES = {
    "blue": ("#e7f0fd", "#1f6fd1"),
    "orange": ("#fdeee4", "#d35f1c"),
    "green": ("#e2f6f0", "#0a8f6f"),
    "navy": (NAVY_SOFT, NAVY),
}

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
    "arrow": '<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>',
}


def icon(name: str, size: int = 20, color: str = "currentColor") -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{_ICON_PATHS[name]}</svg>'
    )


LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="220" height="40" viewBox="0 0 220 40">'
    '<rect x="2" y="4" width="32" height="32" rx="9" fill="#ffffff" fill-opacity="0.12"/>'
    '<path d="M8 26c3-9 5-9 8 0s5 9 8 0 4-9 6-5" fill="none" stroke="#ffb547" stroke-width="2.6" '
    'stroke-linecap="round"/>'
    '<text x="44" y="18" font-family="Inter, Segoe UI, sans-serif" font-size="14" font-weight="800" '
    'fill="#ffffff">Bullwhip</text>'
    '<text x="44" y="33" font-family="Inter, Segoe UI, sans-serif" font-size="11" font-weight="500" '
    'fill="#ffffff" fill-opacity="0.65">Control Tower</text></svg>'
)

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stMarkdown, .stText, button, input, select, textarea {{
    font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif !important;
}}

/* Page */
.stApp {{ background: {BG}; }}
.block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1240px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
/* Hide Streamlit's own buttons one by one: the toolbar also holds the button that reopens the sidebar */
[data-testid="stToolbarActions"], [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"],
[data-testid="stHeaderLogoContainer"], [data-testid="stDecoration"], #MainMenu, footer {{ display: none !important; }}
[data-testid="stSidebarCollapseButton"] {{ visibility: visible !important; }}
[data-testid="stExpandSidebarButton"] {{
    background: {NAVY} !important; border-radius: 10px !important; width: 38px; height: 38px;
    display: grid; place-items: center; box-shadow: 0 4px 12px -4px rgba(20,40,75,.6);
}}
[data-testid="stExpandSidebarButton"]:hover {{ background: {NAVY_2} !important; }}
[data-testid="stExpandSidebarButton"] * {{ color: #ffffff !important; }}
h1 {{ font-weight: 800 !important; letter-spacing: -0.025em; color: {INK}; }}
h2, h3, h4 {{ font-weight: 700 !important; letter-spacing: -0.01em; color: {INK}; }}

/* Sidebar: navy, white text, soft pill for the active page */
section[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, {NAVY} 0%, #0f1f3b 100%);
    border-right: none;
}}
section[data-testid="stSidebar"] * {{ color: rgba(255,255,255,0.78) !important; }}
section[data-testid="stSidebar"] a {{ border-radius: 10px; margin: 2px 0; }}
section[data-testid="stSidebar"] a:hover {{ background: rgba(255,255,255,0.08) !important; }}
section[data-testid="stSidebar"] a[aria-current="page"] {{ background: rgba(255,255,255,0.14) !important; }}
section[data-testid="stSidebar"] a[aria-current="page"] * {{ color: #ffffff !important; font-weight: 600; }}
[data-testid="stSidebarHeader"] img {{ height: 40px !important; }}

/* Cards from st.container(key="card_...") */
[class*="st-key-card"] {{
    background: {CARD}; border: 1px solid {LINE}; border-radius: 18px;
    padding: 20px 22px; box-shadow: 0 1px 3px rgba(16,24,40,.05);
}}

/* Zoom buttons on the charts: always visible, big enough to click */
.js-plotly-plot .modebar {{ opacity: 1 !important; }}
.js-plotly-plot .modebar-group {{ display: flex !important; gap: 6px; background: transparent !important; padding: 0 !important; }}
.js-plotly-plot .modebar-btn {{
    display: grid !important; place-items: center; width: 32px; height: 32px; padding: 0 !important;
    background: {NAVY_SOFT} !important; border-radius: 9px;
}}
.js-plotly-plot .modebar-btn:hover {{ background: #d3deef !important; }}
.js-plotly-plot .modebar-btn svg {{ width: 16px; height: 16px; position: static !important; }}
.js-plotly-plot .modebar-btn path {{ fill: {NAVY} !important; }}

/* "Ask the agents": small button, bottom right on every page except Scenario */
.st-key-ask_button {{ position: fixed; right: 28px; bottom: 24px; width: auto !important; z-index: 100; }}
.st-key-ask_button a {{
    background: {NAVY} !important; border-radius: 999px !important; padding: 12px 20px !important;
    box-shadow: 0 12px 26px -10px rgba(20,40,75,.7); transition: transform .15s ease, background .15s ease;
}}
.st-key-ask_button a:hover {{ background: {NAVY_2} !important; transform: translateY(-2px); }}
.st-key-ask_button a * {{ color: #ffffff !important; font-weight: 600; }}

/* Inputs */
.stButton > button {{ border-radius: 999px !important; }}
.stButton > button[kind="primary"] {{ background: {NAVY}; border-color: {NAVY}; }}
[data-testid="stAlert"] {{ border-radius: 14px; border: 1px solid #d6e0f0; background: {NAVY_SOFT}; }}

/* ---------- Custom HTML blocks ---------- */
.eyebrow {{ font-size: 12px; font-weight: 600; letter-spacing: .1em; text-transform: uppercase; color: {INK_2}; }}

/* Loader in the center of the page, see loading(). It only appears after 0.15 s, so quick updates never flash */
.loader-spot {{ height: 0; padding-left: 50%; }}
.loader {{
    position: fixed; top: 42vh; width: 240px; margin-left: -120px; z-index: 50; text-align: center;
    font-size: 14px; font-weight: 600; color: {INK_2}; opacity: 0; animation: loader-in .2s .15s forwards;
}}
.loader .ic {{ width: 64px; height: 64px; margin: 0 auto 16px; border-radius: 18px; background: {NAVY};
               display: grid; place-items: center; box-shadow: 0 14px 28px -12px rgba(20,40,75,.6); }}
.loader .ic path {{ stroke-dasharray: 30; animation: loader-wave 1.4s ease-in-out infinite; }}
.loader .track {{ height: 6px; margin-top: 14px; border-radius: 3px; background: #dde3ee; overflow: hidden; }}
.loader .track i {{ display: block; width: 40%; height: 100%; border-radius: 3px; background: {NAVY};
                    animation: loader-bar 1.2s ease-in-out infinite; }}
@keyframes loader-in {{ to {{ opacity: 1; }} }}
@keyframes loader-wave {{ 0% {{ stroke-dashoffset: 30; }} 50% {{ stroke-dashoffset: 0; }} 100% {{ stroke-dashoffset: -30; }} }}
@keyframes loader-bar {{ from {{ transform: translateX(-100%); }} to {{ transform: translateX(250%); }} }}

/* Numbers that count up from 0when the page opens, see count_up() */
@property --n {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}
@keyframes count-up {{ from {{ --n: 0; }} }}
.count {{ --n: var(--to); animation: count-up .9s cubic-bezier(.2,.7,.2,1); font-weight: inherit !important;
          font-variant-numeric: tabular-nums; counter-reset: whole var(--n); }}
.count::after {{ content: counter(whole); }}
.count.dec {{ counter-reset: whole round(down, var(--n) / 10, 1) tenth mod(var(--n), 10); }}
.count.dec::after {{ content: counter(whole) "." counter(tenth); }}
@media (prefers-reduced-motion: reduce) {{ .count {{ animation: none; }} }}

/* Hero */
.hero {{
    display: grid; grid-template-columns: 1fr 1.25fr; gap: 28px; align-items: center;
    background: radial-gradient(120% 140% at 100% 0%, {NAVY_2} 0%, {NAVY} 55%, #0d1c37 100%);
    color: #fff; border-radius: 24px; padding: 34px 36px; margin: 8px 0 22px 0;
    box-shadow: 0 18px 40px -18px rgba(20,40,75,.55);
}}
.hero .tag {{
    display: inline-flex; gap: 8px; align-items: center; font-size: 12px; font-weight: 600;
    letter-spacing: .08em; text-transform: uppercase; background: rgba(255,255,255,.1);
    padding: 6px 12px; border-radius: 999px; color: rgba(255,255,255,.85);
}}
.hero .value {{ font-size: 76px; font-weight: 800; line-height: 1; letter-spacing: -0.04em; margin: 18px 0 10px; }}
.hero .value span {{ color: {ACCENT}; }}
.hero .text {{ font-size: 18px; line-height: 1.5; color: rgba(255,255,255,.88); max-width: 420px; }}
.hero .chart {{ background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.1);
               border-radius: 18px; padding: 16px 18px 10px; }}
.hero .legend {{ display: flex; gap: 18px; font-size: 12px; color: rgba(255,255,255,.75); margin-bottom: 6px; }}
.hero .legend i {{ display: inline-block; width: 14px; height: 3px; border-radius: 2px; vertical-align: middle; margin-right: 6px; }}

/* KPI cards */
.kpis {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 22px; }}
.kpi {{
    display: flex; gap: 14px; align-items: flex-start; background: {CARD}; border: 1px solid {LINE};
    border-radius: 18px; padding: 18px 20px; box-shadow: 0 1px 3px rgba(16,24,40,.05);
}}
.kpi .ic {{ flex: none; width: 42px; height: 42px; border-radius: 12px; display: grid; place-items: center; }}
.kpi .label {{ font-size: 13px; color: {INK_2}; }}
.kpi .val {{ font-size: 30px; font-weight: 800; color: {INK}; letter-spacing: -0.02em; line-height: 1.15; }}
.kpi .note {{ font-size: 12px; color: {INK_2}; margin-top: 2px; }}

/* Supply chain strip */
.chain {{
    display: grid; grid-template-columns: 1fr 44px 1fr 44px 1fr 44px 1fr; align-items: stretch;
    background: {CARD}; border: 1px solid {LINE}; border-radius: 20px; padding: 18px;
    box-shadow: 0 1px 3px rgba(16,24,40,.05); margin-bottom: 22px;
}}
.node {{ border-radius: 14px; padding: 14px 14px 12px; background: #fafbfc; border: 1px solid {LINE}; }}
.node .top {{ display: flex; align-items: center; gap: 10px; font-size: 13px; font-weight: 600; color: {INK}; }}
.node .ic {{ width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; }}
.node .ratio {{ font-size: 26px; font-weight: 800; letter-spacing: -0.02em; margin: 10px 0 2px; }}
.node .sub {{ font-size: 12px; color: {INK_2}; }}
.node .bar {{ height: 6px; border-radius: 3px; background: {GRID}; margin-top: 10px; overflow: hidden; }}
.node .bar b {{ display: block; height: 100%; border-radius: 3px; }}
.link {{ display: grid; place-items: center; color: #b3bac6; position: relative; }}
.link small {{ position: absolute; top: 14px; font-size: 11px; font-weight: 700; color: {INK_2}; }}

/* Step cards */
.steps {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }}
.step {{
    display: block; text-decoration: none !important; background: {CARD}; border: 1px solid {LINE};
    border-radius: 18px; padding: 20px 22px; box-shadow: 0 1px 3px rgba(16,24,40,.05);
    transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease;
}}
.step:hover {{ transform: translateY(-3px); box-shadow: 0 14px 28px -14px rgba(20,40,75,.35); border-color: #c9d5ea; }}
.step .ic {{ width: 44px; height: 44px; border-radius: 12px; display: grid; place-items: center; margin-bottom: 14px; }}
.step .num {{ font-size: 12px; font-weight: 600; letter-spacing: .1em; color: {INK_2}; }}
.step .title {{ font-size: 18px; font-weight: 700; color: {INK}; margin: 2px 0 6px; }}
.step .desc {{ font-size: 14px; line-height: 1.5; color: {INK_2}; min-height: 42px; }}
.step .go {{ display: inline-flex; align-items: center; gap: 6px; margin-top: 14px; font-size: 13px;
             font-weight: 600; color: {NAVY}; background: {NAVY_SOFT}; padding: 6px 12px; border-radius: 999px; }}
</style>
"""


def apply_style(page_title: str) -> None:
    """Page config + shared CSS + logo. Call once, first thing on every page."""
    st.set_page_config(page_title=f"{page_title} · Bullwhip Control Tower", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    logo = Path(__file__).with_name("logo.svg")
    if not logo.exists():
        logo.write_text(LOGO_SVG, encoding="utf-8")
    st.logo(str(logo))
    start_loading_agents()  # in the background, so the Scenario page opens quickly
    if page_title != "Scenario":
        with st.container(key="ask_button"):  # a link, so the answer on the Scenario page is not lost
            st.page_link("pages/3_Scenario.py", label="Ask the agents", icon=":material/forum:")


def html(markup: str) -> None:
    """Render an HTML block. Lines are stripped so Markdown never treats them as code."""
    st.markdown("\n".join(line.strip() for line in markup.splitlines()), unsafe_allow_html=True)


@contextmanager
def loading(text: str = "Loading"):
    """Show the loader in the center of the page while the code inside `with loading("..."):` runs.

    Each text is shown once per visit: after that the data is cached, and the page must not jump.
    """
    spot = st.empty()
    if st.session_state.get(f"loaded: {text}"):
        yield
        return
    spot.markdown(
        f'<div class="loader-spot"><div class="loader" role="status"><div class="ic">{icon("wave", 34, ACCENT)}</div>'
        f'{text}<div class="track"><i></i></div></div></div>',
        unsafe_allow_html=True,
    )
    try:
        yield
        st.session_state[f"loaded: {text}"] = True
    finally:
        spot.empty()


def count_up(text: str) -> str:
    """Make the first number in a text count up from 0: "×1.7", "104 weeks", "3"."""
    def animated(match):
        number = match.group()
        kind = "count dec" if "." in number else "count"
        return f'<b class="{kind}" role="img" aria-label="{number}" style="--to:{int(number.replace(".", ""))}"></b>'
    return re.sub(r"\d+(\.\d)?", animated, text, count=1)


# --- Building blocks ----------------------------------------------------------------------
def _sparkline(series_list, width=560, height=170, pad=8):
    """SVG with one path per (values, color, stroke_width). Shared y-scale."""
    all_vals = [v for values, _, _ in series_list for v in values]
    lo, hi = min(all_vals), max(all_vals)
    span = (hi - lo) or 1
    paths = []
    for values, color, sw in series_list:
        n = len(values)
        pts = [
            (pad + i * (width - 2 * pad) / (n - 1), height - pad - (v - lo) / span * (height - 2 * pad))
            for i, v in enumerate(values)
        ]
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        paths.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" '
                     f'stroke-linejoin="round" stroke-linecap="round"/>')
    grid = "".join(
        f'<line x1="0" x2="{width}" y1="{y}" y2="{y}" stroke="white" stroke-opacity=".08"/>'
        for y in (height * 0.25, height * 0.5, height * 0.75)
    )
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" '
            f'preserveAspectRatio="none">{grid}{"".join(paths)}</svg>')


def hero(value: float, text: str, demand, orders) -> None:
    chart = _sparkline([(demand, "rgba(255,255,255,0.55)", 2), (orders, ACCENT, 2.6)])
    html(f"""
    <div class="hero">
      <div>
        <div class="tag">{icon("wave", 14)} The problem today</div>
        <div class="value">{count_up(f"{value:.1f}")}<span>×</span></div>
        <div class="text">{text}</div>
      </div>
      <div class="chart">
        <div class="legend">
          <span><i style="background:rgba(255,255,255,.55)"></i>Customer demand</span>
          <span><i style="background:{ACCENT}"></i>Manufacturer orders</span>
          <span style="margin-left:auto;opacity:.7">2 years · weekly</span>
        </div>
        {chart}
      </div>
    </div>
    """)


def kpi_row(items) -> None:
    """items = list of (icon, tone, label, value, note)."""
    cards = ""
    for ic, tone, label, value, note in items:
        bg, fg = TONES[tone]
        cards += (f'<div class="kpi"><div class="ic" style="background:{bg}">{icon(ic, 22, fg)}</div>'
                  f'<div><div class="label">{label}</div><div class="val">{count_up(value)}</div>'
                  f'<div class="note">{note}</div></div></div>')
    html(f'<div class="kpis">{cards}</div>')


def chain_markup(level_ratios: dict, step_ratios: dict, animate: bool = False) -> str:
    """HTML of the supply chain as 4 connected nodes. level_ratios: level -> avg ratio."""
    number = count_up if animate else str
    levels = ["Customer", "Distributor", "Wholesaler", "Manufacturer"]
    icons = {"Customer": "customer", "Distributor": "distributor",
             "Wholesaler": "wholesaler", "Manufacturer": "manufacturer"}
    top = max(level_ratios.values()) or 1
    parts = []
    for i, lvl in enumerate(levels):
        r = level_ratios[lvl]
        color = LEVEL_COLORS[lvl]
        sub = "real demand" if lvl == "Customer" else "order swing vs. demand"
        parts.append(
            f'<div class="node"><div class="top"><div class="ic" style="background:{color}22">'
            f'{icon(icons[lvl], 18, color)}</div>{lvl}</div>'
            f'<div class="ratio" style="color:{color if lvl != "Customer" else INK}">{number(format(r, ".1f") + "×")}</div>'
            f'<div class="sub">{sub}</div>'
            f'<div class="bar"><b style="width:{min(r / top, 1) * 100:.0f}%;background:{color}"></b></div></div>'
        )
        if i < len(levels) - 1:
            nxt = levels[i + 1]
            parts.append(f'<div class="link"><small>×{step_ratios[nxt]:.1f}</small>{icon("arrow", 20)}</div>')
    return f'<div class="chain">{"".join(parts)}</div>'


def chain_strip(level_ratios: dict, step_ratios: dict) -> None:
    html(chain_markup(level_ratios, step_ratios, animate=True))


def step_cards(steps) -> None:
    """steps = list of (icon, tone, number, title, description, link_label, url)."""
    cards = ""
    for ic, tone, num, title, desc, label, url in steps:
        bg, fg = TONES[tone]
        cards += (f'<a class="step" href="{url}" target="_self">'
                  f'<div class="ic" style="background:{bg}">{icon(ic, 22, fg)}</div>'
                  f'<div class="num">STEP {num}</div><div class="title">{title}</div>'
                  f'<div class="desc">{desc}</div>'
                  f'<div class="go">{label} {icon("arrow", 14)}</div></a>')
    html(f'<div class="steps">{cards}</div>')


def style_fig(fig, height: int):
    """Plotly look that matches the cards."""
    fig.update_layout(
        height=height,
        margin=dict(l=4, r=4, t=36, b=4),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, system-ui, sans-serif", color=INK, size=13),
        hoverlabel=dict(bgcolor="#ffffff", font_color=INK, bordercolor=LINE),
        legend=dict(orientation="h", y=1.1, x=0, font_color=INK_2),
    )
    fig.update_xaxes(showgrid=False, linecolor=LINE, tickfont_color=INK_2)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont_color=INK_2, title_font_color=INK_2)
    return fig


# Drag on a chart to zoom in; these three buttons (top right) zoom in, zoom out and reset
PLOT_CONFIG = {
    "displayModeBar": True,
    "displaylogo": False,
    "modeBarButtons": [["zoomIn2d", "zoomOut2d", "resetScale2d"]],
}