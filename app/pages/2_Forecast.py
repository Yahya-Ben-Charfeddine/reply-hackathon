"""Forecast: demand per product with an honest 80 % range, checked against the past (Person 2, Jamil).

Every number comes from the tools:
    tools.forecast        forecast_table(), flag_products(), model_choice()   (Prophet / naive, calibrated band)
    tools.demand_signal   demand_signals()   what last week really was (real demand, promotion, spike, bullwhip)
    tools.backtest        run_product()      the forecast made 26 weeks ago vs what really happened
"""

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Let this page import from the project root (data/, tools/, ui/)
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.style import (  # noqa: E402
    BLUE, INK, INK_2, PLOT_CONFIG, TOKENS, apply_style, card_head, html, kpi_row, loading, page_header, pill,
    style_fig, table,
)

apply_style("Forecast")  # must be the first Streamlit call

from tools.backtest import run_product  # noqa: E402
from tools.demand_signal import demand_signals  # noqa: E402
from tools.forecast import flag_products, forecast_table, history, model_choice, widen  # noqa: E402
from tools.interfaces import load_tables  # noqa: E402

HISTORY_WEEKS = 52       # actual demand shown before the forecast
BACKTEST_WEEKS = 26
BAND = "rgba(26,111,240,0.14)"

SIGNALS = {  # signal -> (label, pill tone)
    "NORMAL": ("Normal", "ok"),
    "WATCH": ("One-week spike", "warn"),
    "PROMOTION": ("Promotion", "grey"),
    "ORDER_AMPLIFICATION": ("Bullwhip in orders", "warn"),
    "REAL_DEMAND": ("Real increase", "bad"),
    "DEMAND_DROP": ("Demand drop", "grey"),
}
MODEL_NAMES = {"naive": "Same week last year", "prophet_additive": "Prophet",
               "prophet_multiplicative": "Prophet (seasonal ×)"}

products_table = load_tables()["products"].set_index("Product")
NAMES = products_table.ProductGroup.str.capitalize().to_dict()
PRODUCTS = list(products_table.index)


# ---------- data (cached: Prophet fits once per choice) -------------------------------------------
@st.cache_data(show_spinner=False)
def overview() -> pd.DataFrame:
    """One row per product: flags for the next 12 weeks + last week's signal + backtest error."""
    flags = flag_products(12).set_index("Product")
    signals = pd.DataFrame(demand_signals()).set_index("Product")
    choice = model_choice()
    out = flags.join(signals[["Signal", "Reason", "AsOf", "ActualDemand", "Forecast"]])
    out["WAPE"] = [choice.get(p, {}).get("wape") for p in out.index]
    out["Coverage"] = [choice.get(p, {}).get("coverage_calibrated") for p in out.index]
    return out.loc[PRODUCTS]


@st.cache_data(show_spinner=False)
def future(product: str, weeks: int, uplift: float) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """(scenario forecast, base forecast, model)."""
    scen = forecast_table(product, weeks, uplift_pct=uplift)
    base = forecast_table(product, weeks)
    return scen, base, scen.attrs["model"]


@st.cache_data(show_spinner=False)
def past(product: str) -> tuple[pd.Series, pd.Series]:
    """Actual demand of the last HISTORY_WEEKS weeks, and promotion flags."""
    h = history(product).tail(HISTORY_WEEKS)
    return h["demand"], h["is_promotion"]


@st.cache_data(show_spinner=False)
def backtest(product: str) -> tuple[pd.DataFrame, dict]:
    """Forecast made BACKTEST_WEEKS weeks ago with the chosen model and calibrated band, vs the actual weeks."""
    choice = model_choice().get(product, {"model": "prophet_additive", "band_scale": 1.0})
    w = run_product(product, holdout=BACKTEST_WEEKS, origins=1, models=(choice["model"],))
    cal = widen(w.rename(columns={"Forecast": "yhat", "Lower": "yhat_lower", "Upper": "yhat_upper"}),
                choice.get("band_scale", 1.0))
    w = w.assign(Lower=cal.yhat_lower.clip(lower=0), Upper=cal.yhat_upper)
    return w, choice


def pct(v, digits: int = 0, sign: bool = False) -> str:
    if v is None or pd.isna(v):
        return "–"
    return f"{v:+.{digits}f}%" if sign else f"{v:.{digits}f}%"


# ---------- header ------------------------------------------------------------------------------
with loading("Reading the demand signals"):
    ov = overview()
weighted_wape = (ov.WAPE * ov.ForecastTotal).sum() / ov.ForecastTotal.sum() * 100
last_week = pd.Timestamp(ov.AsOf.iloc[0])

page_header("Monitor", "Demand forecast",
            "What customers will buy in the next weeks, with an honest 80 % range, checked against the past.",
            (f"Week of {last_week:%d %b %Y}", f"{len(PRODUCTS)} products", f"Error {weighted_wape:.0f}% of volume"))

# ---------- card 1: all products, this week -------------------------------------------------------
rising = ov.index[ov.Increasing].tolist()
uncertain = ov.index[ov.Uncertain].tolist()
alerts = ov.index[ov.Signal == "REAL_DEMAND"].tolist()

with st.container(key="card_signals"):
    card_head("Demand check, all products",
              f"Last week ({last_week:%d %b}) compared with what the forecast expected, and the next 12 weeks "
              f"compared with the same weeks last year.")
    rows = []
    for p, r in ov.iterrows():
        label, tone = SIGNALS.get(r.Signal, (r.Signal, "grey"))
        growth = pct(r.GrowthPct, 0, sign=True)
        if r.Increasing:
            growth = f"<b>{growth}</b> {pill('rising', 'warn')}"
        unc = f"±{r.UncertaintyPct:.0f}%"
        if r.Uncertain:
            unc = f"<b>{unc}</b> {pill('uncertain', 'warn')}"
        rows.append([
            f"{NAMES[p]}<small>{p}</small>",
            pill(label, tone) + ("" if r.Signal == "NORMAL" else f"<small>{r.Reason}</small>"),
            f"{r.ActualDemand:,} <small>expected {r.Forecast:,}</small>",
            growth,
            unc,
            f"{pct(100 * r.WAPE, 0)}<small>{MODEL_NAMES.get(r.Model, r.Model)}</small>",
        ])
    html(table(["Product", "Last week", ">Units last week", ">Next 12 weeks vs last year", ">80% range",
                ">Forecast error"], rows))
    notes = []
    if alerts:
        notes.append(f"<b>Real demand increase</b> for {', '.join(alerts)}: this starts the agents.")
    if rising:
        notes.append(f"<b>Rising</b>: {', '.join(NAMES[p] for p in rising)}.")
    if uncertain:
        notes.append(f"<b>Most uncertain</b>: {', '.join(NAMES[p] for p in uncertain)} (wider range than the rest).")
    if not alerts:
        notes.append("No real demand change this week: spikes and promotions are not followed blindly.")
    html('<div class="lead" style="margin-top:12px">' + " ".join(notes) + "</div>")

# ---------- controls --------------------------------------------------------------------------------
c1, c2, c3 = st.columns([2, 1, 1])
product = c1.selectbox("Product", PRODUCTS, format_func=lambda p: f"{NAMES[p]} · {p}",
                       index=PRODUCTS.index(rising[0]) if rising else 0)
weeks = c2.slider("Weeks ahead", 4, 26, 12)
uplift = c3.slider("Scenario: demand change (%)", -30, 60, 0, step=5)

with loading("Forecasting", once=False):
    scen, base, model = future(product, weeks, float(uplift))
    actual, promo = past(product)

r = ov.loc[product]
total, base_total = int(scen.ForecastQuantity.sum()), int(base.ForecastQuantity.sum())
last_year = history(product)["demand"].reindex(pd.to_datetime(scen.WeekStart) - pd.Timedelta(weeks=52))
ly_total = float(last_year.sum()) if last_year.notna().all() else None
normal_week = float(history(product)["demand"].tail(52).mean())          # same yardstick as the table above
half = float(((scen.Upper - scen.Lower) / 2).mean()) / max(normal_week, 1.0) * 100

html(kpi_row([
    ("trend", f"Forecast, next {weeks} weeks", f"{total:,}",
     f"units{f' · incl. {uplift:+d}% scenario' if uplift else ''}"),
    ("bars", "Vs same weeks last year", pct((total / ly_total - 1) * 100 if ly_total else None, 0, sign=True),
     f"last year: {ly_total:,.0f} units" if ly_total else "not enough history"),
    ("wave", "80% range", f"±{half:.0f}%", "of a normal week · true demand falls inside 8 times out of 10"),
    ("check", "Forecast error (backtest)", pct(100 * r.WAPE, 0) if pd.notna(r.WAPE) else "–",
     f"{MODEL_NAMES.get(model, model)}, last 26 weeks"),
]))

# ---------- card 2: the forecast chart ------------------------------------------------------------
with st.container(key="card_forecast"):
    card_head(f"{NAMES[product]} ({product}): last year and the next {weeks} weeks",
              "Black: what customers bought. Blue: the forecast. Shaded: the 80 % range. "
              + ("Dotted: the forecast without the scenario." if uplift else ""))
    x = pd.to_datetime(scen.WeekStart)
    fig = go.Figure()
    fig.add_scatter(x=list(x) + list(x[::-1]), y=list(scen.Upper) + list(scen.Lower[::-1]), fill="toself",
                    fillcolor=BAND, line=dict(width=0), hoverinfo="skip", name="80% range")
    fig.add_scatter(x=actual.index, y=actual.values, name="Actual demand", mode="lines",
                    line=dict(color=INK, width=1.8),
                    hovertemplate="%{x|%d %b %Y}<br>Actual: %{y:,.0f}<extra></extra>")
    p_weeks = promo[promo > 0].index
    if len(p_weeks):
        fig.add_scatter(x=p_weeks, y=actual[p_weeks], name="Promotion week", mode="markers",
                        marker=dict(color=TOKENS["warn"], size=9, line=dict(color="#ffffff", width=1.5)),
                        hovertemplate="%{x|%d %b %Y}<br>Promotion: %{y:,.0f}<extra></extra>")
    # join the forecast to the last actual week, so the two lines connect
    fx = [actual.index[-1]] + list(x)
    fig.add_scatter(x=fx, y=[actual.iloc[-1]] + list(scen.ForecastQuantity), name="Forecast", mode="lines",
                    line=dict(color=BLUE, width=2.6),
                    customdata=[[None, None]] + scen[["Lower", "Upper"]].values.tolist(),
                    hovertemplate="%{x|%d %b %Y}<br>Forecast: %{y:,.0f}<br>"
                                  "Range: %{customdata[0]:,.0f} – %{customdata[1]:,.0f}<extra></extra>")
    if uplift:
        fig.add_scatter(x=fx, y=[actual.iloc[-1]] + list(base.ForecastQuantity), name="Without scenario",
                        mode="lines", line=dict(color=INK_2, width=1.6, dash="dot"),
                        hovertemplate="%{x|%d %b %Y}<br>Without scenario: %{y:,.0f}<extra></extra>")
    fig.add_vline(x=actual.index[-1], line_dash="dot", line_color=INK_2, line_width=1)
    fig.add_annotation(x=actual.index[-1], y=1.02, yref="paper", text="today", showarrow=False,
                       font=dict(color=INK_2, size=12), xanchor="left", xshift=4)
    style_fig(fig, 420)
    fig.update_yaxes(title="Units per week", rangemode="tozero")
    st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG, key="forecast_chart")

# ---------- card 3: proof - the forecast against the past ----------------------------------------
with loading("Checking the forecast against the past", once=False):
    bt, choice = backtest(product)
inside = ((bt.Actual >= bt.Lower) & (bt.Actual <= bt.Upper)).mean() * 100
made_on = pd.Timestamp(bt.WeekStart.iloc[0]) - pd.Timedelta(weeks=1)

with st.container(key="card_backtest"):
    card_head("Would we have been right? The forecast against the past",
              f"Forecast made on {made_on:%d %b %Y}, without seeing the {BACKTEST_WEEKS} weeks after. "
              f"Off by {100 * choice.get('wape', 0):.0f}% of volume; the 80 % range held in {inside:.0f}% of the weeks.")
    bx = pd.to_datetime(bt.WeekStart)
    fig2 = go.Figure()
    fig2.add_scatter(x=list(bx) + list(bx[::-1]), y=list(bt.Upper) + list(bt.Lower[::-1]), fill="toself",
                     fillcolor=BAND, line=dict(width=0), hoverinfo="skip", name="80% range")
    fig2.add_scatter(x=bx, y=bt.Forecast, name="Forecast (made in advance)", mode="lines",
                     line=dict(color=BLUE, width=2.4),
                     hovertemplate="%{x|%d %b %Y}<br>Forecast: %{y:,.0f}<extra></extra>")
    fig2.add_scatter(x=bx, y=bt.Actual, name="What really happened", mode="lines+markers",
                     line=dict(color=INK, width=1.6), marker=dict(size=5),
                     hovertemplate="%{x|%d %b %Y}<br>Actual: %{y:,.0f}<extra></extra>")
    style_fig(fig2, 340)
    fig2.update_yaxes(title="Units per week", rangemode="tozero")
    st.plotly_chart(fig2, width="stretch", config=PLOT_CONFIG, key="backtest_chart")

# ---------- how it works ------------------------------------------------------------------------------
with st.expander("How the forecast works"):
    st.markdown(
        "- **Model:** Prophet learns the trend, the construction season and the effect of holidays and promotions. "
        "For each product, a backtest picks Prophet or a simple *same week last year* forecast, whichever was "
        "closer to reality over the last 26 weeks (3 starting points).\n"
        "- **80 % range:** Prophet's own range was too narrow (it held in only 54–83 % of the weeks). "
        "It is widened per product until it really holds 8 times out of 10, so safety stocks are not too small.\n"
        "- **Demand check:** every week the actual demand is compared with the forecast made before. "
        "Two weeks in a row above the range without a promotion is a *real increase* and starts the agents. "
        "One week only, or a promotion week, is not followed. When customer demand is normal but distributors "
        "order 1.5× more over four weeks, that is the *bullwhip*: our system does not pass it on.\n"
        "- **Forecast error** = sum of |actual − forecast| ÷ sum of actual (% of volume)."
    )
