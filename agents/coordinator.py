"""Last step of the graph: turn the agents' proposals into one recommended plan."""

from agents.state import State
from contracts.models import CoordinatorResult, PlanOption
from tools.interfaces import simulate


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
