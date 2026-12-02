from agents.graph import graph


def test_full_flow():
    state = graph.invoke({"question": "What if demand rises 30%?", "mode": "coordinated"})
    result = state["result"]
    assert [p.agent.value for p in result.proposals] == ["demand", "inventory", "procurement", "production"]
    assert result.recommended in [o.name for o in result.options]
