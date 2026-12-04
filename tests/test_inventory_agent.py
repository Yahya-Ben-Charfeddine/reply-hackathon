"""Tests for the Inventory agent and the traditional-vs-ours comparison (Person 4)."""

from contracts.models import ActionType, AgentName, AgentProposal, Scenario
from agents.inventory_agent import inventory_assessment, run_inventory_agent
from tools.compare import METRICS, compare

CHALLENGE = Scenario(name="Challenge", demand_uplift_pct=30, uplift_weeks=12,
                     delayed_supplier="SUP-100", supplier_delay_weeks=4)


def test_agent_returns_a_valid_proposal():
    p = run_inventory_agent(CHALLENGE)
    assert isinstance(p, AgentProposal) and p.agent == AgentName.INVENTORY
    assert p.summary and p.rationale and 0 <= p.confidence <= 1


def test_agent_only_proposes_purchase_or_hold():
    p = run_inventory_agent(CHALLENGE)
    assert p.actions and {a.type for a in p.actions} <= {ActionType.PURCHASE, ActionType.HOLD}
    assert all(a.quantity > 0 for a in p.actions if a.type == ActionType.PURCHASE)


def test_supplier_delay_makes_shortages_more_urgent():
    calm = inventory_assessment(Scenario())
    hit = inventory_assessment(CHALLENGE)
    assert (hit.risk == "HIGH").sum() > (calm.risk == "HIGH").sum()


def test_agent_is_deterministic():
    assert run_inventory_agent(CHALLENGE) == run_inventory_agent(CHALLENGE)


def test_compare_has_the_five_metrics_and_wins_the_challenge():
    r = compare(CHALLENGE)
    assert [m["key"] for m in r["metrics"]] == [k for k, *_ in METRICS]
    assert all(m["improved"] for m in r["metrics"])
    assert len(r["products"]) == 8