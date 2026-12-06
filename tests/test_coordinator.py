"""The recommendation: the math decides what is allowed, Claude chooses, the code checks."""

import anthropic
import pytest

from agents import coordinator
from agents.coordinator import Recommendation, Tradeoff, allowed_plans, facts_for_claude, recommend
from contracts.models import AgentName, AgentProposal, Kpis, PlanOption, Scenario


def kpis(service, cost=1000):
    return Kpis(service_level_pct=service, stockout_units=0, avg_inventory_units=0,
                inventory_cost_eur=0, purchase_cost_eur=cost, bullwhip_ratio=2)


def state(**plans):
    options = [PlanOption(name=name, actions=[], kpis=k, tradeoffs="") for name, k in plans.items()]
    said = [AgentProposal(agent=AgentName.DEMAND, summary="Demand is rising", rationale="", confidence=1),
            AgentProposal(agent=AgentName.INVENTORY, summary="[stub] Week 6", rationale="", confidence=1)]
    return {"scenario": Scenario(demand_uplift_pct=30), "options": options, "proposals": said}


def claude_says(monkeypatch, name):
    answer = Recommendation(recommended=name, explanation="Because.", tradeoffs=[Tradeoff(plan=name, text="Good.")])
    monkeypatch.setattr(coordinator, "_ask_claude", lambda facts: answer)


THREE = dict(A=kpis(98, 3000), B=kpis(96, 2000), C=kpis(91, 1000))


def test_only_plans_at_the_target_are_allowed():
    assert [o.name for o in allowed_plans(state(**THREE)["options"])] == ["A", "B"]
    assert [o.name for o in allowed_plans(state(A=kpis(90), B=kpis(92))["options"])] == ["B"]  # only the best one


def test_a_plan_beaten_on_every_number_is_not_allowed():
    calm = Kpis(service_level_pct=100, stockout_units=0, avg_inventory_units=0,
                inventory_cost_eur=0, purchase_cost_eur=900, bullwhip_ratio=1.5)
    plans = state(Simple=kpis(100, 1000), Split=calm, Expensive=kpis(100, 2000))
    assert [o.name for o in allowed_plans(plans["options"])] == ["Split"]
    # Better on one number, worse on another: both stay
    plans = state(Cheap=kpis(100, 900), Calm=calm.model_copy(update={"purchase_cost_eur": 1200}))
    assert [o.name for o in allowed_plans(plans["options"])] == ["Cheap", "Calm"]


def test_claude_chooses_between_the_allowed_plans(monkeypatch):
    claude_says(monkeypatch, "A")
    assert recommend(state(**THREE), kpis(80)).explanation == "Because."


@pytest.mark.parametrize("wrong", ["C", "Plan that does not exist"])
def test_a_wrong_choice_is_not_used(monkeypatch, wrong):
    claude_says(monkeypatch, wrong)
    assert recommend(state(**THREE), kpis(80)).recommended == "B"  # cheapest allowed plan


def test_it_works_without_claude(monkeypatch):
    def offline(facts):
        raise anthropic.AnthropicError("no internet")
    monkeypatch.setattr(coordinator, "_ask_claude", offline)
    assert recommend(state(**THREE), kpis(80)).recommended == "B"
    answer = recommend(state(A=kpis(90), B=kpis(92)), kpis(80))
    assert answer.recommended == "B" and "No plan reaches 95%" in answer.explanation


def test_claude_sees_all_plans_but_no_fake_texts():
    facts = facts_for_claude(state(**THREE), kpis(80))
    assert [p["name"] for p in facts["plans"]] == ["A", "B", "C"]
    assert facts["allowed_plans"] == ["A", "B"]
    assert [a["summary"] for a in facts["agents_said"]] == ["Demand is rising"]
