"""
The digital twin (Person 4): replays the supply chain week by week, under two policies.

    CUSTOMER  --demand-->  DISTRIBUTOR  --orders-->  MANUFACTURER  --orders-->  SUPPLIER

policy = "baseline"     the old way, the same naive logic as scripts/generate_data.py:
                        every level forecasts from the orders it receives (last 4 weeks),
                        orders up to a target, and panics (x 1.25) when it is in backlog.
policy = "coordinated"  our approach: every level plans on the SAME real customer demand,
                        closes only part of the gap each week (order smoothing), never panics,
                        and knows about a supplier delay as soon as it is announced.

simulate_series() takes ANY weekly customer demand series (ours, Kaggle, a customer's),
so the twin is not tied to one dataset. simulate() in tools/interfaces.py builds the
demand from a Scenario and calls it for each product.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

from contracts.models import Action, ActionType, Kpis, Scenario
from tools.inventory import EXPEDITE_WEEKS, demand_history, product_params

DIST_LEAD_WEEKS = 2       # manufacturer -> distributor shipping time (as in generate_data.py)
Z = 1.65                  # 95 % service level
PANIC = 1.25              # baseline: extra ordering when in backlog (as in generate_data.py)
SMOOTHING = 0.3           # coordinated: share of the stock gap closed each week
Z_UPSTREAM = 1.65         # coordinated: manufacturer's safety factor (the distributor already holds a buffer)
WARMUP_WEEKS = 8          # real history replayed first, so forecasts have something to start from
DEFAULT_HORIZON = 26      # weeks simulated when the scenario does not say otherwise
DELAY_WINDOW = 13         # a supplier delay hits orders placed in the first 13 weeks (one quarter)


def _round_up(qty: float, lot: int) -> int:
    return 0 if qty <= 0 else int(math.ceil(qty / lot) * lot)


def _round_nearest(qty: float, lot: int) -> int:
    """Coordinated ordering rounds to the nearest lot: rounding up every week would pile up stock."""
    return 0 if qty <= 0 else int(round(qty / lot) * lot)


# ---------- scenario -> weekly demand --------------------------------------------------------------

def scenario_demand(product: str, scenario: Scenario, horizon: int = DEFAULT_HORIZON) -> pd.Series:
    """Future demand = same week last year x yearly trend, with the scenario's uplift on top."""
    hist = demand_history(product)
    last = hist.index[-1]
    start = pd.Timestamp(scenario.start_week) if scenario.start_week else last + pd.Timedelta(weeks=1)
    weeks = [start + pd.Timedelta(weeks=i) for i in range(horizon)]
    prev_year, this_year = hist.iloc[-104:-52].mean(), hist.iloc[-52:].mean()
    trend = this_year / prev_year if prev_year > 0 else 1.0

    values = []
    for i, w in enumerate(weeks):
        ly = w - pd.Timedelta(weeks=52)
        base = hist.get(ly)
        if base is None:  # week not in history: nearest earlier week
            base = hist[hist.index <= ly].iloc[-1] if (hist.index <= ly).any() else hist.iloc[-1]
        q = float(base) * trend
        uplift_on = scenario.uplift_weeks == 0 or i < scenario.uplift_weeks
        if scenario.demand_uplift_pct and uplift_on:
            q *= 1 + scenario.demand_uplift_pct / 100
        values.append(max(0.0, q))
    return pd.Series(values, index=pd.DatetimeIndex(weeks), name=product)


def seasonal_expectation(product: str, weeks) -> list[float]:
    """What a shared forecast expects for each week: same week last year x yearly trend.
    It knows the season, but NOT the scenario's uplift: that has to be seen in real demand."""
    hist = demand_history(product)
    prev_year, this_year = hist.iloc[-104:-52].mean(), hist.iloc[-52:].mean()
    trend = this_year / prev_year if prev_year > 0 else 1.0
    out = []
    for w in weeks:
        ly = pd.Timestamp(w) - pd.Timedelta(weeks=52)
        base = hist.get(ly)
        if base is None:
            base = hist[hist.index <= ly].iloc[-1] if (hist.index <= ly).any() else hist.iloc[-1]
        out.append(float(base) * trend)
    return out


# ---------- the chain, week by week ---------------------------------------------------------------------

def simulate_series(demand, product: str, policy: str = "baseline", *,
                    warmup=None, delay_weeks: int = 0, alt_delay_weeks: int = 0,
                    actions: list[Action] | None = None,
                    start_week=None, expected=None, ordered: dict[int, float] | None = None) -> pd.DataFrame:
    """Replay the chain on ANY weekly demand series. Returns one row per simulated week.

    demand       list / Series of weekly customer demand (the weeks that are scored)
    warmup       real demand before that (not scored); default: last WARMUP_WEEKS of history
    delay_weeks  extra weeks the main supplier needs for orders placed in the first DELAY_WINDOW weeks
    alt_delay_weeks  the same for the alternative supplier (when that one is the late supplier)
    actions      plan actions (from agents); their `week` is matched against start_week
    expected     optional shared seasonal forecast for warmup + demand weeks (+ a few weeks after).
                 Coordinated mode then scales it by how real demand compares to it lately.
                 Without it, coordinated mode uses the 4-week average, like baseline.
    ordered      orders already placed in SAP, {scored week index: units arriving}. Both policies see them
                 on the way, so neither orders the same units again.
    """
    if policy not in ("baseline", "coordinated"):
        raise ValueError(f"unknown policy {policy!r}")
    pp = product_params(product)
    lot, lt = pp["lot"], pp["main_lt_weeks"]
    demand = [float(x) for x in demand]
    if warmup is None:
        warmup = demand_history(product).tail(WARMUP_WEEKS).tolist()
    warmup = [float(x) for x in warmup]
    series = warmup + demand
    n_warm = len(warmup)
    avg = float(np.mean(series[: max(4, n_warm)]))

    # extra supply from the plan's actions, by simulated week index (0 = first scored week)
    start = pd.Timestamp(start_week) if start_week is not None else None
    action_supply: dict[int, float] = {}
    action_cost = 0.0
    for a in actions or []:
        if a.product != product or start is None or a.type == ActionType.HOLD or a.quantity <= 0:
            continue
        t0 = n_warm + int(round((pd.Timestamp(a.week) - start).days / 7))
        in_delay = 0 <= t0 - n_warm < DELAY_WINDOW
        if a.type == ActionType.PURCHASE:
            arrive = t0 + lt + (delay_weeks if in_delay else 0)
            price = pp["main_price"]
        elif a.type == ActionType.SWITCH_SUPPLIER:
            arrive = t0 + (pp["alt_lt_weeks"] or lt) + (alt_delay_weeks if in_delay else 0)
            price = pp["alt_price"] or pp["main_price"]
        elif a.type == ActionType.EXPEDITE:
            arrive, price = t0 + EXPEDITE_WEEKS, pp["main_price"] * 1.15
        else:  # PRODUCE_OVERTIME, PREBUILD: in stock the same week, costs the material and the extra work
            arrive, price = t0, pp["main_price"] + pp["overtime_cost"]
        action_supply[arrive] = action_supply.get(arrive, 0.0) + a.quantity
        own_plant = a.type in (ActionType.PRODUCE_OVERTIME, ActionType.PREBUILD)
        # own production is always priced here, so no agent can forget the material
        action_cost += a.cost_eur if a.cost_eur and not own_plant else a.quantity * price

    # same starting state for both policies: a calm chain, stock for the lead times
    dist_stock, dist_backlog = avg * 3.0, 0.0
    dist_pipeline = [avg] * DIST_LEAD_WEEKS
    mfg_stock, mfg_backlog = avg * (lt + 1), 0.0
    mfg_pipeline: dict[int, float] = {}
    for k in range(lt):  # orders already on the way from the supplier
        due = k + (delay_weeks if delay_weeks else 0)
        mfg_pipeline[due] = mfg_pipeline.get(due, 0.0) + avg
    dist_orders_hist: list[float] = []
    rows = []
    exp_list = [float(x) for x in expected] if expected is not None else None

    def _exp(i: int) -> float:
        return exp_list[min(i, len(exp_list) - 1)]

    for t, d in enumerate(series):
        scored = t >= n_warm
        week_in_scenario = t - n_warm
        delayed_now = delay_weeks > 0 and 0 <= week_in_scenario < DELAY_WINDOW
        if t == n_warm:  # today: orders already in SAP are on the way (the replayed past didn't know them)
            for i, units in (ordered or {}).items():
                mfg_pipeline[n_warm + i] = mfg_pipeline.get(n_warm + i, 0.0) + units
        # 1) receipts
        dist_stock += dist_pipeline.pop(0)
        mfg_stock += mfg_pipeline.pop(t, 0.0) + action_supply.get(t, 0.0)

        # 2) distributor serves customers: backlog first, then this week's demand
        from_backlog = min(dist_backlog, dist_stock)
        dist_stock -= from_backlog
        dist_backlog -= from_backlog
        served_now = min(d, dist_stock)
        dist_stock -= served_now
        short_now = d - served_now
        dist_backlog += short_now

        # shared view of real demand (coordinated) vs. own incoming orders (baseline)
        recent = series[max(0, t - 3): t + 1]
        fc_demand = float(np.mean(recent))
        err = [series[i] - np.mean(series[max(0, i - 4): i]) for i in range(max(1, t - 7), t + 1)]
        sd_demand = float(np.std(err)) if len(err) > 2 else avg * 0.2

        def demand_ahead(weeks_ahead: int) -> float:
            """Expected demand over the next `weeks_ahead` weeks."""
            if policy == "coordinated" and expected is not None:
                exp_recent = sum(_exp(i) for i in range(max(0, t - 3), t + 1))
                level = sum(recent) / exp_recent if exp_recent > 0 else 1.0   # real vs. expected lately
                return sum(_exp(t + k) for k in range(1, weeks_ahead + 1)) * level
            return fc_demand * weeks_ahead

        # 3) distributor orders from the manufacturer
        inv_pos = dist_stock + sum(dist_pipeline) - dist_backlog
        if policy == "baseline":
            target = fc_demand * (DIST_LEAD_WEEKS + 1) + Z * sd_demand * math.sqrt(DIST_LEAD_WEEKS + 1)
            q = target - inv_pos
            if dist_backlog > 0:
                q *= PANIC
        else:
            target = demand_ahead(DIST_LEAD_WEEKS + 1) + Z * sd_demand * math.sqrt(DIST_LEAD_WEEKS + 1)
            q = demand_ahead(1) + SMOOTHING * (target - inv_pos)
        dist_order = _round_up(q, lot) if policy == "baseline" else _round_nearest(q, lot)
        dist_orders_hist.append(dist_order)

        # 4) manufacturer ships what it can
        need_m = dist_order + mfg_backlog
        shipped = min(need_m, mfg_stock)
        mfg_stock -= shipped
        mfg_backlog = need_m - shipped
        dist_pipeline.append(shipped)

        # 5) manufacturer orders from the supplier
        eff_lt = lt + (delay_weeks if delayed_now else 0)
        inv_pos_m = mfg_stock + sum(v for k, v in mfg_pipeline.items() if k > t) \
            + sum(v for k, v in action_supply.items() if t < k <= t + eff_lt) - mfg_backlog  # later ones don't help yet
        if policy == "baseline":
            hist_m = dist_orders_hist[-4:]
            fc_m = float(np.mean(hist_m))
            sd_m = float(np.std(dist_orders_hist[-8:])) if len(dist_orders_hist) > 2 else avg * 0.3
            # the old way does not know about the delay until goods are missing
            target_m = fc_m * (lt + 1) + Z * sd_m * math.sqrt(lt + 1)
            q_m = target_m - inv_pos_m
            if mfg_backlog > 0:
                q_m *= PANIC
        else:
            # coordinated: plans on real customer demand and on the announced delay
            target_m = demand_ahead(eff_lt + 1) + Z_UPSTREAM * sd_demand * math.sqrt(eff_lt + 1)
            q_m = demand_ahead(1) + SMOOTHING * (target_m - inv_pos_m)
        mfg_order = (_round_up if policy == "baseline" else _round_nearest)(q_m, lot * 4)  # MOQ = 4 lots
        if mfg_order > 0:
            arrival = t + eff_lt
            mfg_pipeline[arrival] = mfg_pipeline.get(arrival, 0.0) + mfg_order

        if scored:
            rows.append({
                "Week": week_in_scenario,
                "CustomerDemand": d,
                "ServedOnTime": served_now,
                "ShortUnits": short_now,
                "DistributorOrders": dist_order,
                "ManufacturerOrders": mfg_order,
                "DistributorStock": dist_stock,
                "ManufacturerStock": mfg_stock,
                "DistributorBacklog": dist_backlog,
                "ManufacturerBacklog": mfg_backlog,
            })

    out = pd.DataFrame(rows)
    out.attrs.update(product=product, policy=policy, action_cost=action_cost, params=pp)
    return out


# ---------- KPIs -------------------------------------------------------------------------------------------

def kpis_from_trace(trace: pd.DataFrame) -> dict:
    """The numbers the client asked for, from one simulated product."""
    pp = trace.attrs["params"]
    demand = trace.CustomerDemand.sum()
    stock = trace.DistributorStock + trace.ManufacturerStock
    var_d = trace.CustomerDemand.var()
    return {
        "demand_units": float(demand),
        "stockout_units": float(trace.ShortUnits.sum()),
        "avg_inventory_units": float(stock.mean()),
        "inventory_cost_eur": float((stock * pp["storage_cost"]).sum()),
        "purchase_cost_eur": float(trace.ManufacturerOrders.sum() * pp["main_price"] + trace.attrs["action_cost"]),
        "bullwhip_ratio": float(trace.ManufacturerOrders.var() / var_d) if var_d > 0 else 0.0,
        "distributor_bullwhip_ratio": float(trace.DistributorOrders.var() / var_d) if var_d > 0 else 0.0,
        "weeks_with_shortage": int((trace.ShortUnits > 0).sum()),
    }


def combine(per_product: list[dict]) -> Kpis:
    """Sum units and costs over products; service level weighted by demand; mean bullwhip ratio."""
    demand = sum(k["demand_units"] for k in per_product)
    short = sum(k["stockout_units"] for k in per_product)
    return Kpis(
        service_level_pct=round(100 * (1 - short / demand), 1) if demand else 100.0,
        stockout_units=int(round(short)),
        avg_inventory_units=round(sum(k["avg_inventory_units"] for k in per_product), 1),
        inventory_cost_eur=round(sum(k["inventory_cost_eur"] for k in per_product), 2),
        purchase_cost_eur=round(sum(k["purchase_cost_eur"] for k in per_product), 2),
        bullwhip_ratio=round(float(np.mean([k["bullwhip_ratio"] for k in per_product])), 2),
    )


def _delay_for(product: str, scenario: Scenario) -> int:
    if not scenario.supplier_delay_weeks:
        return 0
    main = product_params(product)["main_supplier"]
    return scenario.supplier_delay_weeks if scenario.delayed_supplier in (None, main) else 0


def _alt_delay_for(product: str, scenario: Scenario) -> int:
    """The late supplier can also be the alternative supplier of a product."""
    late = scenario.delayed_supplier
    return scenario.supplier_delay_weeks if late and late == product_params(product)["alt_supplier"] else 0


def simulate_detail(scenario: Scenario, actions: list[Action] | None = None,
                    policy: str = "baseline", horizon: int = DEFAULT_HORIZON,
                    with_sap_orders: bool = False) -> tuple[Kpis, dict]:
    """KPIs plus the week-by-week traces per product (for the dashboard and live mode).
    with_sap_orders: count the purchase requisitions already in SAP as on the way (planning from today)."""
    from tools.interfaces import load_tables
    products = scenario.products or load_tables()["products"].Product.tolist()
    traces, per_product = {}, []
    for p in products:
        demand = scenario_demand(p, scenario, horizon)
        hist = demand_history(p).tail(WARMUP_WEEKS)
        lead = product_params(p)["main_lt_weeks"] + scenario.supplier_delay_weeks + 2
        extra = [demand.index[-1] + pd.Timedelta(weeks=k) for k in range(1, lead + 1)]
        expected = seasonal_expectation(p, list(hist.index) + list(demand.index) + extra)
        ordered = _sap_orders(p, scenario, demand.index[0]) if with_sap_orders else None
        tr = simulate_series(demand.values, p, policy, warmup=hist.tolist(),
                             delay_weeks=_delay_for(p, scenario), alt_delay_weeks=_alt_delay_for(p, scenario), actions=actions,
                             start_week=demand.index[0], expected=expected, ordered=ordered)
        tr.insert(0, "WeekStart", [d.date() for d in demand.index])
        traces[p] = tr
        per_product.append(kpis_from_trace(tr))
    return combine(per_product), traces


def _sap_orders(product: str, scenario: Scenario, start: pd.Timestamp) -> dict[int, float]:
    """Requisitions already in SAP, by week index from `start` (a late supplier's ones arrive later)."""
    from tools.inventory import already_requested
    arriving = already_requested(product, start - pd.Timedelta(days=1), scenario)
    return {(week - start).days // 7: units for week, units in arriving.items()}


def run(scenario: Scenario, actions: list[Action] | None = None, policy: str = "baseline") -> Kpis:
    """The planning flow: plans are tested from today, so orders already in SAP count."""
    return simulate_detail(scenario, actions, policy, with_sap_orders=True)[0]