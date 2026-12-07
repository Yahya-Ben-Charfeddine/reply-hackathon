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


@pytest.fixture(autouse=True)
def empty_sap(monkeypatch, tmp_path):
    """Every test starts with an empty practice SAP (no requisitions from the demo or other tests)."""
    from sap_mock import client, server
    monkeypatch.setattr(server, "PR_STORE", tmp_path / "purchase_requisitions.json")
    monkeypatch.setenv("SAP_MOCK_URL", "http://127.0.0.1:9")  # no server there: the mock runs in-process
    monkeypatch.setattr(client, "_client", None)
