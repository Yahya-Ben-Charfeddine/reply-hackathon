"""The coordinator: first step (question -> Scenario) and last step (proposals -> plan)."""

from agents.state import State
from contracts.models import CoordinatorResult, PlanOption, Scenario
from tools.interfaces import simulate


def parse_question(state: State) -> dict:
    # STUB: always the same scenario. Next: let Claude read state["question"].
    return {"scenario": Scenario(
        name="Demo",
        products=["CEM-1001"],
        demand_uplift_pct=30,
        uplift_weeks=12,
        delayed_supplier="SUP-100",
        supplier_delay_weeks=4,
    )}


def coordinator(state: State) -> dict:
    scenario, proposals = state["scenario"], state["proposals"]

    # One plan per agent that proposed actions. Thursday: real plan templates.
    options = [
        PlanOption(
            name=f"{p.agent.value} plan",
            actions=p.actions,
            kpis=simulate(scenario, p.actions, policy="coordinated"),
            tradeoffs="[stub]",
        )
        for p in proposals if p.actions
    ]
    return {"result": CoordinatorResult(
        scenario=scenario,
        proposals=proposals,
        options=options,
        baseline=simulate(scenario, policy="baseline"),
        recommended=options[0].name,  # STUB: Friday, Claude picks and explains
        explanation="[stub] The first plan is always picked for now.",
    )}
