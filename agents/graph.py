"""The flowchart: which agent runs when."""

from langgraph.graph import END, START, StateGraph

from agents.checker import next_step, plan_builder
from agents.coordinator import coordinator
from agents.parser import parse_question
# When a real agent is ready, import it here instead of its stub.
from agents.demand import demand_agent
from agents.inventory_agent import inventory_agent
from agents.procurement import procurement_agent
from agents.production import production_agent
from agents.state import State


def first_step(state: State) -> str:
    """An alert already brings its scenario, so only a question needs the parser."""
    return "demand" if state.get("scenario") else "parser"


builder = StateGraph(State)

builder.add_node("parser", parse_question)
builder.add_node("demand", demand_agent)
builder.add_node("inventory", inventory_agent)
builder.add_node("procurement", procurement_agent)
builder.add_node("production", production_agent)
builder.add_node("plan_builder", plan_builder)
builder.add_node("coordinator", coordinator)

builder.add_conditional_edges(START, first_step, ["parser", "demand"])  # question or alert
builder.add_edge("parser", "demand")
builder.add_edge("demand", "inventory")
builder.add_edge("inventory", "procurement")
builder.add_edge("procurement", "production")
builder.add_edge("production", "plan_builder")
builder.add_conditional_edges("plan_builder", next_step, ["procurement", "coordinator"])  # round 2 or finish
builder.add_edge("coordinator", END)

graph = builder.compile()
