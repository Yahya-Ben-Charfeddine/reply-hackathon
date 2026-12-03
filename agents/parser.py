"""First step of the graph: Claude turns the planner's question into a Scenario."""

import anthropic
from dotenv import load_dotenv

from agents.state import State
from contracts.models import Scenario
from tools.interfaces import load_tables

load_dotenv()

PROMPT = """You turn a supply chain planner's what-if question into a Scenario.
The question can be in any language. Only use what the planner says; never invent a change.

Fields:
- name: short English title for the scenario
- products: product codes from the list below. Empty list = all products, also when no product is named.
- demand_uplift_pct: demand change in percent. +30% is 30, a 10% drop is -10, "doubles" is 100, no change is 0. If the planner gives no amount ("rises", "goes up a lot"), use 0. Never guess an amount.
- uplift_weeks: how long the demand change lasts. 1 month = 4 weeks, 3 months = 12. If demand changes but no duration is given, use 12. If demand doesn't change, use 0.
- delayed_supplier: supplier code from the list below, or null if no supplier is late.
- supplier_delay_weeks: how late the supplier is. If a supplier is late but no duration is given, use 4.
- start_week: a Monday, only if the planner says when it starts, otherwise null. The current week starts on {current_week}.

If the planner names a product or supplier that is not in the lists, copy the name exactly as written instead of guessing a code.

Products:
{products}

Suppliers:
{suppliers}"""


class QuestionError(ValueError):
    """The question can't be turned into a scenario. The message can be shown to the planner."""


def ask_claude(question: str) -> Scenario:
    tables = load_tables()
    products = tables["products"][["Product", "ProductDescription"]]
    suppliers = tables["suppliers"][["Supplier", "SupplierName"]].drop_duplicates()

    response = anthropic.Anthropic().beta.messages.parse(
        model="claude-opus-5-5",
        max_tokens=16000,
        output_config={"effort": "low"},  # a simple task, so keep it fast
        system=PROMPT.format(
            current_week=tables["customer_demand"].WeekStart.max(),
            products=products.to_csv(index=False),
            suppliers=suppliers.to_csv(index=False),
        ),
        messages=[{"role": "user", "content": question}],
        output_format=Scenario,  # the empty form Claude has to fill in
        # If the model declines a request, another Claude model answers instead
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.parsed_output is None:
        raise QuestionError("Claude could not read this question. Please rephrase it.")
    return response.parsed_output


def check(scenario: Scenario) -> None:
    """Claude can make mistakes, so check its answer against the real data."""
    tables = load_tables()
    unknown = set(scenario.products) - set(tables["products"].Product)
    if unknown:
        raise QuestionError(f"Unknown product: {', '.join(sorted(unknown))}")
    if scenario.delayed_supplier and scenario.delayed_supplier not in set(tables["suppliers"].Supplier):
        raise QuestionError(f"Unknown supplier: {scenario.delayed_supplier}")
    if not scenario.demand_uplift_pct and not scenario.delayed_supplier:
        raise QuestionError(
            "Please say how much demand changes or which supplier is late, for example: "
            "'What if cement demand rises 30%?' or 'What if SUP-100 is 4 weeks late?'"
        )


def parse_question(state: State) -> dict:
    scenario = ask_claude(state["question"])
    check(scenario)
    return {"scenario": scenario}
