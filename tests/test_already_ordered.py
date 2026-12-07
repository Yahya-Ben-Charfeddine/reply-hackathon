"""Orders already sent to SAP count as incoming, so the agents never order the same gap twice."""

from datetime import timedelta

from agents.inventory_agent import assess_product
from contracts.models import Action, ActionType, Scenario
from sap_mock.client import get_client
from tools.inventory import starting_position

SCENARIO = Scenario(products=["CEM-1001"], delayed_supplier="SUP-100", supplier_delay_weeks=8,
                    demand_uplift_pct=60, uplift_weeks=12)


def _order_in_sap(product: str, quantity: int, order_week):
    get_client().create_purchase_requisition(
        [Action(type=ActionType.PURCHASE, product=product, week=order_week, quantity=quantity)])


def test_empty_sap_adds_nothing():
    assert starting_position("CEM-1001")["already_in_sap"] == {}


def test_an_approved_order_is_counted_and_the_agent_orders_less():
    before = assess_product("CEM-1001", SCENARIO)
    assert before["missing_units"] > 0

    first_week = starting_position("CEM-1001")["last_week"] + timedelta(weeks=1)
    _order_in_sap("CEM-1001", before["order_quantity"], first_week.date())

    in_sap = starting_position("CEM-1001")["already_in_sap"]
    assert sum(in_sap.values()) == before["order_quantity"]
    assert all(week.weekday() == 0 for week in in_sap)  # arrival weeks start on Monday, like the forecast

    after = assess_product("CEM-1001", SCENARIO)
    assert after["missing_units"] < before["missing_units"]
    assert after["order_quantity"] < before["order_quantity"]


def test_an_order_for_another_product_changes_nothing():
    before = assess_product("CEM-1001", SCENARIO)
    first_week = starting_position("CEM-1001")["last_week"] + timedelta(weeks=1)
    _order_in_sap("ADH-1007", 5000, first_week.date())
    assert assess_product("CEM-1001", SCENARIO) == before
