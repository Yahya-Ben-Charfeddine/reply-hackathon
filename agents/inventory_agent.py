"""
Inventory Agent (Person 4).

Goal: service level >= 95 % without piling up stock.
It never calculates with the LLM: every number comes from the tools
(safety_stock, project_inventory). The agent only turns them into an AgentProposal.

For each product it checks, over the forecast horizon:
  - first week with a shortage, and how many units are missing
  - first week stock falls below the safety stock
  - whether a normal purchase can still arrive in time (main supplier lead time + any delay)
  - weeks of cover at the end, to spot overstock

and proposes:
  - PURCHASE  for products that will run short or fall below safety stock
  - HOLD      for products with far too much stock (deliberately NOT ordering = anti-bullwhip)

Usage (e.g. from the coordinator):
    from agents.inventory_agent import run_inventory_agent
    proposal = run_inventory_agent(scenario)                       # forecast from the twin
    proposal = run_inventory_agent(scenario, forecasts=by_product)  # forecast from the Demand agent
"""

from __future__ import annotations

import json
import math

import pandas as pd

from agents.explain import explain
from agents.state import State
from contracts.models import Action, ActionType, AgentName, AgentProposal, Scenario
from tools.interfaces import load_tables, project_inventory
from tools.inventory import product_params, safety_stock_details, starting_position
from tools.simulation import scenario_demand

GOAL = "Deliver at least 95% of demand on time without piling up stock"
HORIZON_WEEKS = 12
OVERSTOCK_WEEKS = 10      # more than this many weeks of cover at the end = overstock
SERVICE_LEVEL = 0.95


def _forecast_table(product: str, scenario: Scenario, forecasts: dict | None) -> pd.DataFrame:
    """Forecast from the Demand agent if given, else the twin's scenario demand."""
    if forecasts and product in forecasts:
        f = forecasts[product].copy()
        return f[["WeekStart", "Product", "ForecastQuantity"]].head(HORIZON_WEEKS)
    d = scenario_demand(product, scenario, HORIZON_WEEKS)
    return pd.DataFrame({"WeekStart": d.index, "Product": product, "ForecastQuantity": d.values})


def assess_product(product: str, scenario: Scenario, forecasts: dict | None = None,
                   service_level: float = SERVICE_LEVEL) -> dict:
    """All inventory facts for one product, from the tools. Used by the agent and the dashboard."""
    fc = _forecast_table(product, scenario, forecasts)
    proj = project_inventory(product, fc, scenario=scenario)
    ss = safety_stock_details(product, service_level)
    pp = product_params(product)

    delay = scenario.supplier_delay_weeks if scenario.delayed_supplier in (None, pp["main_supplier"]) else 0
    lead = pp["main_lt_weeks"] + delay
    weeks = list(pd.to_datetime(proj.WeekStart))
    short = proj[proj.ShortageQuantity > 0]
    below = proj[proj.ProjectedStock < ss["SafetyStockQuantity"]]
    first_short = int(short.index[0]) if len(short) else None          # week index from the start
    first_below = int(below.index[0]) if len(below) else None
    avg_fc = float(fc.ForecastQuantity.mean()) or 1.0
    cover_end = float(proj.ProjectedStock.iloc[-1]) / avg_fc

    # reorder-point logic: act now only if the problem starts within the lead time (+1 review week)
    trigger = min(w for w in (first_short, first_below) if w is not None) if (first_short is not None or first_below is not None) else None
    if first_short is not None and first_short < lead:
        risk = "HIGH"        # runs out before a normal order can arrive
    elif trigger is not None and trigger <= lead + 1:
        risk = "MEDIUM"      # order now: a normal order still arrives in time
    elif cover_end > OVERSTOCK_WEEKS:
        risk = "OVERSTOCK"
    else:
        risk = "OK"          # fine for now, or can be ordered later

    # what to order: cover the shortage and get back to the safety stock, in supplier MOQ (4 lots)
    missing = float(proj.ShortageQuantity.sum())
    end_gap = max(0.0, ss["SafetyStockQuantity"] - float(proj.ProjectedStock.iloc[-1]))
    moq = pp["lot"] * 4
    qty = int(math.ceil((missing + end_gap) / moq) * moq) if (missing + end_gap) > 0 else 0

    return {
        "product": product,
        "risk": risk,
        "first_shortage_week": first_short,
        "first_shortage_date": weeks[first_short].date() if first_short is not None else None,
        "first_below_safety_week": first_below,
        "missing_units": int(round(missing)),
        "safety_stock": ss["SafetyStockQuantity"],
        "reorder_point": ss["ReorderPoint"],
        "lead_time_weeks": lead,
        "weeks_of_cover_end": round(cover_end, 1),
        "order_quantity": qty,
        "start_week": weeks[0].date(),
        # ordered earlier with Approve and still on the way: already counted in the stock above, never ordered again
        "already_ordered_in_sap": int(sum(starting_position(product, scenario=scenario)["already_in_sap"].values())),
        "late_delivery_share": ss["late_delivery_share"],
    }


def inventory_assessment(scenario: Scenario, forecasts: dict | None = None,
                         service_level: float = SERVICE_LEVEL) -> pd.DataFrame:
    """One row per product, sorted by risk (HIGH first)."""
    products = scenario.products or load_tables()["products"].Product.tolist()
    rows = [assess_product(p, scenario, forecasts, service_level) for p in products]
    order = {"HIGH": 0, "MEDIUM": 1, "OVERSTOCK": 2, "OK": 3}
    df = pd.DataFrame(rows)
    return df.sort_values(["risk", "missing_units"], key=lambda c: c.map(order) if c.name == "risk" else -c) \
             .reset_index(drop=True)


def run_inventory_agent(scenario: Scenario, forecasts: dict | None = None,
                        service_level: float = SERVICE_LEVEL) -> AgentProposal:
    """The Inventory agent's proposal. Deterministic: the same scenario gives the same answer."""
    a = inventory_assessment(scenario, forecasts, service_level)
    actions: list[Action] = []
    for r in a.itertuples():
        if r.risk in ("HIGH", "MEDIUM") and r.order_quantity > 0:
            actions.append(Action(type=ActionType.PURCHASE, product=r.product, week=r.start_week,
                                  quantity=int(r.order_quantity)))
        elif r.risk == "OVERSTOCK":
            actions.append(Action(type=ActionType.HOLD, product=r.product, week=r.start_week, quantity=0))

    high, medium = a[a.risk == "HIGH"], a[a.risk == "MEDIUM"]
    over = a[a.risk == "OVERSTOCK"]
    n = len(a)

    if len(high):
        top = high.sort_values("first_shortage_week").iloc[0]  # the one that runs out first
        summary = (f"{len(high)} of {n} products run short before a normal order can arrive; "
                   f"{top['product']} first, from week {int(top['first_shortage_week']) + 1} "
                   f"({int(top['missing_units']):,} units missing if nothing is done).")
    elif len(medium):
        top = medium.iloc[0]
        summary = (f"{len(medium)} of {n} products need a reorder now to stay above safety stock; "
                   f"{top['product']} is the most urgent.")
    else:
        summary = (f"No product needs an order this week: all {n} stay above safety stock "
                   f"for longer than their lead time.")

    parts = []
    if len(high):
        parts.append(f"Shortages start inside the lead time ({int(high.lead_time_weeks.min())}+ weeks), "
                     f"so a normal purchase alone is too late: expedite or switch supplier for "
                     f"{', '.join(high['product'])}.")
    if len(high) + len(medium):
        parts.append(f"Proposed purchases cover the missing units and restore safety stock "
                     f"at a {int(service_level * 100)} % service level.")
    if len(over):
        parts.append(f"Hold orders for {', '.join(over['product'])}: more than {OVERSTOCK_WEEKS} weeks of "
                     f"stock already, ordering now would only feed the bullwhip.")
    rationale = " ".join(parts[:3]) or "No action needed: projected stock stays between safety stock and target."

    # less certain when deliveries are often late and shortages are close
    confidence = round(max(0.5, 0.9 - 0.3 * float(a.late_delivery_share.mean()) - 0.05 * len(high)), 2)
    return AgentProposal(agent=AgentName.INVENTORY, summary=summary, actions=actions,
                         rationale=rationale, confidence=confidence)


def inventory_agent(state: State) -> dict:
    """The step in the graph (agents/graph.py): same numbers as above, Claude only words them."""
    scenario, forecasts = state["scenario"], state["forecasts"]
    proposal = run_inventory_agent(scenario, forecasts)
    products = inventory_assessment(scenario, forecasts)
    for column in ("first_shortage_week", "first_below_safety_week"):
        products[column] += 1  # the table counts from 0, people count from 1
    facts = {
        "products": json.loads(products.to_json(orient="records", date_format="iso")),  # empty cells become null
        "risk_meaning": {
            "HIGH": "runs out before a normal order can arrive: expedite or use another supplier",
            "MEDIUM": "order now, a normal order still arrives in time",
            "OVERSTOCK": "too much stock, do not order",
            "OK": "no order needed this week",
        },
    }
    text = explain(goal=GOAL, facts=facts, fallback=proposal.summary)
    if text.summary != proposal.summary:  # Claude answered; otherwise keep the agent's own two texts
        proposal = proposal.model_copy(update={"summary": text.summary, "rationale": text.rationale})
    return {
        "projections": {p: project_inventory(p, f, scenario=scenario) for p, f in forecasts.items()},
        "proposals": [proposal],
    }
