"""The flowchart: which agent runs when."""

from langgraph.graph import END, START, StateGraph

from agents.coordinator import coordinator
from agents.parser import parse_question
# When a real agent is ready, import it here instead of its stub.
from agents.stubs import demand_agent, inventory_agent, procurement_agent, production_agent
from agents.state import State

builder = StateGraph(State)

builder.add_node("parser", parse_question)
builder.add_node("demand", demand_agent)
builder.add_node("inventory", inventory_agent)
builder.add_node("procurement", procurement_agent)
builder.add_node("production", production_agent)
builder.add_node("coordinator", coordinator)

builder.add_edge(START, "parser")
builder.add_edge("parser", "demand")
builder.add_edge("demand", "inventory")
builder.add_edge("inventory", "procurement")
builder.add_edge("procurement", "production")
builder.add_edge("production", "coordinator")
builder.add_edge("coordinator", END)

graph = builder.compile()
