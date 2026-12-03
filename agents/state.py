"""The whiteboard: LangGraph passes this state from agent to agent."""

from operator import add
from typing import Annotated, Literal, TypedDict

import pandas as pd

from contracts.models import AgentProposal, CoordinatorResult, PlanOption, Scenario


class State(TypedDict, total=False):
    question: str                                   # what the planner typed (not set for an alert)
    alert_reason: str                               # what the system noticed (not set for a question)
    mode: Literal["isolated", "coordinated"]        # do the agents share information?
    scenario: Scenario                              # written by the parser, or given by the alert

    # Numbers one agent passes to the next, as {product: table}
    forecasts: dict[str, pd.DataFrame]              # demand agent, from forecast()
    projections: dict[str, pd.DataFrame]            # inventory agent, from project_inventory()

    proposals: Annotated[list[AgentProposal], add]  # each agent adds its own; "add" = append, don't replace
    # Written by the plan builder
    round: int                                      # 1 or 2
    options: list[PlanOption]                       # the tested plans
    missing_units: dict[str, int]                   # {product: units still missing}, empty = no further round

    result: CoordinatorResult                       # written by the coordinator at the end
