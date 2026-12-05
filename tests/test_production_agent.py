"""P2 Production agent + schedule():  pytest -q tests/test_production_agent.py"""

from collections import Counter

from agents.production import production_agent
from contracts.models import ActionType, AgentName, Scenario
from tools.interfaces import capacity, forecast, project_inventory
from tools.production import schedule


def _state(product: str, uplift: float, missing: int = 0) -> dict:
    table = forecast(product, 12, uplift)
    return {"scenario": Scenario(products=[product], demand_uplift_pct=uplift, uplift_weeks=12),
            "forecasts": {product: table},
            "projections": {product: project_inventory(product, table)},
            "missing_units": {product: missing} if missing else {}}


def test_plan_removes_the_shortage_without_overtime_when_normal_hours_suffice():
    s = _state("CEM-1001", 30)
    actions = production_agent(s)["proposals"][0].actions
    assert actions and all(a.type == ActionType.PREBUILD for a in actions)
    after = project_inventory("CEM-1001", s["forecasts"]["CEM-1001"], actions)
    assert after.ShortageQuantity.sum() == 0


def test_never_above_capacity_and_overtime_only_when_needed():
    s = _state("INS-1004", 60)
    table, limits = s["forecasts"]["INS-1004"], capacity("INS-1004")
    actions, facts = schedule("INS-1004", table, list(s["projections"]["INS-1004"].ShortageQuantity))
    demand = dict(zip(table.WeekStart, table.ForecastQuantity))
    normal, over = Counter(), Counter()
    for a in actions:
        (normal if a.type == ActionType.PREBUILD else over)[a.week] += a.quantity
    assert all(units + demand[w] <= limits["WeeklyProductionCapacity"] for w, units in normal.items())
    assert all(units <= limits["OvertimeCapacity"] for units in over.values())
    assert facts["units_overtime"] > 0                                   # +60 % needs some overtime
    for w in over:                                                       # overtime only in full weeks
        assert normal[w] + demand[w] >= limits["WeeklyProductionCapacity"] - 1


def test_units_are_made_before_they_are_needed():
    table = forecast("CEM-1001", 6, 0)
    shortage = [0, 0, 0, 0, 0, 5000]
    actions, facts = schedule("CEM-1001", table, shortage)
    assert sum(a.quantity for a in actions) == 5000
    assert max(a.week for a in actions) <= table.WeekStart.iloc[5]
    assert facts["units_not_possible"] == 0


def test_what_does_not_fit_is_reported_not_planned():
    table = forecast("CEM-1001", 2, 0)
    actions, facts = schedule("CEM-1001", table, [0, 999_000])
    limits = capacity("CEM-1001")
    assert sum(a.quantity for a in actions) <= 2 * (limits["WeeklyProductionCapacity"] + limits["OvertimeCapacity"])
    assert facts["units_not_possible"] > 0


def test_round_2_adds_the_missing_units():
    first = production_agent(_state("CEM-1001", 30))["proposals"][0]
    second = production_agent(_state("CEM-1001", 30, missing=2000))["proposals"][0]
    assert sum(a.quantity for a in second.actions) == sum(a.quantity for a in first.actions) + 2000


def test_nothing_to_do_when_nothing_runs_short():
    proposal = production_agent(_state("CEM-1001", 0) | {"projections": {}})["proposals"][0]
    assert proposal.agent == AgentName.PRODUCTION and proposal.actions == []
    assert "no extra production" in proposal.summary
