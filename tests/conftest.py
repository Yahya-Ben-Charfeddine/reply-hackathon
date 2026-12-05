import anthropic
import pytest

from agents import coordinator, explain


@pytest.fixture(autouse=True)
def no_claude_in_tests(monkeypatch):
    """Tests stay free and work offline: the agents use their fallback sentences."""
    def offline(*facts):
        raise anthropic.AnthropicError("Claude is switched off in tests")
    monkeypatch.setattr(explain, "_ask_claude", offline)
    monkeypatch.setattr(coordinator, "_ask_claude", offline)
