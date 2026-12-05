from datetime import date

from agents.plans import NO_ACTIONS, build_plans, split_order
from contracts.models import Action, ActionType, AgentName, AgentProposal, Scenario


def order(quantity):
    return Action(type=ActionType.SWITCH_SUPPLIER, product="CEM-1001", week=date(2026, 12, 14),
                  quantity=quantity, supplier="SUP-200")


def test_split_shares_the_order_between_both_suppliers():
    parts = split_order([order(5001)])
    assert [(p.supplier, p.type) for p in parts] == [
        ("SUP-200", ActionType.SWITCH_SUPPLIER), ("SUP-100", ActionType.PURCHASE)]
    assert sum(p.quantity for p in parts) == 5001


def test_weekly_orders_alternate_between_the_suppliers():
    parts = split_order([order(2400), order(2400), order(2400)])
    assert [(p.supplier, p.quantity) for p in parts] == [("SUP-200", 2400), ("SUP-100", 2400), ("SUP-200", 2400)]


def test_no_split_below_the_minimum_order():
    assert split_order([order(2000)]) == []  # minimum is 2000 per supplier


def test_only_possible_plans_are_built():
    def names(*actions):
        proposal = AgentProposal(agent=AgentName.PROCUREMENT, summary="", actions=actions, rationale="", confidence=1)
        return [p.name for p in build_plans(Scenario(), [proposal])]

    prebuild = Action(type=ActionType.PREBUILD, product="CEM-1001", week=date(2026, 12, 7), quantity=1000)
    assert names(order(4000), prebuild) == [NO_ACTIONS, "Alternative supplier", "Split order", "Pre-build"]
    assert names(prebuild) == [NO_ACTIONS, "Pre-build"]
    assert names() == [NO_ACTIONS]
