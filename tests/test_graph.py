"""These tests never call Claude: ask_claude is replaced by a fixed answer."""

import pytest

from agents import parser
from agents.graph import graph
from contracts.models import Scenario


def run_with(monkeypatch, scenario: Scenario) -> dict:
    monkeypatch.setattr(parser, "ask_claude", lambda question: scenario)
    return graph.invoke({"question": "test", "mode": "coordinated"})


def test_full_flow(monkeypatch):
    state = run_with(monkeypatch, Scenario(products=["BRK-1003"], demand_uplift_pct=50, uplift_weeks=12))
    result = state["result"]
    assert list(state["forecasts"]) == ["BRK-1003"]
    assert [p.agent.value for p in result.proposals] == ["demand", "inventory", "procurement", "production"]
    assert result.recommended in [o.name for o in result.options]


@pytest.mark.parametrize("scenario", [
    Scenario(products=["WOOD-1"], demand_uplift_pct=30),
    Scenario(delayed_supplier="Supplier A", supplier_delay_weeks=4),
    Scenario(),  # nothing changes
])
def test_bad_scenarios_are_rejected(monkeypatch, scenario):
    with pytest.raises(parser.QuestionError):
        run_with(monkeypatch, scenario)
