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

from ui.style import apply_style, html, loading  # noqa: E402
from ui.warmup import wait_for_agents  # noqa: E402

apply_style("Scenario")  # must be the first Streamlit call

html('<div class="eyebrow">Step 3 · Plan together</div>')
st.title("Ask the agents")
st.caption("Ask what happens if demand changes or a supplier is late. "
           "The agents work out plans, the simulation tests them, and you decide.")

with loading("Waking up the agents"):  # only visible right after the app starts
    wait_for_agents()
    import anthropic

    from agents.checker import TARGET_SERVICE_LEVEL
    from agents.parser import QuestionError
    from agents.trigger import run
    from tools.interfaces import load_tables
    from ui import planner

st.markdown(planner.CSS, unsafe_allow_html=True)

EXAMPLES = [
    "What if cement demand rises 30% for 12 weeks?",
    "What if SUP-100 is 4 weeks late?",
    "What if demand rises 60% for 12 weeks and SUP-100 is 8 weeks late?",
]
# After this step ... the planner reads this while waiting
NEXT = {
    "start": "Reading your question",
    "parser": "The Demand agent is forecasting",
    "demand": "The Inventory agent is checking the stock",
    "inventory": "The Procurement agent is looking for suppliers",
    "procurement": "The Production agent is checking the plant",
    "production": "Testing the plans, week by week",
    "plan_builder": "The Coordinator is comparing the plans",
}
tables = load_tables()
PRODUCT_NAMES = tables["products"].set_index("Product").ProductDescription.to_dict()
SUPPLIER_NAMES = tables["suppliers"].drop_duplicates("Supplier").set_index("Supplier").SupplierName.to_dict()


def show_step(step: str, output: dict) -> None:
    """Draw what one step wrote on the whiteboard."""
    if step == "parser":
        planner.show_scenario(output["scenario"], PRODUCT_NAMES, SUPPLIER_NAMES)
    for proposal in output.get("proposals", []):
        planner.show_proposal(proposal)
    if output.get("missing_units"):
        best = max(option.kpis.service_level_pct for option in output["options"])
        planner.show_second_round(best, output["missing_units"], PRODUCT_NAMES, TARGET_SERVICE_LEVEL)
    if "result" in output:
        show_result(output["result"])


def show_result(result) -> None:
    planner.show_recommendation(result)
    st.markdown("#### Compare the plans")
    st.caption(f"Calculated by simulating 26 weeks. Target: {TARGET_SERVICE_LEVEL}% of demand delivered on time.")
    planner.show_plans(result, TARGET_SERVICE_LEVEL)
    with st.expander("What each plan does"):
        st.dataframe(
            [{"Plan": option.name, "Week": a.week, "Action": a.type.value.replace("_", " ").capitalize(),
              "Product": PRODUCT_NAMES.get(a.product, a.product), "Quantity": a.quantity,
              "From": SUPPLIER_NAMES.get(a.supplier, a.supplier) or "Own plant"}
             for option in result.options for a in option.actions],
            hide_index=True, width="stretch",
        )


def answer(question: str) -> None:
    """Start the agents and draw every step as soon as it is finished."""
    st.session_state.pop("answer", None)
    planner.show_trigger(question)
    if not os.getenv("ANTHROPIC_API_KEY"):
        st.error("The question can't be read: ANTHROPIC_API_KEY is missing in the .env file.")
        return

    messages, status = st.container(), st.empty()
    status.markdown(planner.working(NEXT["start"]), unsafe_allow_html=True)
    steps = []
    try:
        for step, output in run(question):
            # Keep only what the page draws, not the big forecast tables
            output = {k: v for k, v in output.items() if k not in ("forecasts", "projections")}
            steps.append((step, output))
            with messages:
                show_step(step, output)
            waiting = NEXT["inventory"] if output.get("missing_units") else NEXT.get(step)
            if waiting:
                status.markdown(planner.working(waiting), unsafe_allow_html=True)
        st.session_state["answer"] = (question, steps)  # still there after visiting another page
    except QuestionError as error:
        st.warning(str(error))
    except anthropic.AnthropicError:
        st.error("Claude can't be reached. Please check the internet connection and the API key, then try again.")
    finally:
        status.empty()


# --- The question ------------------------------------------------------------------------
with st.container(key="question_box"):
    question = st.chat_input("Type your question, for example: What if cement demand rises 30%?")
with st.container(key="examples", horizontal=True):
    for example in EXAMPLES:
        if st.button(example):
            question = example

# --- The answer --------------------------------------------------------------------------
area = st.empty()
if question:
    time.sleep(0.1)  # gives the browser time to remove the old answer before the new one starts
with area.container():
    if question:
        answer(question)
    elif "answer" in st.session_state:
        asked, steps = st.session_state["answer"]
        planner.show_trigger(asked)
        for step, output in steps:
            show_step(step, output)
