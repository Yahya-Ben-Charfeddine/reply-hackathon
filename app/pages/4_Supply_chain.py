"""Supply chain: who supplies what, and what a late supplier puts at risk (network view)."""

import sys
from pathlib import Path

import streamlit as st

# Let this page import from the project root (graph/, tools/, ui/)
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.style import apply_style, card_head, html, kpi_row, page_header, pill, table  # noqa: E402

apply_style("Supply chain")  # must be the first Streamlit call

from contracts.models import Alert, Scenario  # noqa: E402
from graph.data import network_tables  # noqa: E402
from graph.tools import alternative_suppliers, graph_snapshot, impact_of_delay  # noqa: E402
from tools.supplier_risk import supplier_alerts  # noqa: E402
from ui import network  # noqa: E402


@st.cache_data(show_spinner=False)
def snapshot(late: str | None, delay: int) -> tuple[dict, dict | None]:
    return graph_snapshot(late, delay), (impact_of_delay(late, delay) if late else None)


@st.cache_data(show_spinner=False)
def backup_for(product: str, late: str) -> dict | None:
    """The quickest other supplier, or None."""
    offers = alternative_suppliers(product, exclude=late)
    return offers[0] if offers else None


@st.cache_data(show_spinner=False)
def todays_alerts() -> list[Alert]:
    return supplier_alerts()


tables = network_tables()
materials = tables["materials"]
supplier_names = tables["supplies"].drop_duplicates("Supplier").set_index("Supplier").SupplierName.to_dict()
unique = ~materials.ProductGroup.duplicated(keep=False)  # CEM-1001 -> Cement, as on the other pages
short_names = dict(zip(materials.Product, materials.ProductGroup.str.capitalize().where(unique, materials.Product)))

page_header("Monitor", "Supply chain", "Who supplies what, and what a late supplier puts at risk. "
            "Pick a supplier to see which products run out before its delivery arrives.",
            (f"{len(supplier_names)} suppliers", f"{len(materials)} products", "2 stock levels"))

# --- Which supplier is late? Today's alert is the starting point ----------------------------
alerts = todays_alerts()
start = alerts[0].scenario if alerts else None
with st.container(key="card_whatif"):
    left, right = st.columns([2.2, 1], gap="large")
    with left:
        late = st.pills("Which supplier is late?", ["none", *supplier_names],
                        default=start.delayed_supplier if start else "none",
                        format_func=lambda s: "Nobody" if s == "none" else f"{supplier_names[s]} ({s})", key="sc_late")
    with right:
        delay = st.slider("How many weeks late?", 1, 8, int(start.supplier_delay_weeks) if start else 4, key="sc_delay")
    if start:
        st.caption(f"Preset from today's alert: {supplier_names[start.delayed_supplier]} is getting slower.")
late = None if late in (None, "none") else late

snap, impact = snapshot(late, delay)
affected = impact["affected"] if impact else []
at_risk = [a for a in affected if a["ShortageRisk"] in ("HIGH", "MEDIUM")]
backups = {a["Product"]: backup_for(a["Product"], late) for a in at_risk}

# --- Key figures --------------------------------------------------------------------------------
if late:
    high = [a for a in affected if a["ShortageRisk"] == "HIGH"]
    ready = sum(1 for a in high if backups.get(a["Product"]))
    html(kpi_row([
        ("alert", "Run out before delivery", f"{len(high)} of {len(affected)}", f"products {supplier_names[late]} supplies"),
        ("box", "Units short", f"{sum(a['ExpectedShortageQuantity'] for a in affected):,}", "if nobody acts"),
        ("distributor", "Backup supplier ready", f"{ready} of {len(high)}", "products at risk with another supplier"),
        ("hub", "Delivery takes", f"{delay} weeks", "longer than planned"),
    ]))

# --- The network --------------------------------------------------------------------------------
st.markdown(network.CSS, unsafe_allow_html=True)
with st.container(key="card_network"):
    card_head("The network", "Hover a box or a line for details.")
    html('<div class="sc-scroll">' + network.network_svg(snap, impact, short_names,
         {p: b["Supplier"] for p, b in backups.items() if b}) + '</div>')
    html(network.legend(bool(late)))

# --- What the delay puts at risk ----------------------------------------------------------------
if late:
    with st.container(key="card_risk"):
        card_head(f"If {supplier_names[late]} is {delay} weeks late",
                  "Stock at the manufacturer against the time until the delayed delivery arrives.")
        rows = []
        for a in affected:
            text, tone = network.RISK[a["ShortageRisk"]]
            b = backups.get(a["Product"])
            backup = (f"{b['SupplierName']}<small>{b['LeadTimeWeeks']} wk · {b['PriceDeltaPct']:+.0f}% price · "
                      f"up to {b['WeeklyCapacityQuantity']:,}/wk</small>") if b else "<small>not needed</small>"
            rows.append([
                f"{short_names[a['Product']]}<small>{a['Product']}</small>",
                f"{a['StockQuantity']:,}",
                f"{a['WeeksOfCover']:.1f} wk",
                f"{a['LeadTimeWeeks'] + delay} wk",
                f"{a['ExpectedShortageQuantity']:,}" if a["ExpectedShortageQuantity"] else "–",
                network.short_date(a["ShortageStartWeek"]) or "–",
                pill(text, tone),
                backup,
            ])
        html(table(["Product", ">Stock", ">Stock lasts", ">Delivery in", ">Short", ">Runs out", "Status", "Backup supplier"], rows))

        main_products = sorted(a["Product"] for a in affected)
        if st.button("Ask the agents for a plan", type="primary", key="sc_ask"):
            st.session_state["alert"] = Alert(  # the Scenario page starts the agents with it
                reason=f"What if {supplier_names[late]} ({late}) is {delay} weeks late? "
                       f"{len(at_risk)} of {len(affected)} products it supplies would be at risk.",
                scenario=Scenario(name=f"{late} delay", products=main_products,
                                  delayed_supplier=late, supplier_delay_weeks=delay),
            )
            st.switch_page("pages/3_Scenario.py")