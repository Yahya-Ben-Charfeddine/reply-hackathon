"""Orders must be possible: not from the late supplier, and not more than a supplier can deliver."""

from collections import Counter

import pandas as pd
import pytest

from agents.stubs import procurement_agent
from contracts.models import Action, ActionType, Scenario
from tools.interfaces import forecast, load_tables, project_inventory, simulate
from tools.simulation import simulate_detail

LATE = Scenario(delayed_supplier="SUP-100", supplier_delay_weeks=8)


@pytest.fixture(scope="module")
def projections():
    return {p: project_inventory(p, forecast(p, 12, 0)) for p in ["CEM-1001", "PLS-1006"]}


def orders(projections, scenario, missing):
    state = {"projections": projections, "scenario": scenario, "missing_units": missing}
    return procurement_agent(state)["proposals"][0].actions


def test_nothing_is_ordered_from_the_late_supplier(projections):
    assert {a.supplier for a in orders(projections, LATE, {})} == {"SUP-200"}  # plaster: the only alternative is late
    assert {a.supplier for a in orders(projections, Scenario(demand_uplift_pct=30), {})} == {"SUP-100", "SUP-200"}


@pytest.mark.parametrize("missing", [0, 700, 15_000, 999_000])
def test_orders_stay_between_minimum_and_weekly_capacity(projections, missing):
    suppliers = load_tables()["suppliers"].set_index(["Supplier", "Product"])
    weekly = Counter()
    for a in orders(projections, Scenario(demand_uplift_pct=30), {"CEM-1001": missing}):
        weekly[a.supplier, a.product, a.week] += a.quantity
    cement = [units for (_, product, _), units in weekly.items() if product == "CEM-1001"]
    assert all(2000 <= units <= suppliers.WeeklyCapacityQuantity["SUP-200", "CEM-1001"] for units in cement)
    assert sum(cement) == min(4000 + missing, 11 * 2520)  # 11 weeks to order in


def test_an_order_from_the_late_supplier_arrives_later():
    """Plaster: the alternative supplier SUP-100 needs 2 weeks, and 8 more when it is late."""
    order = Action(type=ActionType.SWITCH_SUPPLIER, product="PLS-1006", week="2026-12-07", quantity=12_000, supplier="SUP-100")

    def arrival(scenario):
        stock = [simulate_detail(scenario, actions, "coordinated")[1]["PLS-1006"].ManufacturerStock for actions in ([order], [])]
        return int((stock[0] - stock[1] > 6_000).idxmax())  # first week with much more stock than without the order

    normal = Scenario(products=["PLS-1006"], start_week="2026-12-07")
    late = normal.model_copy(update={"delayed_supplier": "SUP-100", "supplier_delay_weeks": 8})
    assert (arrival(normal), arrival(late)) == (2, 10)


def test_extra_orders_never_make_the_delivery_worse():
    """Orders that arrive in three months must not stop the normal ordering today."""
    scenario = Scenario(products=["CEM-1001"], demand_uplift_pct=60, uplift_weeks=12, delayed_supplier="SUP-100",
                        supplier_delay_weeks=8, start_week="2026-12-07")
    weekly = [Action(type=ActionType.SWITCH_SUPPLIER, product="CEM-1001", week=f"{day:%Y-%m-%d}", quantity=2520, supplier="SUP-200")
              for day in pd.date_range("2026-12-14", periods=11, freq="7D")]
    with_orders, without = (simulate(scenario, actions, policy="coordinated") for actions in (weekly, []))
    assert with_orders.service_level_pct > without.service_level_pct
