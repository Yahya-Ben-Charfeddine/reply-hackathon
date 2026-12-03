from agents.explain import explain


def test_fallback_when_claude_is_not_available():
    answer = explain(goal="test", facts={"shortage": 10}, fallback="10 units short.")
    assert answer.summary == "10 units short."
