"""Last step of the graph: recommend one of the tested plans."""

from agents.state import State
from contracts.models import CoordinatorResult
from tools.interfaces import simulate


def coordinator(state: State) -> dict:
    scenario, options = state["scenario"], state["options"]
    return {"result": CoordinatorResult(
        scenario=scenario,
        proposals=state["proposals"],
        options=options,
        baseline=simulate(scenario, policy="baseline"),
        recommended=options[0].name if options else "Baseline",  # STUB: Friday, Claude picks and explains
        explanation="[stub] The first plan is always picked for now.",
    )}
