"""Last step of the graph: turn the agents' proposals into one recommended plan."""

from agents.plans import build_plans
from agents.state import State
from contracts.models import CoordinatorResult
from tools.interfaces import simulate


def coordinator(state: State) -> dict:
    scenario, proposals = state["scenario"], state["proposals"]
    options = build_plans(scenario, proposals)
    return {"result": CoordinatorResult(
        scenario=scenario,
        proposals=proposals,
        options=options,
        baseline=simulate(scenario, policy="baseline"),
        recommended=options[0].name if options else "Baseline",  # STUB: Friday, Claude picks and explains
        explanation="[stub] The first plan is always picked for now.",
    )}
