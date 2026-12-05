"""The real Procurement agent: orders the real shortage, just in time, inside the supplier's limits."""

from collections import Counter

import pandas as pd
import pytest

from agents.procurement import plan_orders, procurement_agent
from contracts.models import ActionType, Scenario
from graph.tools import alternative_suppliers
from tools.interfaces import forecast, load_tables, project_inventory

LATE = Scenario(products=["CEM-1001", "INS-1004", "ADH-1007"], demand_uplift_pct=30, uplift_weeks=12,
                delayed_supplier="SUP-100", supplier_delay_weeks=4)


@pytest.fixture(scope="module")
def projections():
    return {p: project_inventory(p, forecast(p, 12, 30)) for p in LATE.products}


def run(projections, scenario=LATE, missing=None):
    state = {"scenario": scenario, "projections": projections}
    if missing is not None:
        state["missing_units"] = missing
    return procurement_agent(state)["proposals"][0]


# ---------- the order rules, on small made-up numbers ----------

def test_orders_arrive_just_in_time():
    orders, info = plan_orders([0, 0, 0, 0, 0, 0, 3000, 3000], lead=2, capacity=5000, moq=1000)
    assert orders == [0, 0, 0, 0, 3000, 3000, 0, 0]           # ordered 2 weeks before each shortage
    assert info == {"reachable": 6000, "unreachable": 0, "not_ordered": 0}


def test_too_much_in_one_week_moves_earlier():
    orders, _ = plan_orders([0, 0, 0, 0, 0, 9000], lead=2, capacity=4000, moq=1000)
    assert orders == [0, 1000, 4000, 4000, 0, 0]


def test_a_small_order_takes_units_from_later_orders_instead_of_buying_more():
    orders, _ = plan_orders([0, 0, 0, 0, 0, 0, 0, 8532], lead=2, capacity=2520, moq=2000)
    assert sum(orders) == 8532 and all(o == 0 or 2000 <= o <= 2520 for o in orders)


def test_shortage_before_the_supplier_can_deliver_is_not_ordered():
    orders, info = plan_orders([500, 500, 0, 2000], lead=2, capacity=5000, moq=1000)
    assert orders == [0, 2000, 0, 0] and info["unreachable"] == 1000


def test_no_order_when_the_minimum_is_above_the_weekly_capacity():
    assert plan_orders([0, 0, 0, 900], lead=1, capacity=800, moq=1000)[0] == [0, 0, 0, 0]


# ---------- the agent on the real data ----------

def test_every_order_is_possible(projections):
    suppliers = load_tables()["suppliers"].set_index(["Supplier", "Product"])
    proposal = run(projections)
    per_week = Counter()
    for a in proposal.actions:
        assert a.type == ActionType.SWITCH_SUPPLIER
        assert a.supplier != "SUP-100"                          # never the late supplier
        moq = alternative_suppliers(a.product)[0]["MOQ"]
        assert a.quantity >= moq
        per_week[a.supplier, a.product, a.week] += a.quantity
    for (supplier, product, _), units in per_week.items():
        assert units <= suppliers.WeeklyCapacityQuantity[supplier, product]


def test_quantity_comes_from_the_real_shortage(projections):
    proposal = run(projections)
    cement = sum(a.quantity for a in proposal.actions if a.product == "CEM-1001")
    shortage = int(projections["CEM-1001"].ShortageQuantity.sum())
    assert cement == shortage                                   # exact: nothing bought for nothing
    assert cement != 2 * 2000                                   # not the stub's 2 x MOQ


def test_week_is_the_order_week_and_the_goods_arrive_in_the_horizon(projections):
    weeks = list(pd.to_datetime(projections["CEM-1001"].WeekStart).dt.date)
    lead = alternative_suppliers("CEM-1001", exclude="SUP-100")[0]["LeadTimeWeeks"]
    for a in run(projections).actions:
        assert a.week in weeks
        assert weeks.index(a.week) + lead < len(weeks)


def test_round_two_adds_the_missing_units(projections):
    first = run(projections, missing={})
    second = run(projections, missing={"CEM-1001": 1500})
    units = lambda p: sum(a.quantity for a in p.actions if a.product == "CEM-1001")
    assert units(second) == units(first) + 1500


def test_text_is_real_and_not_a_stub(projections):
    proposal = run(projections)
    assert proposal.summary.startswith("Order ") and "[stub]" not in proposal.summary + proposal.rationale
    assert 0 < proposal.confidence <= 1


def test_nothing_to_order_without_a_shortage():
    calm = {"CEM-1001": project_inventory("CEM-1001", forecast("CEM-1001", 12, -60))}
    proposal = run(calm, Scenario(products=["CEM-1001"]))
    assert proposal.actions == [] and proposal.summary.startswith("No order")
