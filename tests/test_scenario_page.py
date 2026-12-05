"""The Scenario page: question in, agents' messages and plans out. Claude is replaced by a fixed answer."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from agents import parser
from contracts.models import Scenario

PAGE = str(Path(__file__).resolve().parents[1] / "app" / "pages" / "3_Scenario.py")


@pytest.fixture
def page(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    return AppTest.from_file(PAGE, default_timeout=120).run()


def _ask(page, monkeypatch, scenario):
    monkeypatch.setattr(parser, "ask_claude", lambda question: scenario)
    page.chat_input[0].set_value("What if <b>cement</b> is late?").run()
    assert not page.exception
    return "\n".join(m.value for m in page.markdown)


def test_question_shows_agents_and_plans(page, monkeypatch):
    scenario = Scenario(products=["CEM-1001"], delayed_supplier="SUP-100", supplier_delay_weeks=4)
    text = _ask(page, monkeypatch, scenario)
    for expected in ["I understood", "Demand agent", "Procurement agent", "Recommended plan", "Alternative supplier"]:
        assert expected in text
    assert "<b>cement</b>" not in text  # what the planner types is never run as HTML

    page.run()  # the answer stays on the page after a rerun
    assert "Recommended plan" in "\n".join(m.value for m in page.markdown)


def test_vague_question_shows_the_hint(page, monkeypatch):
    text = _ask(page, monkeypatch, Scenario())
    assert "Please say how much demand changes" in page.warning[0].value
    assert "Recommended plan" not in text


def test_missing_key_is_explained(page, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    page.chat_input[0].set_value("What if cement demand rises 30%?").run()
    assert "ANTHROPIC_API_KEY" in page.error[0].value


def test_agent_texts_are_easy_to_read():
    from ui.planner import with_names
    text = with_names("CEM-1001 runs out 2026-12-04: 24268 units, 4,000 from SUP-100", {"CEM-1001": "Cement"})
    assert text == "Cement runs out 4 Dec: 24,268 units, 4,000 from SUP-100"
