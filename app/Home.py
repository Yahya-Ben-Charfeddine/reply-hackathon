"""The dashboard: what needs attention today, for all products and suppliers in data/."""

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Let this page import from the project root (tools/, agents/, ui/)
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.style import (  # noqa: E402
    BLUE, INK_2, PLOT_CONFIG, apply_style, card_head, chain_markup, html, icon, kpi_row, loader_in_card, page_header, pill, style_fig, table,
)

apply_style("Home")  # must be the first Streamlit call

from tools.interfaces import load_tables  # noqa: E402
from tools.supplier_risk import supplier_alerts, supplier_risk  # noqa: E402
from ui.live_mode import live_mode  # noqa: E402
from ui.scene3d import scene3d  # noqa: E402
YEAR = 52  # weeks
STATUS = {  # risk of the Inventory agent -> (text, colour)
    "HIGH": ("Runs out soon", "bad"),
    "MEDIUM": ("Order now", "warn"),
    "OVERSTOCK": ("Too much stock", "grey"),
    "OK": ("Order later", "ok"),
}
SUPPLIER_STATUS = {"HIGH": ("Slower", "bad"), "MEDIUM": ("Watch", "warn"), "LOW": ("As usual", "ok")}


@st.cache_data(show_spinner=False)
def weekly_orders() -> pd.DataFrame:
    """One row per week and product: what customers bought, and what each level ordered."""
    tables = load_tables()
    demand = tables["customer_demand"].set_index(["Product", "WeekStart"]).DemandQuantity.rename("Customer")
    orders = tables["orders"].pivot(index=["Product", "WeekStart"], columns="Level", values="OrderQuantity")
    return orders.rename(columns=str.capitalize).join(demand).dropna().reset_index()


@st.cache_data(show_spinner=False)
def order_swings() -> dict:
    """Bullwhip of the last 52 weeks per level, as the average over the products."""
    variance = weekly_orders().groupby("Product")[["Customer", "Distributor", "Manufacturer"]].apply(lambda g: g.tail(YEAR).var())
    return variance.div(variance.Customer, axis=0).mean().to_dict()


@st.cache_data(show_spinner=False)
def stock_status() -> pd.DataFrame:
    """The same check as the Inventory agent, without Claude."""
    from agents.inventory_agent import inventory_assessment  # slow on the first visit, so the rest of the page is drawn before
    from contracts.models import Scenario
    from tools.inventory import starting_position

    status = inventory_assessment(Scenario())
    status["stock"] = [starting_position(p)["stock"] for p in status["product"]]
    return status


tables = load_tables()
products = tables["products"].set_index("Product")
week = pd.Timestamp(tables["inventory"].WeekStart.max())
suppliers = supplier_risk()
swings = order_swings()
slow = [s for s in suppliers if s["RiskLevel"] == "HIGH"]

head = st.empty()  # filled after the live replay, which knows the week on screen

with st.container(key="card_live"):
    scene3d(swings, suppliers, f"{week:%d %b %Y}")  # the chain in 3D; turns red with the replay
    shown = live_mode()  # Play: the last weeks as the system saw them, until the alert fires
replay = st.session_state.get("replay_week")
with head.container():
    page_header("Control tower", "Supply chain today", "What needs your attention this week, before small swings turn into big costs.",
                ("Replay · week of " + f"{replay:%d %b %Y}".lstrip("0") if replay is not None else f"Week of {week:%d %b %Y}",
                 f"{len(products)} products", f"{len(suppliers)} suppliers"))
if shown:  # None while the replay shows a calm week
    supplier = shown["supplier"]
    with st.container(key=f"alert_{supplier['Supplier']}", horizontal=True, vertical_alignment="center"):
        html(f'''<div class="notice" role="status">{icon("alert", 18)}<div><b>{supplier["SupplierName"]} is getting slower.</b>
        Deliveries are {supplier["RecentAvgDelayWeeks"]:.1f} weeks late on average, normally {supplier["NormalAvgDelayWeeks"]:.1f}.</div></div>''')
        if st.button("Find a solution", key=f"solve_{supplier['Supplier']}", type="primary"):
            st.session_state["alert"] = shown["alert"]  # the Scenario page starts the agents with it
            st.switch_page("pages/3_Scenario.py")
key_figures = st.empty()


def show_key_figures(to_order: str, note: str) -> None:
    key_figures.markdown(kpi_row([
        ("box", "Products to order", to_order, note),
        ("distributor", "Slow suppliers", f"{len(slow)} of {len(suppliers)}", "compared with their own normal"),
        ("wave", "Order swings", f"{swings['Manufacturer']:.1f}×", "manufacturer orders vs. real demand"),
        ("euro", "Stock value", stock_value, "manufacturer and distributor"),
    ]), unsafe_allow_html=True)


latest = tables["inventory"][tables["inventory"].WeekStart == tables["inventory"].WeekStart.max()]
stock_value = f"€{(latest.StockQuantity * latest.Product.map(products.StandardPrice)).sum() / 1e6:.1f}M"
show_key_figures("…", "checking the stock")

stock_side, supplier_side = st.columns([1.55, 1], gap="small")
with supplier_side, st.container(key="card_suppliers"):
    card_head("Suppliers", "Average delay in the last 8 weeks")
    html(table(["Supplier", ">Delay", "Status"], [
        [f"{s['SupplierName']}<small>{s['Supplier']}</small>", f"{s['RecentAvgDelayWeeks']:.1f} wk", pill(*SUPPLIER_STATUS[s["RiskLevel"]])]
        for s in suppliers]))
with stock_side, st.container(key="card_stock"):
    card_head("Stock status", "What happens in the next 12 weeks if nobody orders")
    stock_table = st.empty()
    stock_table.markdown(loader_in_card("Checking the stock"), unsafe_allow_html=True)

with st.container(key="card_chain"):
    card_head("How the swing builds up", "Average of all products in the last 52 weeks. 1.0× means orders are as calm as real demand.")
    levels = list(swings)
    html(chain_markup(swings, {b: swings[b] / swings[a] for a, b in zip(levels, levels[1:])}, animate=True))

with st.container(key="card_orders"):
    card_head("Orders and real demand", "Units per week, last 2 years. Choose a product:")
    names = products.ProductGroup.str.capitalize().to_dict()
    product = st.pills("Product", list(names), default="CEM-1001", format_func=names.get, label_visibility="collapsed") or "CEM-1001"
    part = weekly_orders()
    part = part[part.Product == product].tail(2 * YEAR)
    figure = go.Figure()
    figure.add_scatter(x=part.WeekStart, y=part.Manufacturer, name="Manufacturer orders", line=dict(color=BLUE, width=2),
                       fill="tozeroy", fillcolor="rgba(26,111,240,.07)", hovertemplate="%{y:,.0f}")
    figure.add_scatter(x=part.WeekStart, y=part.Customer, name="Customer demand", line=dict(color=INK_2, width=2, dash="dot"), hovertemplate="%{y:,.0f}")
    style_fig(figure, 340).update_layout(hovermode="x unified")
    figure.update_yaxes(rangemode="tozero")
    st.plotly_chart(figure, width="stretch", config=PLOT_CONFIG, key="orders_chart")

# Last, because the first visit has to wait for the agents' libraries
status = stock_status()
to_order = status.risk.isin(["HIGH", "MEDIUM"]).sum()
show_key_figures(f"{to_order} of {len(status)}", f"{(status.risk == 'HIGH').sum()} run out before a normal order arrives")
stock_table.markdown(table(["Product", ">Stock", ">Safety stock", ">Runs out", "Status"], [
    [f"{names[r.product]}<small>{r.product}</small>", f"{r.stock:,.0f}", f"{r.safety_stock:,}",
     f"{r.first_shortage_date:%d %b %Y}" if pd.notna(r.first_shortage_date) else "not in 12 weeks", pill(*STATUS[r.risk])]
    for r in status.itertuples()]), unsafe_allow_html=True)
