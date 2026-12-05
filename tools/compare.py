"""
Traditional chain vs. our system on the client's five metrics (Person 4).

    order volatility  -> bullwhip ratio at the top of the chain (variance of orders / variance of demand)
    inventory costs   -> storage cost in EUR over the horizon
    stockouts         -> units customers did not get on time
    service level     -> share of customer demand delivered on time
    stability         -> order shocks: share of weeks where manufacturer orders jump or drop
                         by more than half an average week of demand

All numbers come from tools.simulation (the digital twin).
"""

from __future__ import annotations

import pandas as pd

from contracts.models import Scenario
from tools.simulation import kpis_from_trace, simulate_detail

SHOCK_SHARE = 0.5   # an order change bigger than half a week of average demand counts as a shock

METRICS = [
    # key, label, unit, better ("lower" / "higher")
    ("bullwhip_ratio", "Order volatility", "x bullwhip", "lower"),
    ("inventory_cost_eur", "Inventory cost", "EUR", "lower"),
    ("stockout_units", "Stockouts", "units missed", "lower"),
    ("service_level_pct", "Service level", "% on time", "higher"),
    ("order_shock_pct", "Stability", "% weeks with order shocks", "lower"),
]


def order_shocks(trace: pd.DataFrame) -> tuple[int, int]:
    """(weeks with an order shock, weeks compared) for one product."""
    orders = trace.ManufacturerOrders
    limit = SHOCK_SHARE * trace.CustomerDemand.mean()
    jumps = orders.diff().abs().iloc[1:]
    return int((jumps > limit).sum()), int(len(jumps))


def _summary(kpis, traces: dict) -> dict:
    shocks = [order_shocks(t) for t in traces.values()]
    return {
        "bullwhip_ratio": kpis.bullwhip_ratio,
        "inventory_cost_eur": kpis.inventory_cost_eur,
        "stockout_units": kpis.stockout_units,
        "service_level_pct": kpis.service_level_pct,
        "order_shock_pct": round(100 * sum(s for s, _ in shocks) / max(1, sum(n for _, n in shocks)), 1),
        "purchase_cost_eur": kpis.purchase_cost_eur,
        "avg_inventory_units": kpis.avg_inventory_units,
    }


def change_pct(base: float, ours: float) -> float | None:
    return None if not base else round((ours - base) / base * 100, 1)


def compare(scenario: Scenario) -> dict:
    """Both policies on one scenario.

    Returns {"base": {...}, "coord": {...}, "metrics": [rows for the 5 metrics], "products": DataFrame}
    """
    kb, tb = simulate_detail(scenario, policy="baseline")
    kc, tc = simulate_detail(scenario, policy="coordinated")
    base, coord = _summary(kb, tb), _summary(kc, tc)

    rows = []
    for key, label, unit, better in METRICS:
        b, c = base[key], coord[key]
        if key == "service_level_pct":
            delta, delta_unit = round(c - b, 1), "pts"
        else:
            delta, delta_unit = change_pct(b, c), "%"
        improved = (c > b) if better == "higher" else (c < b)
        rows.append({"key": key, "metric": label, "unit": unit, "traditional": b, "ours": c,
                     "change": delta, "change_unit": delta_unit, "improved": bool(improved) if b != c else None})

    per_product = []
    for p in tb:
        k_b, k_c = kpis_from_trace(tb[p]), kpis_from_trace(tc[p])
        s_b, s_c = order_shocks(tb[p]), order_shocks(tc[p])
        per_product.append({
            "Product": p,
            "Bullwhip (traditional)": round(k_b["bullwhip_ratio"], 1),
            "Bullwhip (ours)": round(k_c["bullwhip_ratio"], 1),
            "Missed units (traditional)": int(round(k_b["stockout_units"])),
            "Missed units (ours)": int(round(k_c["stockout_units"])),
            "Stock cost € (traditional)": round(k_b["inventory_cost_eur"]),
            "Stock cost € (ours)": round(k_c["inventory_cost_eur"]),
            "Order shocks (traditional)": s_b[0],
            "Order shocks (ours)": s_c[0],
        })
    return {"base": base, "coord": coord, "metrics": rows, "products": pd.DataFrame(per_product)}


def level_swings(scenario: Scenario, policy: str = "coordinated") -> dict:
    """Order swing per level (variance of its orders / variance of customer demand), averaged over the products.

    {"distributor": 1.44, "manufacturer": 2.49}  -- used by the 3D scene on Home (ui/scene3d.py)
    """
    _, traces = simulate_detail(scenario, policy=policy)
    out = {}
    for column, level in (("DistributorOrders", "distributor"), ("ManufacturerOrders", "manufacturer")):
        ratios = [t[column].var() / t.CustomerDemand.var() for t in traces.values() if t.CustomerDemand.var() > 0]
        out[level] = round(float(sum(ratios) / len(ratios)), 2)
    return out