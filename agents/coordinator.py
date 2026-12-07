"""Last step of the graph: Claude recommends one of the tested plans and explains why.

The math decides which plans are good enough, Claude weighs them, and the code checks its answer.
Every number comes from simulate(). If Claude is not available, the math picks the plan.
"""

import json
import logging

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from agents.checker import TARGET_SERVICE_LEVEL
from agents.state import State
from contracts.models import Action, ActionType, CoordinatorResult, Kpis, PlanOption
from tools.interfaces import simulate

load_dotenv()

PROMPT = """You are the Coordinator of a supply chain planning team for construction materials.
Your team tested several plans in a simulation. Recommend one to the human planner, who makes the final decision.

How to choose:
- Recommend a plan from "allowed_plans" only, and copy its name exactly.
  A plan missing from it is below the target, or another plan is at least as good on delivery, cost and calm orders.
- Every allowed plan is good enough on delivery, so a slightly higher percentage alone is not a reason.
  Weigh delivery, total cost and calm orders (a low bullwhip ratio) against each other.
- If a plan without extra actions does about as well as the others, prefer it: the simplest plan is the safest.
- If "target_reached" is false, say clearly that no plan reaches the target and this is the best one found.

How to write:
- Very short: the planner sees all numbers in a table next to your text, so use at most one number.
- Simple English for a planner, no technical terms. Never write "allowed": say "below the target" instead.
- Use only the numbers you are given, and never calculate, estimate or add new ones. You may round them.
- "baseline" is today's way of ordering. Use it to show what the plan improves.
- "already_ordered_in_sap" lists units ordered earlier that are still on the way. Every plan already counts them,
  so nothing is ordered twice. If it is not empty, say so briefly."""


class Tradeoff(BaseModel):
    plan: str = Field(description="Name of the plan, copied exactly")
    text: str = Field(description="Main advantage, but main disadvantage. At most 10 words, no numbers")


class Recommendation(BaseModel):
    recommended: str = Field(description="Name of the recommended plan, copied exactly from allowed_plans")
    explanation: str = Field(description="Why this plan, then its disadvantage. Exactly 2 short sentences, 35 words together")
    tradeoffs: list[Tradeoff] = Field(description="One entry for every plan, also the ones that are not allowed")


def total_cost(kpis: Kpis) -> float:
    return kpis.inventory_cost_eur + kpis.purchase_cost_eur


def beats(a: PlanOption, b: PlanOption) -> bool:
    """a is at least as good as b on delivery, total cost and calm orders, and better on one of them."""
    x, y = a.kpis, b.kpis
    at_least = (x.service_level_pct >= y.service_level_pct and total_cost(x) <= total_cost(y)
                and x.bullwhip_ratio <= y.bullwhip_ratio)
    better = (x.service_level_pct > y.service_level_pct or total_cost(x) < total_cost(y)
              or x.bullwhip_ratio < y.bullwhip_ratio)
    return at_least and better


def allowed_plans(options: list[PlanOption]) -> list[PlanOption]:
    """The plans that reach the target (if there are none: only the best one), minus the beaten ones:
    a plan that another plan beats on every number is never worth recommending."""
    good = [o for o in options if o.kpis.service_level_pct >= TARGET_SERVICE_LEVEL]
    good = good or [max(options, key=lambda o: o.kpis.service_level_pct)]
    return [o for o in good if not any(beats(other, o) for other in good)]


def _units(actions: list[Action], *types: ActionType) -> int:
    return sum(a.quantity for a in actions if a.type in types)


def _already_ordered(scenario) -> dict[str, int]:
    """{product: units} ordered earlier in SAP and still on the way (empty if none)."""
    from tools.interfaces import load_tables
    from tools.inventory import starting_position
    products = scenario.products or load_tables()["products"].Product.tolist()
    units = {p: int(sum(starting_position(p, scenario=scenario)["already_in_sap"].values())) for p in products}
    return {p: u for p, u in units.items() if u}


def facts_for_claude(state: State, baseline: Kpis) -> dict:
    """Everything Claude may talk about."""
    def numbers(kpis: Kpis) -> dict:
        return kpis.model_dump() | {"total_cost_eur": round(total_cost(kpis))}

    options = state["options"]
    allowed = allowed_plans(options)
    return {
        "scenario": state["scenario"].model_dump(mode="json"),
        "alert": state.get("alert_reason"),
        "target_on_time_pct": TARGET_SERVICE_LEVEL,
        "target_reached": allowed[0].kpis.service_level_pct >= TARGET_SERVICE_LEVEL,
        "allowed_plans": [o.name for o in allowed],
        "baseline": numbers(baseline),
        "plans": [{
            "name": o.name,
            "results": numbers(o.kpis),
            "extra_units_bought": _units(o.actions, ActionType.PURCHASE, ActionType.SWITCH_SUPPLIER, ActionType.EXPEDITE),
            "extra_units_produced": _units(o.actions, ActionType.PREBUILD, ActionType.PRODUCE_OVERTIME),
        } for o in options],
        # Texts of fake agents are left out: Claude would treat them as facts
        "already_ordered_in_sap": _already_ordered(state["scenario"]),
        "agents_said": [{"agent": p.agent.value, "summary": p.summary, "why": p.rationale}
                        for p in state["proposals"] if not p.summary.startswith("[stub]")],
    }


def _ask_claude(facts: dict) -> Recommendation | None:
    response = anthropic.Anthropic(timeout=40, max_retries=1).beta.messages.parse(
        model="claude-opus-5-5",
        max_tokens=16000,
        output_config={"effort": "low"},
        system=PROMPT,
        messages=[{"role": "user", "content": json.dumps(facts, default=str)}],
        output_format=Recommendation,
        # If the model declines a request, another Claude model answers instead
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    return response.parsed_output


def simple_recommendation(options: list[PlanOption], baseline: Kpis) -> Recommendation:
    """Without Claude: the cheapest plan that is good enough."""
    plan = min(allowed_plans(options), key=lambda o: total_cost(o.kpis))
    k = plan.kpis
    if k.service_level_pct >= TARGET_SERVICE_LEVEL:
        text = f"It is the cheapest plan that delivers at least {TARGET_SERVICE_LEVEL}% on time."
    else:
        text = f"No plan reaches {TARGET_SERVICE_LEVEL}% on time. This is the best one found."
    return Recommendation(
        recommended=plan.name,
        explanation=f"{text} It delivers {k.service_level_pct}% on time, compared with {baseline.service_level_pct}% "
                    f"for today's way of ordering, and costs €{total_cost(k):,.0f} in total.",
        tradeoffs=[Tradeoff(plan=o.name, text=f"{o.kpis.service_level_pct}% on time for €{total_cost(o.kpis):,.0f} in total.")
                   for o in options],
    )


def recommend(state: State, baseline: Kpis) -> Recommendation:
    """Ask Claude and check its answer. If it can't be used, the math decides."""
    options = state["options"]
    simple = simple_recommendation(options, baseline)
    try:
        answer = _ask_claude(facts_for_claude(state, baseline))
    except (anthropic.AnthropicError, TypeError) as error:  # TypeError: no API key found
        logging.warning("Claude is not available, the math picks the plan: %s", error)
        return simple
    if answer is None or answer.recommended not in [o.name for o in allowed_plans(options)]:
        logging.warning("Claude did not recommend an allowed plan, the math picks one: %s", answer)
        return simple
    return answer


def coordinator(state: State) -> dict:
    scenario, options = state["scenario"], state["options"]
    baseline = simulate(scenario, policy="baseline")
    advice = recommend(state, baseline)
    texts = {t.plan: t.text for t in advice.tradeoffs}
    return {"result": CoordinatorResult(
        scenario=scenario,
        proposals=state["proposals"],
        options=[o.model_copy(update={"tradeoffs": texts.get(o.name, "")}) for o in options],
        baseline=baseline,
        recommended=advice.recommended,
        explanation=advice.explanation,
    )}
