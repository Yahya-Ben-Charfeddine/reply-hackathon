"""After the agents: build the plans, check them, and ask for a second round if none is good enough. No AI here."""

from agents.plans import ROUND_2_TEMPLATES, TEMPLATES, build_plans
from agents.state import State
from contracts.models import PlanOption, Scenario
from tools.interfaces import simulate

TARGET_SERVICE_LEVEL = 95  # percent of customer demand delivered on time
MAX_ROUNDS = 2


def plan_builder(state: State) -> dict:
    scenario = state["scenario"]
    round_number = state.get("round", 0) + 1

    # The whiteboard keeps the proposals of both rounds. Use only the newest one of each agent.
    newest = {proposal.agent: proposal for proposal in state["proposals"]}
    templates = TEMPLATES if round_number == 1 else TEMPLATES | ROUND_2_TEMPLATES
    options = build_plans(scenario, list(newest.values()), templates)

    missing = {}  # empty = no further round
    if options and round_number < MAX_ROUNDS:
        best = max(options, key=lambda option: option.kpis.service_level_pct)
        if best.kpis.service_level_pct < TARGET_SERVICE_LEVEL:
            missing = count_missing_units(scenario, best, list(state["forecasts"]))
    return {"round": round_number, "options": options, "missing_units": missing}


def count_missing_units(scenario: Scenario, plan: PlanOption, products: list[str]) -> dict[str, int]:
    """simulate() gives one total, so ask it once per product."""
    missing = {}
    for product in products:
        kpis = simulate(
            scenario.model_copy(update={"products": [product]}),
            [action for action in plan.actions if action.product == product],
            policy="coordinated",
        )
        if kpis.stockout_units > 0:
            missing[product] = kpis.stockout_units
    return missing


def next_step(state: State) -> str:
    """The arrow after the plan builder: back to the agents, or on to the recommendation."""
    return "procurement" if state["missing_units"] else "coordinator"
