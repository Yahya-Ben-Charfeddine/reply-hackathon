"""Fake agents, so the whole graph runs before the real ones exist.

Copy one into your own file (e.g. agents/inventory.py) to start your agent.
Every agent is a function that reads the state and returns only what it adds.
"""

from agents.state import State
from contracts.models import Action, ActionType, AgentName, AgentProposal
from graph.tools import alternative_suppliers
from tools.interfaces import capacity, forecast, load_tables, project_inventory


def short_list(parts: list[str], show: int = 2) -> str:
    """The chat has room for one line: name the first two and count the rest."""
    more = len(parts) - show
    return ", ".join(parts[:show]) + (f" and {more} more" if more > 0 else "")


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


def procurement_agent(state: State) -> dict:
    missing = state.get("missing_units", {})  # empty in round 1
    actions = []
    for p, table in state["projections"].items():
        offer = alternative_suppliers(p)[0]
        quantity = 2 * offer["MOQ"] + missing.get(p, 0)  # [stub] 2 * MOQ should be the real shortage
        actions.append(Action(
            type=ActionType.SWITCH_SUPPLIER, product=p, week=table.WeekStart.iloc[1], quantity=quantity,
            supplier=offer["Supplier"], cost_eur=round(quantity * offer["NetPriceAmount"], 2),
        ))
    proposal = AgentProposal(
        agent=AgentName.PROCUREMENT,
        summary="[stub] " + short_list([f"Order {a.quantity:,} {a.product} from {a.supplier}" for a in actions]),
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
        parts.append(f"{sum(a.quantity for a in plan):,} {p} in {weeks} week{'s' if weeks != 1 else ''}")
    proposal = AgentProposal(
        agent=AgentName.PRODUCTION,
        summary="[stub] Pre-build " + short_list(parts),
        actions=actions,
        rationale="[stub]",
        confidence=0.5,
    )
    return {"proposals": [proposal]}
