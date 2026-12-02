import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

# Let this page import from the project root (data/, tools/, ui/)
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.style import (  # noqa: E402
    INK, INK_2, PLOT_CONFIG, PRODUCT_COLORS, apply_style, chain_strip, html, style_fig,
)

apply_style("Overview")  # must be the first Streamlit call

from data.fake_data import PANIC, PRODUCT_NAMES, generate_data  # noqa: E402
from tools.bullwhip import LEVEL_ORDER, bullwhip_ratio  # noqa: E402
from ui.explorer import EXPLORER_HEIGHT, explorer_html  # noqa: E402


@st.cache_data
def load_data(panic):
    return generate_data(panic=panic)


def insight(ratios):
    """One plain-language sentence that says what the numbers mean."""
    worst = ratios.loc[ratios["ratio"].idxmax()]
    if worst["ratio"] < 1.05:
        return (
            "**No over-reaction:** every level orders exactly what it receives, "
            "so orders swing no more than real demand (1.0×). This is the goal of coordinated planning."
        )
    upstream = ratios[ratios["level"] != "Customer"]
    step = upstream.loc[upstream["step_ratio"].idxmax()]
    below = LEVEL_ORDER[LEVEL_ORDER.index(str(step["level"])) - 1]
    name = PRODUCT_NAMES.get(worst["product"], worst["product"])
    return (
        f"**{name} orders at the {str(worst['level']).lower()} swing {worst['ratio']:.1f}× more "
        f"than what customers actually buy.** The biggest jump happens between "
        f"{below.lower()} and {str(step['level']).lower()} ({step['step_ratio']:.1f}×)."
    )


# --- Header ------------------------------------------------------------------------------
html('<div class="eyebrow">Step 2 · Find the bullwhip</div>')
st.title("Overview")
st.caption("Where does the bullwhip effect build up? Data: synthetic (fake_data.py) until the real dataset arrives.")

# --- What if: the panic slider -------------------------------------------------------------
with st.container(key="card_slider"):
    panic = st.slider(
        "How strongly does each level over-react to a surprise?",
        min_value=0.0, max_value=1.5, value=PANIC, step=0.1,
        help="0 = every level orders exactly what it receives. 0.6 = today's naive ordering. "
             "1.5 = strong panic ordering. Everything on this page updates live.",
    )

df = load_data(panic)
ratios = bullwhip_ratio(df)
products = sorted(df["product"].unique())
color_of = {p: PRODUCT_COLORS[i % len(PRODUCT_COLORS)] for i, p in enumerate(products)}

st.info(insight(ratios))

# --- The chain, live: reacts to the slider ----------------------------------------------
level_avg = ratios.groupby("level", observed=True)["ratio"].mean().to_dict()
step_avg = ratios.groupby("level", observed=True)["step_ratio"].mean().to_dict()
chain_strip(level_avg, step_avg)

# --- Chart 1: the swing grows along the chain ---------------------------------------------
# Label positions at the end of the lines, nudged apart so they never overlap
ends = ratios[ratios["level"] == "Manufacturer"].sort_values("ratio")
min_gap = max(ends["ratio"].max() * 0.07, 0.15)
label_y, prev = {}, None
for _, r in ends.iterrows():
    y = r["ratio"] if prev is None else max(r["ratio"], prev + min_gap)
    label_y[r["product"]] = prev = y

with st.container(key="card_chain"):
    st.markdown("#### Order swings grow at every step up the chain")
    st.caption("Bullwhip ratio = variance of a level's orders ÷ variance of real customer demand. "
               "Dotted line = 1.0, no amplification.")

    fig = go.Figure()
    fig.add_hline(y=1, line_dash="dot", line_color=INK_2, line_width=1)
    for product in products:
        part = ratios[ratios["product"] == product]
        color = color_of[product]
        last = part.iloc[-1]
        name = PRODUCT_NAMES.get(product, product)
        fig.add_scatter(
            x=part["level"].astype(str),
            y=part["ratio"],
            name=name,
            mode="lines+markers",
            line=dict(color=color, width=2, shape="spline", smoothing=0.6),
            marker=dict(size=9, color=color, line=dict(color="#ffffff", width=2)),
            customdata=part["step_ratio"],
            hovertemplate=(
                f"<b>{name}</b> · %{{x}}<br>"
                "Bullwhip ratio: %{y:.2f}×<br>"
                "Jump vs. level below: %{customdata:.2f}×<extra></extra>"
            ),
        )
        fig.add_annotation(
            x=str(last["level"]), y=label_y[product], text=f"{name}  {last['ratio']:.1f}×",
            xanchor="left", xshift=12, showarrow=False, font=dict(color=INK, size=12),
        )
    style_fig(fig, 380)
    fig.update_xaxes(categoryorder="array", categoryarray=LEVEL_ORDER, range=[-0.3, 3.9])
    fig.update_yaxes(title="Bullwhip ratio (×)", rangemode="tozero")
    st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG)

st.write("")

# --- Chart 2: the orders explorer (stock-app style, interactive in the browser) -----------
st.markdown("#### Explore the orders at each level")
st.caption("Pick a level, product and time range. Hover the chart for weekly values.")
components.html(
    explorer_html(df, PRODUCT_NAMES, default_product="CEM-1001", default_level="Manufacturer"),
    height=EXPLORER_HEIGHT,
)

# --- Table view -----------------------------------------------------------------------------------
with st.expander("Show the numbers"):
    table = ratios.assign(product=ratios["product"].map(lambda p: PRODUCT_NAMES.get(p, p))).rename(columns={
        "product": "Product", "level": "Level", "variance": "Variance",
        "ratio": "Bullwhip ratio (×)", "step_ratio": "Jump vs. level below (×)",
    })
    st.dataframe(table.round(2), hide_index=True, width="stretch")