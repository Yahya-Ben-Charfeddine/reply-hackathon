"""Production agent (P2, Jamil): covers the shortage with our own plant.

Goal: use the capacity evenly with little overtime.

For every product it reads the inventory projection (ShortageQuantity per week) and the forecast:
  1. free normal capacity = weekly production capacity - forecast demand of that week;
  2. pre-builds in those free hours, as late as possible before the shortage (little extra stock);
  3. uses overtime only for what the normal hours can't cover, also as late as possible;
  4. never plans above capacity: what doesn't fit is reported;
  5. in round 2 adds the units the plan builder still misses (state["missing_units"]), as early as possible.

It covers the whole shortage, including the weeks before another supplier could deliver
(Procurement leaves those to Production). The plan builder then compares "Pre-build" with the other plans.
All numbers come from tools/production.py; Claude only words them (agents/explain.py).

Test it alone (no API key needed):
    python -m agents.production
"""

from __future__ import annotations

from agents.explain import explain
from agents.state import State
from contracts.models import Action, AgentName, AgentProposal
from tools.production import schedule

GOAL = "Use the capacity evenly with little overtime"


def short_list(parts: list[str], show: int = 2) -> str:
    more = len(parts) - show
    return ", ".join(parts[:show]) + (f" and {more} more" if more > 0 else "")


def production_plan(state: State) -> tuple[list[Action], list[dict]]:
    """All production actions and the facts behind them. No AI here."""
    missing = state.get("missing_units", {})          # empty in round 1
    projections = state.get("projections", {})
    actions, facts = [], []
    for product, table in state["forecasts"].items():
        shortage = list(projections[product].ShortageQuantity) if product in projections else []
        extra = int(missing.get(product, 0))
        if not any(shortage) and not extra:
            continue
        product_actions, info = schedule(product, table, shortage, extra)
        actions += product_actions
        facts.append(info)
    return actions, facts


def summary_sentence(facts: list[dict]) -> str:
    """Plain sentence with the real numbers, used when Claude is not available."""
    if not facts:
        return "No product runs short: no extra production needed."
    parts = [f"{f['units_planned']:,} {f['product']} in {f['weeks_with_extra_production']} "
             f"week{'s' if f['weeks_with_extra_production'] != 1 else ''}" for f in facts if f["units_planned"]]
    overtime = sum(f["units_overtime"] for f in facts)
    cost = sum(f["overtime_cost_eur"] for f in facts)
    missing = sum(f["units_not_possible"] for f in facts)
    text = ("Pre-build " + short_list(parts) + ", " if parts else "The plant has no free capacity, ")
    text += (f"{overtime:,} units on overtime (EUR {cost:,.0f})." if overtime else "all in normal hours, no overtime.")
    if missing:
        text += f" {missing:,} units don't fit in the plant's capacity."
    return text


def production_agent(state: State) -> dict:
    actions, facts = production_plan(state)
    fallback = summary_sentence(facts)
    text = explain(
        goal=GOAL,
        facts={"proposal": fallback, "products": facts,
               "rules": "normal hours first, as late as possible before the shortage; overtime only for the rest; "
                        "never above the plant's weekly capacity"},
        fallback=fallback,
    )
    needed = sum(f["units_short"] + f["units_added_from_round_1"] for f in facts)
    planned = sum(f["units_planned"] for f in facts)
    overtime = sum(f["units_overtime"] for f in facts)
    share = planned / needed if needed else 1.0
    confidence = 0.4 + 0.5 * share - (0.1 * overtime / planned if planned else 0.0)   # less sure with much overtime
    proposal = AgentProposal(
        agent=AgentName.PRODUCTION,
        summary=text.summary,
        rationale=text.rationale,
        actions=actions,
        confidence=round(min(0.9, max(0.3, confidence)), 2),
    )
    return {"proposals": [proposal]}


if __name__ == "__main__":
    from contracts.models import Scenario
    from tools.interfaces import forecast, project_inventory

    table = forecast("CEM-1001", 12, 30)
    state = {
        "scenario": Scenario(products=["CEM-1001"], demand_uplift_pct=30, uplift_weeks=12,
                             delayed_supplier="SUP-100", supplier_delay_weeks=4),
        "forecasts": {"CEM-1001": table},
        "projections": {"CEM-1001": project_inventory("CEM-1001", table)},
    }
    proposal = production_agent(state)["proposals"][0]
    print(proposal.summary)
    print(proposal.rationale)
    print("confidence", proposal.confidence)
    for a in proposal.actions:
        print(f"  {a.week}  {a.type.value:16} {a.quantity:>6,} {a.product}  EUR {a.cost_eur:,.0f}")
