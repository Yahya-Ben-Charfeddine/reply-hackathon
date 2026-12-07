"""
Inventory logic (Person 4): safety stock and week-by-week stock projection.

tools/interfaces.py calls these; the signatures there stay fixed.

Main ideas
----------
safety stock = z * sqrt(LT * sd_d^2 + d^2 * sd_LT^2)
    z      how many "standard deviations" of protection (1.65 = 95 % service level)
    d      average weekly demand
    sd_d   how far demand typically misses a simple forecast (forecast error)
    LT     average lead time in weeks (planned + the delays seen in supplier_deliveries)
    sd_LT  how much that lead time varies

reorder point     = d * LT + safety stock       (order when stock + open orders fall below this)
order-up-to level = d * (LT + 1) + safety stock (order enough to get back up to this)
"""

from __future__ import annotations

import logging
from statistics import NormalDist

import numpy as np
import pandas as pd

from contracts.models import Action, ActionType, Scenario

FORECAST_WINDOW = 4    # weeks in the simple moving-average forecast used to measure forecast error
STATS_WEEKS = 52       # history used for demand statistics
EXPEDITE_WEEKS = 1     # an expedited order arrives after this many weeks


def _tables():
    from tools.interfaces import load_tables  # late import: interfaces imports this module
    return load_tables()


# ---------- master data ------------------------------------------------------------------

def product_params(product: str) -> dict:
    """Everything the inventory logic needs to know about one product."""
    t = _tables()
    p = t["products"].set_index("Product").loc[product]
    sup = t["suppliers"][t["suppliers"].Product == product]
    main = sup[sup.IsMainSupplier].iloc[0]
    alt = sup[~sup.IsMainSupplier]
    alt = alt.iloc[0] if len(alt) else None
    return {
        "product": product,
        "price": float(p.StandardPrice),
        "storage_cost": float(p.StorageCostPerUnitWeek),
        "lot": int(p.MinimumLotSizeQuantity),
        "overtime_cost": float(p.OvertimeCostPerUnit),
        "main_supplier": str(main.Supplier),
        "main_price": float(main.NetPriceAmount),
        "main_lt_weeks": int(round(main.PlannedDeliveryDurationInDays / 7)),
        "main_capacity": float(main.WeeklyCapacityQuantity),
        "alt_supplier": None if alt is None else str(alt.Supplier),
        "alt_price": None if alt is None else float(alt.NetPriceAmount),
        "alt_lt_weeks": None if alt is None else int(round(alt.PlannedDeliveryDurationInDays / 7)),
        "alt_capacity": None if alt is None else float(alt.WeeklyCapacityQuantity),
    }


def demand_history(product: str) -> pd.Series:
    """Weekly customer demand, indexed by WeekStart (Timestamp)."""
    d = _tables()["customer_demand"]
    d = d[d.Product == product].copy()
    d["WeekStart"] = pd.to_datetime(d.WeekStart)
    return d.set_index("WeekStart")["DemandQuantity"].astype(float).sort_index()


def demand_stats(product: str, last_weeks: int = STATS_WEEKS) -> dict:
    """Average weekly demand and the typical forecast error (sd_d)."""
    s = demand_history(product)
    forecast = s.rolling(FORECAST_WINDOW).mean().shift(1)   # what a simple planner expected
    error = (s - forecast).dropna().tail(last_weeks)
    return {"avg_weekly_demand": float(s.tail(last_weeks).mean()),
            "sd_forecast_error": float(error.std())}


def lead_time_stats(product: str) -> dict:
    """Planned lead time of the main supplier plus the delays actually seen."""
    pp = product_params(product)
    dl = _tables()["supplier_deliveries"]
    dl = dl[(dl.Product == product) & (dl.Supplier == pp["main_supplier"])
            & dl.ActualDeliveryWeek.notna()]
    actual_lt = pp["main_lt_weeks"] + dl.DelayWeeks.astype(float)
    return {
        "planned_lt_weeks": pp["main_lt_weeks"],
        "avg_lt_weeks": float(actual_lt.mean()) if len(actual_lt) else float(pp["main_lt_weeks"]),
        "sd_lt_weeks": float(actual_lt.std()) if len(actual_lt) > 1 else 0.0,
        "late_share": float((dl.DelayWeeks > 0).mean()) if len(dl) else 0.0,
        "deliveries_seen": int(len(dl)),
    }


# ---------- safety stock -----------------------------------------------------------------------

def safety_stock_details(product: str, service_level: float = 0.95) -> dict:
    """Safety stock with all its inputs, so an agent or the dashboard can explain it."""
    z = NormalDist().inv_cdf(service_level)
    ds, lt = demand_stats(product), lead_time_stats(product)
    d, sd_d = ds["avg_weekly_demand"], ds["sd_forecast_error"]
    L, sd_L = lt["avg_lt_weeks"], lt["sd_lt_weeks"]

    from_demand = L * sd_d ** 2           # risk from demand being different than expected
    from_lead_time = d ** 2 * sd_L ** 2   # risk from deliveries arriving late
    ss = z * np.sqrt(from_demand + from_lead_time)

    return {
        "SafetyStockQuantity": int(round(ss)),
        "ReorderPoint": int(round(d * L + ss)),
        "OrderUpToLevel": int(round(d * (L + 1) + ss)),
        "z": round(z, 2),
        "service_level": service_level,
        "avg_weekly_demand": round(d, 1),
        "sd_forecast_error": round(sd_d, 1),
        "avg_lead_time_weeks": round(L, 2),
        "sd_lead_time_weeks": round(sd_L, 2),
        "share_from_lead_time_risk": round(from_lead_time / (from_demand + from_lead_time), 2),
        "late_delivery_share": round(lt["late_share"], 2),
    }


# ---------- inventory projection ------------------------------------------------------------------

def monday(dates) -> pd.Series:
    """Monday of each date's week (the forecast and the projection count in weeks starting on Monday)."""
    return pd.to_datetime(pd.Series(dates)).dt.to_period("W-SUN").dt.start_time


def sap_requisitions(product: str) -> pd.DataFrame:
    """This product's purchase requisitions already in SAP (Approve button). Supplier "" = main supplier.
    If SAP can't be read: an empty table (the planning still works)."""
    try:
        from sap_mock.client import get_client
        prs = get_client().purchase_requisitions()
    except Exception as error:
        logging.warning("Could not read the purchase requisitions from SAP: %s", error)
        return pd.DataFrame(columns=["Material", "RequestedQuantity", "DeliveryDate", "Supplier"])
    prs = prs[prs.Material == product].copy()
    prs["Supplier"] = prs.Supplier.replace("", product_params(product)["main_supplier"])
    return prs


def already_requested(product: str, after: pd.Timestamp, scenario: Scenario | None = None) -> dict[pd.Timestamp, float]:
    """Requisitions already sent to SAP that arrive after `after`, as {Monday of the arrival week: units}.
    Counting them stops the agents ordering the same gap twice.
    If the scenario makes their supplier late, they arrive that much later too (same rule as the digital twin)."""
    prs = sap_requisitions(product)
    arrival = pd.to_datetime(prs.DeliveryDate.reset_index(drop=True))
    if scenario is not None and scenario.supplier_delay_weeks:
        late = scenario.delayed_supplier or product_params(product)["main_supplier"]
        is_late = (prs.Supplier == late).reset_index(drop=True)
        arrival = arrival + pd.to_timedelta(is_late * 7 * scenario.supplier_delay_weeks, unit="D")
    units = prs.RequestedQuantity.reset_index(drop=True).groupby(monday(arrival)).sum()
    return {pd.Timestamp(w): float(q) for w, q in units.items() if w > after}


def starting_position(product: str, level: str = "MANUFACTURER", scenario: Scenario | None = None) -> dict:
    """Stock at the end of the history, and orders still on the way:
    open purchase orders from the history plus the requisitions we already sent to SAP."""
    t = _tables()
    inv = t["inventory"]
    inv = inv[(inv.Product == product) & (inv.Level == level)]
    last = inv.sort_values("WeekStart").iloc[-1]
    last_week = pd.Timestamp(last.WeekStart)

    dl = t["supplier_deliveries"]
    dl = dl[dl.Product == product].copy()
    arrival = pd.to_datetime(dl.ActualDeliveryWeek).fillna(
        pd.to_datetime(dl.PlannedDeliveryWeek) + pd.to_timedelta(dl.DelayWeeks * 7, unit="D"))
    open_po = dl[arrival > last_week].assign(Arrival=arrival[arrival > last_week])
    incoming = {pd.Timestamp(k): float(v) for k, v in open_po.groupby("Arrival")["OrderQuantity"].sum().items()}
    in_sap = already_requested(product, last_week, scenario)
    for week, units in in_sap.items():
        incoming[week] = incoming.get(week, 0.0) + units
    return {"last_week": last_week,
            "stock": float(last.StockQuantity) - float(last.BacklogQuantity),
            "incoming": incoming,
            "already_in_sap": in_sap}


def action_arrival(action: Action, pp: dict) -> tuple[pd.Timestamp, float] | None:
    """When (and how much) an action adds to stock. HOLD adds nothing.

    The action's `week` is the week the decision is carried out:
      PURCHASE         ordered that week, arrives after the main supplier's lead time
      SWITCH_SUPPLIER  ordered that week, arrives after the alternative supplier's lead time
      EXPEDITE         ordered that week, arrives after EXPEDITE_WEEKS
      PRODUCE_OVERTIME / PREBUILD  produced that week, in stock the same week
    """
    week = pd.Timestamp(action.week)
    lead = {
        ActionType.PURCHASE: pp["main_lt_weeks"],
        ActionType.SWITCH_SUPPLIER: pp["alt_lt_weeks"] or pp["main_lt_weeks"],
        ActionType.EXPEDITE: EXPEDITE_WEEKS,
        ActionType.PRODUCE_OVERTIME: 0,
        ActionType.PREBUILD: 0,
    }.get(action.type)
    if lead is None or action.quantity <= 0:
        return None
    return week + pd.Timedelta(weeks=lead), float(action.quantity)


def project_inventory_table(product: str, forecast_df: pd.DataFrame,
                            actions: list[Action] | None = None, scenario: Scenario | None = None) -> pd.DataFrame:
    """Manufacturer stock week by week: start stock + arrivals - forecast demand.

    Columns: WeekStart, Product, ProjectedStock, ShortageQuantity
    ShortageQuantity = demand of that week that cannot be served (stock never goes below 0).
    """
    pp = product_params(product)
    start = starting_position(product, scenario=scenario)  # scenario: a late supplier delays our SAP orders too
    arrivals = dict(start["incoming"])
    for a in actions or []:
        if a.product != product:
            continue
        hit = action_arrival(a, pp)
        if hit:
            arrivals[hit[0]] = arrivals.get(hit[0], 0.0) + hit[1]

    f = forecast_df.copy()
    f["WeekStart"] = pd.to_datetime(f["WeekStart"])
    stock = start["stock"]
    rows = []
    for _, r in f.sort_values("WeekStart").iterrows():
        stock += arrivals.get(r.WeekStart, 0.0)
        need = float(r.ForecastQuantity)
        shortage = max(0.0, need - stock)
        stock = max(0.0, stock - need)
        rows.append({"WeekStart": r.WeekStart.date(), "Product": product,
                     "ProjectedStock": int(round(stock)), "ShortageQuantity": int(round(shortage))})
    return pd.DataFrame(rows, columns=["WeekStart", "Product", "ProjectedStock", "ShortageQuantity"])