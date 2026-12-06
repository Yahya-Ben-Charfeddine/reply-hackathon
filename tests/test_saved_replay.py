"""The demo alert can be answered from the saved file (Person 4). No Claude, no internet."""

from contracts.models import Alert, CoordinatorResult, Kpis, Scenario
from ui.saved_answer import replay, save_answer, saved_steps, use_saved

LATE = Scenario(name="SUP-100 delay", products=["CEM-1001"], delayed_supplier="SUP-100", supplier_delay_weeks=2)
KPIS = Kpis(service_level_pct=100, stockout_units=0, avg_inventory_units=1, inventory_cost_eur=1,
            purchase_cost_eur=1, bullwhip_ratio=1)


def saved_file(tmp_path):
    alert = Alert(reason="Rheinkalk is getting slower", scenario=LATE)
    result = CoordinatorResult(scenario=LATE, proposals=[], options=[], baseline=KPIS, recommended="A", explanation="B")
    steps = [("alert", {"scenario": LATE}), ("demand", {"proposals": []}), ("coordinator", {"result": result})]
    return save_answer(alert, steps, tmp_path / "answer.json")


def test_the_saved_alert_is_found_without_its_alert_step(tmp_path):
    path = saved_file(tmp_path)
    same = Alert(reason="worded differently", scenario=LATE)
    steps = saved_steps(same, path)
    assert [step for step, _ in steps] == ["demand", "coordinator"]
    assert isinstance(steps[-1][1]["result"], CoordinatorResult)


def test_other_questions_still_run_live(tmp_path):
    path = saved_file(tmp_path)
    other = Alert(reason="x", scenario=LATE.model_copy(update={"delayed_supplier": "SUP-200"}))
    assert saved_steps(other, path) is None
    assert saved_steps("What if cement demand rises 30%?", path) is None
    assert saved_steps(Alert(reason="x", scenario=LATE), tmp_path / "missing.json") is None


def test_replay_gives_back_the_steps_in_order(tmp_path):
    steps = saved_steps(Alert(reason="x", scenario=LATE), saved_file(tmp_path))
    assert list(replay(steps, speed=0)) == steps


def test_switch_comes_from_the_env_file(monkeypatch):
    monkeypatch.setenv("DEMO_ANSWER", "saved")
    assert use_saved()
    monkeypatch.setenv("DEMO_ANSWER", "")
    assert not use_saved()