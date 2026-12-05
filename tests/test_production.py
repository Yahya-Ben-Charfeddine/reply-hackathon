"""Extra production: never more than the plant can make, and the material is paid for."""

from collections import Counter

import pytest

from agents.stubs import production_agent
from contracts.models import Action, ActionType
from tools.interfaces import capacity, forecast
from tools.inventory import product_params
from tools.simulation import simulate_series


def test_production_stays_within_the_weekly_capacity():
    table = forecast("CEM-1001", 12, 60)
    actions = production_agent({"forecasts": {"CEM-1001": table}, "missing_units": {"CEM-1001": 39_000}})["proposals"][0].actions
    limits, demand = capacity("CEM-1001"), dict(zip(table.WeekStart, table.ForecastQuantity))
    normal, overtime = Counter(), Counter()
    for a in actions:
        (normal if a.type == ActionType.PREBUILD else overtime)[a.week] += a.quantity
    assert len(normal) > 1  # 40,000 bags don't fit in one week
    assert all(units + demand[week] <= limits["WeeklyProductionCapacity"] for week, units in normal.items())
    assert all(units <= limits["OvertimeCapacity"] for units in overtime.values())
    assert sum(a.quantity for a in actions) == 40_000


def test_a_quantity_that_does_not_fit_is_cut():
    table = forecast("CEM-1001", 2, 0)
    actions = production_agent({"forecasts": {"CEM-1001": table}, "missing_units": {"CEM-1001": 999_000}})["proposals"][0].actions
    limits = capacity("CEM-1001")
    assert sum(a.quantity for a in actions) <= 2 * (limits["WeeklyProductionCapacity"] + limits["OvertimeCapacity"])


@pytest.mark.parametrize("kind", [ActionType.PREBUILD, ActionType.PRODUCE_OVERTIME])
def test_own_production_costs_material_and_work(kind):
    action = Action(type=kind, product="CEM-1001", week="2026-12-07", quantity=100, cost_eur=1)  # the 1 is ignored
    trace = simulate_series([2000] * 8, "CEM-1001", "coordinated", actions=[action], start_week="2026-12-07")
    params = product_params("CEM-1001")
    assert trace.attrs["action_cost"] == pytest.approx(100 * (params["main_price"] + params["overtime_cost"]))
