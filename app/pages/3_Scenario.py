"""Ask the agents a what-if question and compare their plans."""

import os
import sys
import time
from pathlib import Path

import streamlit as st

# Let this page import from the project root (agents/, tools/, ui/)
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.style import apply_style, loading, page_header  # noqa: E402
from ui.warmup import wait_for_agents  # noqa: E402

apply_style("Scenario")  # must be the first Streamlit call

page_header("Plan", "Ask the agents", "Ask what happens if demand changes or a supplier is late. "
            "The agents work out plans, the digital twin tests them, and you decide.", ("5 agents", "26 weeks simulated", "You approve"))

with loading("Waking up the agents", at_least=1.2):  # always seen on the first visit; longer right after the app starts
    wait_for_agents()
    import anthropic

    from agents.checker import TARGET_SERVICE_LEVEL
    from agents.parser import QuestionError
    from agents.trigger import run
    from contracts.models import Alert
    from tools.interfaces import load_tables
    from ui import planner
    from ui.approval import QUANTITY, show_decision
    from ui.saved_answer import replay, saved_steps, use_saved
st.markdown(planner.CSS, unsafe_allow_html=True)

EXAMPLES = [
    "What if cement demand rises 30% for 12 weeks?",
    "What if SUP-100 is 4 weeks late?",
    "What if demand rises 60% for 12 weeks and SUP-100 is 8 weeks late?",
]
# After this step ... the planner reads this while waiting
NEXT = {
    "start": "Reading your question",
    "parser": "The Demand Intelligence Agent is forecasting",
    "demand": "The Inventory Agent is checking the stock",
    "inventory": "The Supplier Agent is looking for suppliers",
    "procurement": "The Planning Agent is checking the plant",
    "production": "Testing the plans in the digital twin, week by week",
    "plan_builder": "The Coordinating Agent is comparing the plans",
}
tables = load_tables()
PRODUCT_NAMES = planner.short_names(tables["products"])
SUPPLIER_NAMES = tables["suppliers"].drop_duplicates("Supplier").set_index("Supplier").SupplierName.to_dict()


def show_step(step: str, output: dict) -> None:
    """Draw what one step wrote on the whiteboard."""
    if step == "parser":
        planner.show_scenario(output["scenario"], PRODUCT_NAMES, SUPPLIER_NAMES)
    if step == "alert":
        planner.show_scenario(output["scenario"], PRODUCT_NAMES, SUPPLIER_NAMES, label="Planning for")
    for proposal in output.get("proposals", []):
        planner.show_proposal(proposal, PRODUCT_NAMES)
    if output.get("missing_units"):
        best = max(option.kpis.service_level_pct for option in output["options"])
        planner.show_second_round(best, output["missing_units"], PRODUCT_NAMES, TARGET_SERVICE_LEVEL)
    if "result" in output:
        show_result(output["result"])


def show_result(result) -> None:
    planner.show_recommendation(result, PRODUCT_NAMES)
    planner.show_plans(result, TARGET_SERVICE_LEVEL)


def show_actions(result) -> None:
    with st.expander("What each plan orders and produces"):
        st.dataframe(
            [{"Plan": option.name, "Week": a.week, "Action": a.type.value.replace("_", " ").capitalize(),
              "Product": PRODUCT_NAMES.get(a.product, a.product), "Quantity": a.quantity,
              "From": SUPPLIER_NAMES.get(a.supplier, a.supplier) or "Own plant"}
             for option in result.options for a in option.actions],
            hide_index=True, width="stretch", column_config=QUANTITY,
        )


def answer(question: str | Alert) -> None:
    """Start the agents with a typed question or an alert, and draw every step as soon as it is finished."""
    for old in ("answer", "approved", "chosen_plan"):
        st.session_state.pop(old, None)
    if isinstance(question, Alert):  # the question types itself into the box, then the answer appears below
        typing_ms = planner.type_question(planner.alert_question(question, PRODUCT_NAMES, SUPPLIER_NAMES))
        st.markdown(f"<style>.st-key-answer_area {{ animation: msg-in .3s ease-out {typing_ms}ms both; }}</style>",
                    unsafe_allow_html=True)
    planner.show_trigger(question, PRODUCT_NAMES, SUPPLIER_NAMES)
    if isinstance(question, str) and not os.getenv("ANTHROPIC_API_KEY"):
        st.error("The question can't be read: ANTHROPIC_API_KEY is missing in the .env file.")
        return

    messages, status = st.container(), st.empty()
    status.markdown(planner.working(NEXT["start"]), unsafe_allow_html=True)
    steps = []
    if isinstance(question, Alert):  # nothing to read: the alert already knows the supplier and the delay
        steps.append(("alert", {"scenario": question.scenario}))
        with messages:
            show_step(*steps[0])
        status.markdown(planner.working(NEXT["parser"]), unsafe_allow_html=True)
    saved = saved_steps(question) if use_saved() else None  # DEMO_ANSWER=saved in .env: no Claude, no internet
    try:
        for step, output in (replay(saved) if saved else run(question)):
            # Keep only what the page draws, not the big forecast tables
            output = {k: v for k, v in output.items() if k not in ("forecasts", "projections")}
            steps.append((step, output))
            with messages:
                show_step(step, output)
            waiting = NEXT["inventory"] if output.get("missing_units") else NEXT.get(step)
            if waiting:
                status.markdown(planner.working(waiting), unsafe_allow_html=True)
    except QuestionError as error:
        st.warning(str(error))
    except anthropic.AnthropicError:
        st.error("Claude can't be reached. Please check the internet connection and the API key, then try again.")
    finally:
        status.empty()
    if steps and "result" in steps[-1][1]:
        st.session_state["answer"] = (question, steps)  # still there after visiting another page
        st.rerun()  # show it in the short form


def show_answer(question: str | Alert, steps: list) -> None:
    """The finished answer: result and decision first, the details folded below."""
    planner.show_trigger(question, PRODUCT_NAMES, SUPPLIER_NAMES)
    show_step(*steps[0])
    result = steps[-1][1]["result"]
    show_result(result)
    show_decision(result, PRODUCT_NAMES, SUPPLIER_NAMES, TARGET_SERVICE_LEVEL)
    show_actions(result)
    with st.expander("How the agents got there"):
        for step, output in steps[1:-1]:
            show_step(step, output)


# --- The question ------------------------------------------------------------------------
with st.container(key="question_box"):
    question = st.chat_input("Type your question, for example: What if cement demand rises 30%?")
with st.container(key="examples", horizontal=True):
    for example in EXAMPLES:
        if st.button(example):
            question = example
question = question or st.session_state.pop("alert", None)  # "Find a solution" on the Home page

# --- The answer --------------------------------------------------------------------------
area = st.empty()
if question:
    time.sleep(0.1)  # gives the browser time to remove the old answer before the new one starts
with area.container(key="answer_area"):
    if question:
        answer(question)
    elif "answer" in st.session_state:
        show_answer(*st.session_state["answer"])
