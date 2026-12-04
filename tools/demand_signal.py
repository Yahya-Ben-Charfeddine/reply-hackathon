"""P2 (Jamil) - demand signal check: is this week's demand a real change, a promotion,
a one-off spike, or just orders being amplified up the chain?

Pure math, no AI. Only looks at what was known in the week `as_of` (no peeking into the future).

For one product and one week t = as_of:
  expected   the forecast made BEFORE the recent weeks (tools.forecast, calibrated 80 % band),
             for the last RECENT_WEEKS weeks
  above      actual customer demand > upper bound of the band
  run        how many weeks in a row, ending at t, demand was above the band
  ratio      distributor orders / customer demand over the last ORDER_WINDOW weeks

Signal (first rule that matches):
  REAL_DEMAND          above the band RUN_FOR_REAL+ weeks in a row, none of the last RUN_FOR_REAL
                       a promotion week                                    -> alert
  PROMOTION            above the band at t, and t is a promotion week     -> expected, temporary
  WATCH                above the band at t only (one-off spike)            -> wait one more week
  ORDER_AMPLIFICATION  demand inside the band, but distributors order AMPLIFICATION_RATIO x demand
                       -> the bullwhip, not real demand: do not follow these orders
  DEMAND_DROP          below the band RUN_FOR_REAL+ weeks in a row         -> information only
  NORMAL               otherwise

    demand_signal(product, as_of)   -> dict, for the Demand agent and the dashboard
    demand_signals(as_of)           -> one dict per product, REAL_DEMAND first
    demand_alerts(as_of)            -> list[Alert] for REAL_DEMAND, ready for agents.trigger.run()

Any demand series can be checked (e.g. simulated weeks in live mode): pass `demand`
(and optionally `promotions` / `orders`) as Series indexed by week (Monday).
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from contracts.models import Alert, Scenario
from tools.forecast import forecast_table, history

RECENT_WEEKS = 3            # weeks compared with the forecast
RUN_FOR_REAL = 2            # weeks in a row above the band = real change, not noise
ORDER_WINDOW = 4            # weeks used for the order / demand ratio
AMPLIFICATION_RATIO = 1.5   # distributors order 1.5x demand over 4 weeks (top 5 % in the history)
ALERT_WEEKS = 12            # how long the alert scenario assumes the change lasts
UPLIFT_LIMITS = (5, 100)    # % uplift written into the alert scenario

ORDER = {"REAL_DEMAND": 0, "ORDER_AMPLIFICATION": 1, "WATCH": 2, "PROMOTION": 3, "DEMAND_DROP": 4, "NORMAL": 5}


# ---------- inputs ----------
def _monday(d: date | str | pd.Timestamp) -> pd.Timestamp:
    t = pd.Timestamp(d)
    return (t - pd.Timedelta(days=t.weekday())).normalize()


def _orders(product: str) -> pd.Series:
    from tools.interfaces import load_tables
    o = load_tables()["orders"]
    o = o[(o.Product == product) & (o.Level == "DISTRIBUTOR")]
    return o.assign(WeekStart=pd.to_datetime(o.WeekStart)).set_index("WeekStart").OrderQuantity.astype(float)


def _run_length(flags: list[bool]) -> int:
    """Weeks in a row that are True, counted back from the last one."""
    n = 0
    for f in reversed(flags):
        if not f:
            break
        n += 1
    return n


# ---------- one product ----------
def demand_signal(product: str, as_of: date | str | None = None, *,
                  demand: pd.Series | None = None, promotions: pd.Series | None = None,
                  orders: pd.Series | None = None) -> dict:
    """Signal for one product in the week `as_of` (default: last week with data)."""
    h = history(product)
    y_all = (demand if demand is not None else h["demand"]).copy()
    promo_all = promotions if promotions is not None else h["is_promotion"]
    orders_all = orders if orders is not None else _orders(product)
    y_all.index = pd.to_datetime(y_all.index)

    t = _monday(as_of) if as_of is not None else y_all.index.max()
    weeks = pd.date_range(t - pd.Timedelta(weeks=RECENT_WEEKS - 1), t, freq="W-MON")
    y = y_all.reindex(weeks)
    if y.isna().any():
        raise ValueError(f"{product}: no demand for all of {weeks[0].date()}..{t.date()}")

    # forecast made just before the recent weeks: trained on data before weeks[0] only
    fc = forecast_table(product, RECENT_WEEKS, start_week=weeks[0].date())
    fc.index = weeks
    above = list(y > fc.Upper)
    below = list(y < fc.Lower)
    promo = [bool(promo_all.get(w, False)) for w in weeks]
    run_up, run_down = _run_length(above), _run_length(below)

    ow = pd.date_range(t - pd.Timedelta(weeks=ORDER_WINDOW - 1), t, freq="W-MON")
    o, yo = orders_all.reindex(ow), y_all.reindex(ow)
    ratio = float(o.sum() / yo.sum()) if o.notna().all() and yo.notna().all() and yo.sum() > 0 else None

    run_weeks = weeks[len(weeks) - run_up:] if run_up else weeks[-1:]
    excess = float(y[run_weeks].sum() / fc.ForecastQuantity[run_weeks].sum() - 1) \
        if fc.ForecastQuantity[run_weeks].sum() > 0 else 0.0
    last_excess = float(y.iloc[-1] / fc.ForecastQuantity.iloc[-1] - 1) if fc.ForecastQuantity.iloc[-1] > 0 else 0.0

    if run_up >= RUN_FOR_REAL and not any(promo[-RUN_FOR_REAL:]):
        signal = "REAL_DEMAND"
        reason = (f"demand above the forecast range {run_up} weeks in a row, "
                  f"{excess:+.0%} vs forecast, without a promotion: a real increase")
    elif run_up >= RUN_FOR_REAL:
        signal = "PROMOTION"
        reason = (f"demand above the forecast range {run_up} weeks in a row, but with a promotion: "
                  f"{excess:+.0%} vs forecast, expected and temporary")
    elif above[-1] and promo[-1]:
        signal = "PROMOTION"
        reason = f"demand {last_excess:+.0%} vs forecast in a promotion week: expected and temporary"
    elif above[-1]:
        signal = "WATCH"
        reason = f"one week {last_excess:+.0%} above the forecast range: wait one more week before acting"
    elif ratio is not None and ratio >= AMPLIFICATION_RATIO:
        signal = "ORDER_AMPLIFICATION"
        reason = (f"customer demand is normal, but distributors ordered {ratio:.1f}x demand over the last "
                  f"{ORDER_WINDOW} weeks: bullwhip, do not follow these orders")
    elif run_down >= RUN_FOR_REAL:
        signal = "DEMAND_DROP"
        excess = float(y[weeks[-run_down:]].sum() / fc.ForecastQuantity[weeks[-run_down:]].sum() - 1)
        reason = f"demand below the forecast range {run_down} weeks in a row ({excess:+.0%} vs forecast)"
    else:
        signal = "NORMAL"
        reason = "demand inside the forecast range"

    return {
        "Product": product, "AsOf": t.date().isoformat(), "Signal": signal, "Reason": reason,
        "ActualDemand": int(y.iloc[-1]), "Forecast": int(fc.ForecastQuantity.iloc[-1]),
        "Lower": int(fc.Lower.iloc[-1]), "Upper": int(fc.Upper.iloc[-1]),
        "WeeksAboveRange": run_up, "WeeksBelowRange": run_down,
        "ExcessPct": round((excess if signal in ("REAL_DEMAND", "DEMAND_DROP") else last_excess) * 100, 1),
        "IsPromotion": promo[-1],
        "OrderToDemandRatio": None if ratio is None else round(ratio, 2),
        "Alert": signal == "REAL_DEMAND",
    }


# ---------- all products ----------
def demand_signals(as_of: date | str | None = None, products: list[str] | None = None) -> list[dict]:
    """One signal per product, REAL_DEMAND first."""
    from tools.interfaces import load_tables
    products = products or list(load_tables()["products"].Product)
    rows = [demand_signal(p, as_of) for p in products]
    return sorted(rows, key=lambda r: (ORDER[r["Signal"]], -abs(r["ExcessPct"])))


def demand_alerts(as_of: date | str | None = None, products: list[str] | None = None) -> list[Alert]:
    """An Alert for every product with REAL_DEMAND. The scenario: demand stays at the observed
    excess (between 5 % and 100 %) for the next 12 weeks."""
    alerts = []
    for r in demand_signals(as_of, products):
        if not r["Alert"]:
            continue
        uplift = float(min(max(round(r["ExcessPct"]), UPLIFT_LIMITS[0]), UPLIFT_LIMITS[1]))
        alerts.append(Alert(
            reason=f"{r['Product']}: {r['Reason']}",
            scenario=Scenario(name=f"{r['Product']} demand rise", products=[r["Product"]],
                              demand_uplift_pct=uplift, uplift_weeks=ALERT_WEEKS),
        ))
    return alerts


if __name__ == "__main__":
    pd.set_option("display.width", 160)
    print(pd.DataFrame(demand_signals()).drop(columns="Reason").to_string(index=False))
    for r in demand_signals():
        print(f"{r['Product']:9} {r['Signal']:20} {r['Reason']}")
