import anthropic
import pytest

from agents import explain


@pytest.fixture(autouse=True)
def no_claude_in_tests(monkeypatch):
    """Tests stay free and work offline: explain() always uses the fallback sentence."""
    def offline(goal, facts):
        raise anthropic.AnthropicError("Claude is switched off in tests")
    monkeypatch.setattr(explain, "_ask_claude", offline)
