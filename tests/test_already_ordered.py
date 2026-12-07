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


def test_a_late_supplier_delays_our_sap_orders_too():
    """Approved from SUP-100, then SUP-100 is 6 weeks late: the order is counted 6 weeks later."""
    first_week = starting_position("CEM-1001")["last_week"] + timedelta(weeks=1)
    _order_in_sap("CEM-1001", 8000, first_week.date())  # no supplier given = main supplier SUP-100
    on_time = starting_position("CEM-1001")["already_in_sap"]
    late = starting_position("CEM-1001", scenario=Scenario(delayed_supplier="SUP-100", supplier_delay_weeks=6))["already_in_sap"]
    other = starting_position("CEM-1001", scenario=Scenario(delayed_supplier="SUP-200", supplier_delay_weeks=6))["already_in_sap"]
    [(week, units)] = on_time.items()
    assert late == {week + timedelta(weeks=6): units}
    assert other == on_time  # another supplier's delay changes nothing


def test_approving_twice_does_not_send_the_calm_order_twice():
    from contracts.models import Kpis, PlanOption
    from ui.approval import calm_orders
    kpis = Kpis(service_level_pct=99, stockout_units=0, avg_inventory_units=0, inventory_cost_eur=0, purchase_cost_eur=0, bullwhip_ratio=1)
    plan = PlanOption(name="Coordinated ordering only", actions=[], kpis=kpis, tradeoffs="")
    first = calm_orders(plan, SCENARIO)
    assert first and first[0].quantity > 0
    get_client().create_purchase_requisition(first)       # the first Approve
    assert calm_orders(plan, SCENARIO) == []              # the second Approve has nothing left to send


def test_the_digital_twin_counts_sap_orders_so_round_two_does_not_buy_them_again():
    from tools.interfaces import simulate
    from tools.simulation import simulate_detail
    before = simulate(SCENARIO, policy="coordinated")
    assert before == simulate_detail(SCENARIO, policy="coordinated")[0]   # empty SAP: nothing changes

    first_week = starting_position("CEM-1001")["last_week"] + timedelta(weeks=1)
    _order_in_sap("CEM-1001", 40000, first_week.date())
    after = simulate(SCENARIO, policy="coordinated")
    assert after.stockout_units < before.stockout_units                   # the order is on its way
    assert simulate_detail(SCENARIO, policy="coordinated")[0] == before   # Results page: unchanged
