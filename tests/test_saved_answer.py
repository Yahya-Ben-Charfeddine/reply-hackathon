"""A saved answer comes back exactly as it was, and the Scenario page can show it without Claude."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from agents.trigger import run
from contracts.models import CoordinatorResult
from tools.supplier_risk import supplier_alerts
from ui.saved_answer import load_answer, page_steps, save_answer

HOME = str(Path(__file__).resolve().parents[1] / "app" / "Home.py")


def test_saved_answer_is_shown_without_claude(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")  # Claude can't be reached: the texts use their fallback sentences
    alert = supplier_alerts()[0]
    steps = page_steps(alert, run(alert))
    path = save_answer(alert, steps, tmp_path / "answer.json")

    trigger, loaded = load_answer(path)
    assert trigger == alert and loaded == steps
    assert isinstance(loaded[-1][1]["result"], CoordinatorResult)

    page = AppTest.from_file(HOME, default_timeout=120).run()
    page.session_state["answer"] = (trigger, loaded)
    page.switch_page("pages/3_Scenario.py").run()
    assert not page.exception
    text = "\n".join(m.value for m in page.markdown)
    assert "Recommended plan" in text and "Planning for" in text
    assert page.button(key="approve")  # it can be approved like a fresh answer
