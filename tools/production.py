"""P2 (Jamil) - production schedule: cover a shortage with our own plant, overtime only as a last resort.

Pure math, no AI. Capacity per product comes from tools.interfaces.capacity() (products.csv):
    WeeklyProductionCapacity   normal hours; the forecast demand of the week uses them first
    OvertimeCapacity           extra units per week with overtime
    OvertimeCostPerUnit        what an overtime unit costs on top

schedule() places the units:
  1. a unit made in week w is in stock the same week, so the units for a shortage in week s
     must be made in week s or before;
  2. first the free normal capacity (capacity - forecast), as LATE as possible before the shortage:
     units made too early just sit in stock;
  3. only then overtime, also as late as possible;
  4. units still missing from round 2 (`extra`) are made as EARLY as possible;
  5. what doesn't fit is reported, never planned above capacity.

Actions: PREBUILD for normal hours, PRODUCE_OVERTIME for overtime, one per week and type.
"""
from __future__ import annotations

import pandas as pd

from contracts.models import Action, ActionType
from tools.interfaces import capacity, load_tables


def storage_cost_per_unit_week(product: str) -> float:
    return float(load_tables()["products"].set_index("Product").StorageCostPerUnitWeek[product])


def schedule(product: str, forecast_df: pd.DataFrame, shortage: list[int], extra: int = 0) -> tuple[list[Action], dict]:
    """Production actions covering `shortage` (units missing per forecast week) plus `extra` units.
    Returns (actions, facts)."""
    limits = capacity(product)
    weeks = [pd.Timestamp(w).date() for w in forecast_df.WeekStart]
    demand = [float(q) for q in forecast_df.ForecastQuantity]
    n = len(weeks)
    shortage = [int(s) for s in shortage][:n] + [0] * max(0, n - len(shortage))

    free = [max(0, int(limits["WeeklyProductionCapacity"] - d)) for d in demand]    # normal hours left
    over = [int(limits["OvertimeCapacity"])] * n
    normal_plan, over_plan = [0] * n, [0] * n
    early_unit_weeks = 0                                    # units x weeks they wait in stock
    not_possible = 0

    def take(pool: list[int], plan: list[int], order: range, units: int, need_week: int | None) -> int:
        nonlocal early_unit_weeks
        for w in order:
            if units <= 0:
                break
            used = min(units, pool[w])
            if used:
                pool[w] -= used
                plan[w] += used
                units -= used
                if need_week is not None:
                    early_unit_weeks += used * (need_week - w)
        return units

    for s, units in enumerate(shortage):                    # earliest shortage first
        if units <= 0:
            continue
        units = take(free, normal_plan, range(s, -1, -1), units, s)    # normal hours, latest first
        units = take(over, over_plan, range(s, -1, -1), units, s)      # then overtime, latest first
        not_possible += units

    if extra > 0:                                           # round 2: as early as possible
        units = take(free, normal_plan, range(n), int(extra), None)
        units = take(over, over_plan, range(n), units, None)
        not_possible += units

    actions = []
    for w in range(n):
        if normal_plan[w]:
            actions.append(Action(type=ActionType.PREBUILD, product=product, week=weeks[w], quantity=normal_plan[w]))
        if over_plan[w]:
            actions.append(Action(type=ActionType.PRODUCE_OVERTIME, product=product, week=weeks[w],
                                  quantity=over_plan[w],
                                  cost_eur=round(over_plan[w] * limits["OvertimeCostPerUnit"], 2)))

    planned = sum(normal_plan) + sum(over_plan)
    busy = [w for w in range(n) if normal_plan[w] or over_plan[w]]
    peak = max(((demand[w] + normal_plan[w] + over_plan[w]) / limits["WeeklyProductionCapacity"] for w in busy),
               default=0.0)
    facts = {
        "product": product,
        "units_short": sum(shortage),
        "units_added_from_round_1": int(extra),
        "units_planned": planned,
        "units_normal_hours": sum(normal_plan),
        "units_overtime": sum(over_plan),
        "overtime_cost_eur": round(sum(over_plan) * limits["OvertimeCostPerUnit"], 2),
        "extra_storage_cost_eur": round(early_unit_weeks * storage_cost_per_unit_week(product), 2),
        "units_not_possible": not_possible,
        "first_build_week": weeks[busy[0]] if busy else None,
        "weeks_with_extra_production": len(busy),
        "weekly_capacity": int(limits["WeeklyProductionCapacity"]),
        "weekly_overtime_capacity": int(limits["OvertimeCapacity"]),
        "peak_load_pct": round(100 * peak),
    }
    return actions, facts
