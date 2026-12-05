"""Results: the traditional chain vs. our system on the client's five metrics (Person 4)."""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.style import apply_style, card_head, html, loading, page_header, table  # noqa: E402

apply_style("Results")  # must be the first Streamlit call

from contracts.models import Scenario  # noqa: E402
from tools.compare import compare  # noqa: E402
from tools.interfaces import load_tables  # noqa: E402

PRESETS = {
    "Challenge: demand +30% and main supplier 4 weeks late":
        dict(demand_uplift_pct=30, uplift_weeks=12, delayed_supplier="SUP-100", supplier_delay_weeks=4),
    "Demand spike only: +30% for 12 weeks":
        dict(demand_uplift_pct=30, uplift_weeks=12),
    "Supplier delay only: main supplier 4 weeks late":
        dict(delayed_supplier="SUP-100", supplier_delay_weeks=4),
    "Normal half year":
        dict(),
}

CSS = """
<style>
.r-lead{font-size:17px;line-height:1.55;color:var(--fg);margin:4px 0 10px}
.r-lead b{color:var(--ok-t)}
.r-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;margin:6px 0 8px}
.r-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:var(--shadow);transition:transform .15s ease,box-shadow .15s ease}
.r-card:hover{transform:translateY(-2px);box-shadow:var(--shadow-lg)}
.r-label{font-size:14px;font-weight:600}
.r-unit{font-size:12px;color:var(--mute);margin-bottom:12px}
.r-row{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-top:8px}
.r-who{font-size:12px;font-weight:600;color:var(--mute);white-space:nowrap}
.r-val{font-size:14px;font-weight:600;color:var(--mute);font-variant-numeric:tabular-nums}
.r-val.ours{font-family:var(--display);font-size:20px;font-weight:800;color:var(--fg);letter-spacing:-.02em}
.r-bar{height:6px;border-radius:99px;background:var(--line);margin-top:4px;overflow:hidden}
.r-bar b{display:block;height:100%;border-radius:99px;animation:grow .8s ease-out}
@keyframes grow{from{width:0}}
.r-badge{margin-top:12px}
.r-note{font-size:13px;color:var(--mute);margin-top:6px}
.was{color:var(--mute)}
@media (max-width:1100px){.r-grid{grid-template-columns:repeat(2,1fr)}}
</style>
"""


def fmt(key: str, v: float) -> str:
    if key == "inventory_cost_eur":
        return f"€{v:,.0f}"
    if key == "stockout_units":
        return f"{v:,.0f}"
    if key in ("service_level_pct", "order_shock_pct"):
        return f"{v:.1f}%"
    return f"{v:.1f}×"


def change_text(row: dict) -> str:
    """Same rounding everywhere: whole percents, one decimal for percentage points."""
    sign = "+" if row["change"] > 0 else "-" if row["change"] < 0 else ""
    if row["change_unit"] == "pts":
        return f"{sign}{abs(row['change']):.1f} pts"
    return f"{sign}{abs(row['change']):.0f}%"


def card(row: dict) -> str:
    key, b, c = row["key"], row["traditional"], row["ours"]
    top = max(abs(b), abs(c)) or 1
    if row["improved"] is None:
        cls, text = "p-grey", "no change"
    else:
        cls = "p-ok" if row["improved"] else "p-warn"
        text = change_text(row)
    ours_color = "var(--ok)" if row["improved"] in (True, None) else "var(--warn)"
    return f"""<div class="r-card">
      <div class="r-label">{row['metric']}</div><div class="r-unit">{row['unit']}</div>
      <div class="r-row"><span class="r-who">Traditional</span><span class="r-val">{fmt(key, b)}</span></div>
      <div class="r-bar"><b style="width:{abs(b) / top * 100:.0f}%;background:var(--line2)"></b></div>
      <div class="r-row"><span class="r-who">Our system</span><span class="r-val ours">{fmt(key, c)}</span></div>
      <div class="r-bar"><b style="width:{abs(c) / top * 100:.0f}%;background:{ours_color}"></b></div>
      <span class="pill r-badge {cls}">{text}</span></div>"""


def headline(rows: list[dict]) -> str:
    by = {r["key"]: r for r in rows}
    wins = []
    if by["stockout_units"]["improved"] and by["stockout_units"]["traditional"] > 0:
        wins.append(f"cuts stockouts by <b>{abs(by['stockout_units']['change']):.0f}%</b>")
    if by["inventory_cost_eur"]["improved"]:
        wins.append(f"stock cost by <b>{abs(by['inventory_cost_eur']['change']):.0f}%</b>")
    if by["bullwhip_ratio"]["improved"]:
        wins.append(f"makes orders <b>{abs(by['bullwhip_ratio']['change']):.0f}% calmer</b>")
    if not wins:
        return "In this scenario both approaches perform about the same."
    text = "In this scenario our system " + ", ".join(wins[:-1]) + (" and " if len(wins) > 1 else "") + wins[-1] + "."
    if by["service_level_pct"]["change"] and by["service_level_pct"]["change"] > 0:
        text += f" Customers get their goods on time <b>{by['service_level_pct']['ours']:.1f}%</b> of the time."
    return text


@st.cache_data(show_spinner=False)
def run(params: tuple) -> dict:
    return compare(Scenario(name="Results", **dict(params)))


st.markdown(CSS, unsafe_allow_html=True)
page_header("Proof", "Traditional chain vs. our system", "The same half year, played twice in the digital twin: once with the old way of ordering, once with ours.",
            ("8 products", "26 weeks"))

choice = st.selectbox("Scenario", list(PRESETS), index=0)
params = dict(PRESETS[choice])
with st.expander("Build your own scenario"):
    c1, c2, c3 = st.columns(3)
    up = c1.slider("Demand change (%)", -30, 60, int(params.get("demand_uplift_pct", 0)), step=5)
    weeks = c2.slider("For how many weeks", 0, 26, int(params.get("uplift_weeks", 0)),
                      help="0 = for the whole half year")
    delay = c3.slider("Main supplier delay (weeks)", 0, 8, int(params.get("supplier_delay_weeks", 0)))
    params = dict(demand_uplift_pct=float(up), uplift_weeks=int(weeks), supplier_delay_weeks=int(delay),
                  delayed_supplier="SUP-100" if delay else None)

with loading("Playing the half year twice", once=False):  # each new scenario runs the digital twin again
    result = run(tuple(sorted(params.items())))
rows = result["metrics"]

st.markdown(f'<div class="r-lead">{headline(rows)}</div>', unsafe_allow_html=True)
st.markdown('<div class="r-grid">' + "".join(card(r) for r in rows) + "</div>", unsafe_allow_html=True)

worse = [r for r in rows if r["improved"] is False]
if worse:
    w = ", ".join(f"{r['metric'].lower()} {change_text(r)}" for r in worse)
    st.markdown(f'<div class="r-note">Trade-off in this scenario: {w}. '
                f'Our system keeps a safety buffer at every level so customers keep getting their goods.</div>',
                unsafe_allow_html=True)

names = load_tables()["products"].set_index("Product").ProductGroup.str.capitalize()


def before_after(row, column: str, form: str) -> str:
    return f'<span class="was">{form.format(row[column + " (traditional)"])} →</span> <b>{form.format(row[column + " (ours)"])}</b>'


with st.container(key="card_products"):
    card_head("Product by product", "Traditional chain → our system")
    html(table(["Product", ">Bullwhip", ">Missed units", ">Stock cost", ">Weeks with order shocks"], [
        [f"{names[row['Product']]}<small>{row['Product']}</small>", before_after(row, "Bullwhip", "{:.1f}×"), before_after(row, "Missed units", "{:,}"),
         before_after(row, "Stock cost €", "€{:,}"), before_after(row, "Order shocks", "{}")]
        for _, row in result["products"].iterrows()]))

with st.expander("How the two approaches differ"):
    st.markdown(
        "- **Traditional chain:** each level forecasts from the orders it receives, orders up to a target "
        "and over-orders when it is in backlog (the logic behind the starter data).\n"
        "- **Our system:** every level plans on the same real customer demand with a seasonal forecast, "
        "closes only part of the gap each week, never panic-orders, and plans around a supplier delay "
        "as soon as it is announced.\n"
        "- **Stability** counts weeks where the manufacturer's orders jump or drop by more than half a week "
        "of average demand."
    )