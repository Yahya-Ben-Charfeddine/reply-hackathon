import sys
from pathlib import Path

import streamlit as st

# Let this page import from the project root (data/, tools/, ui/)
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.style import apply_style, chain_strip, hero, html, kpi_row, loading, step_cards  # noqa: E402

apply_style("Home")  # must be the first Streamlit call

from data.fake_data import generate_data  # noqa: E402
from tools.bullwhip import bullwhip_ratio  # noqa: E402


@st.cache_data(show_spinner=False)
def load():
    df = generate_data()
    ratios = bullwhip_ratio(df)
    level = ratios.groupby("level", observed=True)["ratio"].mean().to_dict()
    step = ratios.groupby("level", observed=True)["step_ratio"].mean().to_dict()
    cement = df[df["product"] == "CEM-1001"]
    demand = cement[cement["level"] == "Customer"]["quantity"].tolist()
    orders = cement[cement["level"] == "Manufacturer"]["quantity"].tolist()
    return level, step, demand, orders, df["product"].nunique(), df["week"].nunique()


with loading("Loading the supply chain"):
    level, step, demand, orders, n_products, n_weeks = load()
manu = level["Manufacturer"]

html("""
<div class="eyebrow">Supply chain planning · AI agents</div>
""")
st.title("Bullwhip Control Tower")
st.write("AI agents that see real demand together, plan ahead, and stop small swings from turning into big costs.")

hero(
    manu,
    f"Manufacturer orders swing <b>{manu:.1f} times</b> more than what customers actually buy. "
    "Every level reacts to the one below it, and the swings add up.",
    demand,
    orders,
)

jump_level = max((k for k in step if k != "Customer"), key=lambda k: step[k])
kpi_row([
    ("box", "blue", "Products tracked", f"{n_products}", "cement, sand, bricks"),
    ("trend", "orange", "Biggest jump", f"×{step[jump_level]:.1f}", f"into the {jump_level.lower()} level"),
    ("wave", "green", "History analysed", f"{n_weeks} weeks", "two full construction seasons"),
])

st.markdown("#### How the swing builds up")
chain_strip(level, step)

st.markdown("#### What the tool does")
step_cards([
    ("trend", "blue", 1, "See demand", "Forecast each product with seasons, holidays and promotions.",
     "Open forecast", "/Forecast"),
    ("bars", "orange", 2, "Find the bullwhip", "Measure where order swings grow along the chain.",
     "Open overview", "/Overview"),
    ("hub", "green", 3, "Plan together", "Four AI agents agree on one plan before anyone orders.",
     "Run a scenario", "/Scenario"),
])

st.caption("Data: synthetic until the hackathon dataset arrives.")