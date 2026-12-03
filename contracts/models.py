"""
Shared data contracts. Everyone imports from here; nobody redefines these.
Changing a field = tell the whole team first.
"""

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------- scenario the user asks about ----------

class Scenario(BaseModel):
    name: str = "Baseline"
    products: list[str] = Field(default_factory=list, description="Empty = all products")
    demand_uplift_pct: float = 0.0          # 30.0 = +30 %
    uplift_weeks: int = 0                   # how long the uplift lasts
    delayed_supplier: Optional[str] = None  # e.g. "SUP-100"
    supplier_delay_weeks: int = 0
    start_week: Optional[date] = None       # None = first week after history


class Alert(BaseModel):
    """Something the system noticed in the data. Starts the agents without a typed question."""
    reason: str = Field(description="One sentence for the planner: what was noticed")
    scenario: Scenario              # the values the agents should plan for


# ---------- actions an agent can propose ----------

class ActionType(str, Enum):
    PURCHASE = "PURCHASE"                # normal purchase requisition
    SWITCH_SUPPLIER = "SWITCH_SUPPLIER"  # buy from the alternative supplier
    EXPEDITE = "EXPEDITE"                # pay extra for faster delivery
    PRODUCE_OVERTIME = "PRODUCE_OVERTIME"
    PREBUILD = "PREBUILD"                # produce earlier to build stock
    HOLD = "HOLD"                        # deliberately do not order (anti-bullwhip)


class Action(BaseModel):
    type: ActionType
    product: str
    week: date
    quantity: int
    supplier: Optional[str] = None
    cost_eur: float = 0.0


class Kpis(BaseModel):
    service_level_pct: float        # share of demand delivered on time
    stockout_units: int
    avg_inventory_units: float
    inventory_cost_eur: float
    purchase_cost_eur: float
    bullwhip_ratio: float           # Var(orders) / Var(demand)


# ---------- agent outputs ----------

class AgentName(str, Enum):
    DEMAND = "demand"
    INVENTORY = "inventory"
    PROCUREMENT = "procurement"
    PRODUCTION = "production"
    COORDINATOR = "coordinator"


class AgentProposal(BaseModel):
    agent: AgentName
    summary: str = Field(description="One sentence, shown in the agent chat panel")
    actions: list[Action] = Field(default_factory=list)
    rationale: str = Field(description="Max 3 sentences, numbers come from tools")
    confidence: float = Field(ge=0, le=1)


class PlanOption(BaseModel):
    name: str                       # e.g. "A – alternative supplier"
    actions: list[Action]
    kpis: Kpis                      # always from simulate(), never from the LLM
    tradeoffs: str                  # 1–2 sentences


class CoordinatorResult(BaseModel):
    scenario: Scenario
    proposals: list[AgentProposal]  # everything the agents said (for the chat panel)
    options: list[PlanOption]       # 2–3 options
    baseline: Kpis                  # what happens with the old ordering approach
    recommended: str                # name of the recommended option
    explanation: str                # plain language, shown above the options
