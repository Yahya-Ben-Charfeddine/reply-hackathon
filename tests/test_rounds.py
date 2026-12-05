"""The second round, tested with a fake simulate() because the real one isn't ready yet."""

from collections import Counter

from agents import checker, parser, plans
from agents.graph import graph
from contracts.models import Kpis, Scenario


def run(monkeypatch, products, service_level):
    """service_level: function that gets a plan's total quantity and returns the percentage."""
    def fake_simulate(scenario, actions=None, policy="baseline"):
        service = service_level(sum(a.quantity for a in actions or []))
        return Kpis(service_level_pct=service, stockout_units=0 if service >= 95 else 700, avg_inventory_units=0,
                    inventory_cost_eur=0, purchase_cost_eur=0, bullwhip_ratio=1)

    monkeypatch.setattr(plans, "simulate", fake_simulate)
    monkeypatch.setattr(checker, "simulate", fake_simulate)
    monkeypatch.setattr(parser, "ask_claude", lambda question: Scenario(products=products, demand_uplift_pct=30))
    return graph.invoke({"question": "test", "mode": "coordinated"})


def quantities(state, agent):
    return [sum(a.quantity for a in p.actions) for p in state["result"].proposals if p.agent.value == agent]


def test_one_round_when_a_plan_is_good_enough(monkeypatch):
    state = run(monkeypatch, ["CEM-1001"], lambda quantity: 95)
    assert state["round"] == 1
    assert quantities(state, "procurement") == [4000]
    assert "Supplier + pre-build" not in [o.name for o in state["options"]]


def test_round_2_adds_the_missing_units(monkeypatch):
    state = run(monkeypatch, ["CEM-1001"], lambda quantity: 96 if quantity >= 4700 else 90)
    assert state["round"] == 2
    assert quantities(state, "procurement") == [4000, 4700]
    assert quantities(state, "production") == [1000, 1700]
    plan = {o.name: o for o in state["options"]}
    assert plan["Alternative supplier"].kpis.service_level_pct == 96
    assert sum(a.quantity for a in plan["Alternative supplier"].actions) == 4700  # only the newest proposal counts
    assert sum(a.quantity for a in plan["Supplier + pre-build"].actions) == 6400


def test_it_stops_after_round_2(monkeypatch):
    state = run(monkeypatch, ["CEM-1001"], lambda quantity: 80)
    assert state["round"] == 2
    assert state["result"].options


def test_missing_units_are_counted_per_product(monkeypatch):
    state = run(monkeypatch, ["CEM-1001", "BRK-1003"], lambda quantity: 80)
    last = [p for p in state["result"].proposals if p.agent.value == "procurement"][-1]
    totals = Counter()
    for a in last.actions:
        totals[a.product] += a.quantity
    assert totals == {"CEM-1001": 4700, "BRK-1003": 2 * 160 + 700}
