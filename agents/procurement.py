"""
Procurement agent (P1, Yahya): buys the missing units from the other supplier.

Goal: keep costs low and orders stable.

For every product it reads the inventory projection (stock and ShortageQuantity per week) and:
  1. keeps only the shortage the other supplier can still reach: an order placed in week 0
     arrives after the supplier's lead time, so earlier shortage is Production's job;
  2. orders each week's shortage just in time: order week = shortage week - lead time;
  3. never orders more per week than the supplier's WeeklyCapacityQuantity:
     what doesn't fit is moved to the week before (it arrives earlier, never later);
  4. never orders less than the MOQ: a small order first takes units from later orders that are above
     the MOQ (they arrive earlier, the total stays exact); only if that's not enough it is merged into
     the week before, or rounded up;
  5. in round 2 adds the units the plan builder still misses (state["missing_units"]).

Every order is a SWITCH_SUPPLIER action; `week` is the order week, simulate() adds the delivery time.
Never orders from the late supplier. Claude only words the result (agents/explain.py).
"""

from __future__ import annotations

import math

import pandas as pd

from agents.explain import explain
from agents.state import State
from contracts.models import Action, ActionType, AgentName, AgentProposal
from graph.tools import alternative_suppliers

GOAL = "Keep costs low and orders stable"


def short_list(parts: list[str], show: int = 2) -> str:
    more = len(parts) - show
    return ", ".join(parts[:show]) + (f" and {more} more" if more > 0 else "")


def plan_orders(shortage: list[int], lead: int, capacity: int, moq: int, extra: int = 0) -> tuple[list[int], dict]:
    """Order quantity per order week (same index as the projection weeks).

    shortage: units missing per week. lead: weeks until an order arrives.
    extra: units still missing after round 1, ordered as early as possible.
    Returns (orders per week, facts: reachable, unreachable, not_ordered)."""
    weeks = len(shortage)
    orders = [0] * weeks
    if moq > capacity:                                 # no order can be both >= MOQ and <= capacity
        return orders, {"reachable": 0, "unreachable": sum(shortage), "not_ordered": sum(shortage) + extra}
    unreachable = sum(shortage[:lead])                 # too soon for this supplier
    for w in range(lead, weeks):                       # just in time: arrives the week it is needed
        orders[w - lead] += shortage[w]
    reachable = sum(orders)
    if extra and weeks > lead:
        first = next((i for i, units in enumerate(orders) if units), 0)
        orders[first] += extra

    last = weeks - lead                                # later orders would arrive after the horizon
    not_ordered = 0
    for w in range(last - 1, -1, -1):                  # too much in one week: move it earlier
        if orders[w] > capacity:
            move = orders[w] - capacity
            orders[w] = capacity
            if w > 0:
                orders[w - 1] += move
            else:
                not_ordered += move                    # no earlier week left
    for w in range(last):                              # too little in one week
        if not 0 < orders[w] < moq:
            continue
        for later in range(w + 1, last):               # 1. take units from later orders above the MOQ
            take = min(moq - orders[w], max(0, orders[later] - moq))
            orders[w] += take
            orders[later] -= take
            if orders[w] >= moq:
                break
        if orders[w] >= moq:
            continue
        if w > 0 and orders[w - 1] and orders[w - 1] + orders[w] <= capacity:
            orders[w - 1] += orders[w]                 # 2. merge into the week before
            orders[w] = 0
        else:
            orders[w] = moq                            # 3. round up
    return orders, {"reachable": reachable, "unreachable": unreachable, "not_ordered": not_ordered}


def procurement_agent(state: State) -> dict:
    scenario = state["scenario"]
    missing = state.get("missing_units", {})          # empty in round 1
    actions: list[Action] = []
    facts, parts, notes = [], [], []
    covered = needed = 0

    for product, table in state["projections"].items():
        shortage = [int(units) for units in table.ShortageQuantity]
        extra = int(missing.get(product, 0))
        if not any(shortage) and not extra:
            continue
        offers = alternative_suppliers(product, exclude=scenario.delayed_supplier)
        if not offers:
            notes.append(f"{product}: the only other supplier is the late one")
            continue
        offer = offers[0]
        lead, capacity, moq = offer["LeadTimeWeeks"], offer["WeeklyCapacityQuantity"], offer["MOQ"]
        if moq > capacity:
            notes.append(f"{product}: {offer['Supplier']} can't deliver its minimum order of {moq:,} in one week")
            continue

        orders, info = plan_orders(shortage, lead, capacity, moq, extra)
        weeks = list(pd.to_datetime(table.WeekStart))
        product_actions = [
            Action(type=ActionType.SWITCH_SUPPLIER, product=product, week=weeks[w].date(), quantity=units,
                   supplier=offer["Supplier"], cost_eur=round(units * offer["NetPriceAmount"], 2))
            for w, units in enumerate(orders) if units > 0
        ]
        if not product_actions:
            notes.append(f"{product}: the shortage comes before {offer['Supplier']} can deliver "
                         f"({lead} weeks), so Production has to cover it")
            continue

        actions += product_actions
        ordered = sum(a.quantity for a in product_actions)
        needed += info["reachable"] + extra
        covered += min(ordered, info["reachable"] + extra)
        first_short = next(i for i, units in enumerate(shortage + [1]) if units)
        parts.append(f"{ordered:,} {product} from {offer['Supplier']} in "
                     f"{len(product_actions)} order{'s' if len(product_actions) > 1 else ''}")
        facts.append({
            "product": product,
            "supplier": offer["SupplierName"],
            "units_short": sum(shortage),
            "first_short_week": weeks[first_short].date() if first_short < len(weeks) else None,
            "units_ordered": ordered,
            "orders": len(product_actions),
            "first_order_week": product_actions[0].week,
            "largest_weekly_order": max(a.quantity for a in product_actions),
            "supplier_weekly_capacity": capacity,
            "price_vs_main_supplier_pct": offer["PriceDeltaPct"],
            "cost_eur": round(sum(a.cost_eur for a in product_actions), 2),
            "units_too_soon_for_this_supplier": info["unreachable"],
            "units_over_capacity_not_ordered": info["not_ordered"],
            "units_added_from_round_1": extra,
        })

    fallback = ("Order " + short_list(parts) + "." if parts
                else "No order: " + (short_list(notes, 1) if notes else "no product runs short") + ".")
    text = explain(
        goal=GOAL,
        facts={"proposal": fallback, "products": facts, "not_possible": notes,
               "rules": "orders arrive just in time, never above supplier capacity, never below the minimum order"},
        fallback=fallback,
    )
    share = covered / needed if needed else 1.0
    proposal = AgentProposal(
        agent=AgentName.PROCUREMENT,
        summary=text.summary,
        rationale=text.rationale,
        actions=actions,
        confidence=round(min(0.9, 0.4 + 0.5 * share), 2),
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
    proposal = procurement_agent(state)["proposals"][0]
    print(proposal.summary)
    print(proposal.rationale)
    for a in proposal.actions:
        print(f"  {a.week}  {a.type.value:16} {a.quantity:>6,} {a.product} from {a.supplier}  EUR {a.cost_eur:,.0f}")
