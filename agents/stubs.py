"""Fake agents, so the whole graph runs before the real ones exist.

Copy one into your own file (e.g. agents/inventory.py) to start your agent.
Every agent is a function that reads the state and returns only what it adds.
"""

import math

from agents.state import State
from contracts.models import Action, ActionType, AgentName, AgentProposal
from graph.tools import alternative_suppliers
from tools.interfaces import capacity, forecast, load_tables, project_inventory


def short_list(parts: list[str], show: int = 2) -> str:
    """The chat has room for one line: name the first two and count the rest."""
    more = len(parts) - show
    return ", ".join(parts[:show]) + (f" and {more} more" if more > 0 else "")


def in_weeks(number: int) -> str:
    return f"{number} week{'' if number == 1 else 's'}"


def demand_agent(state: State) -> dict:
    # 1. Read the state
    scenario = state["scenario"]
    products = scenario.products or list(load_tables()["products"].Product)  # empty = all products

    # 2. Let the tools do the math
    forecasts = {p: forecast(p, scenario.uplift_weeks or 12, scenario.demand_uplift_pct) for p in products}

    # 3. Fill in the form, 4. return it in a list
    proposal = AgentProposal(
        agent=AgentName.DEMAND,
        summary=f"[stub] Forecast ready for {', '.join(products)}.",
        rationale="[stub]",
        confidence=0.5,
    )
    return {"forecasts": forecasts, "proposals": [proposal]}


def inventory_agent(state: State) -> dict:
    projections = {p: project_inventory(p, f) for p, f in state["forecasts"].items()}
    proposal = AgentProposal(
        agent=AgentName.INVENTORY,
        summary="[stub] Stock runs out in week 6.",
        rationale="[stub]",
        confidence=0.5,
    )
    return {"projections": projections, "proposals": [proposal]}


def spread_order(product: str, quantity: int, offer: dict, weeks: list) -> list[Action]:
    """One equal order per week: never more than the supplier can deliver, never less than the minimum order."""
    limit = offer["WeeklyCapacityQuantity"]
    count = min(math.ceil(quantity / limit), len(weeks))
    quantity = min(quantity, count * limit)  # what doesn't fit in the weeks can't be ordered
    actions = []
    for i in range(count):
        units = max(quantity // count + (i < quantity % count), offer["MOQ"])
        actions.append(Action(
            type=ActionType.SWITCH_SUPPLIER, product=product, week=weeks[i], quantity=units,
            supplier=offer["Supplier"], cost_eur=round(units * offer["NetPriceAmount"], 2),
        ))
    return actions


def procurement_agent(state: State) -> dict:
    missing = state.get("missing_units", {})  # empty in round 1
    actions, parts = [], []
    for p, table in state["projections"].items():
        offers = alternative_suppliers(p, exclude=state["scenario"].delayed_supplier)
        if not offers:  # the only alternative is the late supplier itself
            continue
        quantity = 2 * offers[0]["MOQ"] + missing.get(p, 0)  # [stub] 2 * MOQ should be the real shortage
        orders = spread_order(p, quantity, offers[0], list(table.WeekStart)[1:])
        actions += orders
        parts.append(f"{sum(a.quantity for a in orders):,} {p} from {offers[0]['Supplier']} in {in_weeks(len(orders))}")
    proposal = AgentProposal(
        agent=AgentName.PROCUREMENT,
        summary="[stub] " + ("Order " + short_list(parts) if parts else "No other supplier can help"),
        actions=actions,
        rationale="[stub]",
        confidence=0.5,
    )
    return {"proposals": [proposal]}


def spread_production(product: str, quantity: int, forecast_table) -> list[Action]:
    """Build the quantity as early as possible, but never more per week than the plant can make."""
    limits, actions = capacity(product), []
    for row in forecast_table.itertuples():
        free = max(0, int(limits["WeeklyProductionCapacity"] - row.ForecastQuantity))  # normal hours not needed this week
        for kind, limit in [(ActionType.PREBUILD, free), (ActionType.PRODUCE_OVERTIME, int(limits["OvertimeCapacity"]))]:
            units = min(quantity, limit)
            if units > 0:
                actions.append(Action(type=kind, product=product, week=row.WeekStart, quantity=units))
                quantity -= units
    return actions


def production_agent(state: State) -> dict:
    missing = state.get("missing_units", {})  # empty in round 1
    actions, parts = [], []
    for p, table in state["forecasts"].items():
        plan = spread_production(p, 1000 + missing.get(p, 0), table)  # [stub] 1000 should be the real shortage
        weeks = len({a.week for a in plan})
        actions += plan
        parts.append(f"{sum(a.quantity for a in plan):,} {p} in {in_weeks(weeks)}")
    proposal = AgentProposal(
        agent=AgentName.PRODUCTION,
        summary="[stub] Pre-build " + short_list(parts),
        actions=actions,
        rationale="[stub]",
        confidence=0.5,
    )
    return {"proposals": [proposal]}
