import pytest

from agents import parser
from agents.trigger import run
from contracts.models import Alert, Scenario

LATE_SUPPLIER = Scenario(products=["CEM-1001"], delayed_supplier="SUP-100", supplier_delay_weeks=4)


def test_question_goes_through_the_parser(monkeypatch):
    monkeypatch.setattr(parser, "ask_claude", lambda question: LATE_SUPPLIER)
    steps = [step for step, _ in run("What if SUP-100 is 4 weeks late?")]
    assert steps[:2] == ["parser", "demand"]
    assert steps[-1] == "coordinator"


def test_alert_skips_the_parser(monkeypatch):
    def not_allowed(question):
        raise AssertionError("an alert must not call Claude to read a question")
    monkeypatch.setattr(parser, "ask_claude", not_allowed)

    steps = list(run(Alert(reason="SUP-100 is getting later", scenario=LATE_SUPPLIER)))
    assert steps[0][0] == "demand"
    assert steps[-1][1]["result"].scenario == LATE_SUPPLIER


def test_alert_with_unknown_supplier_is_rejected():
    alert = Alert(reason="test", scenario=Scenario(delayed_supplier="SUP-999", supplier_delay_weeks=4))
    with pytest.raises(parser.QuestionError):
        list(run(alert))
