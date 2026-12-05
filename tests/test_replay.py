"""Tests for the live mode replay (Person 4)."""

from tools.replay import replay_frames
from tools.supplier_risk import supplier_risk


def test_weeks_go_forward_and_end_today():
    frames = replay_frames()
    weeks = [f["week"] for f in frames]
    assert len(frames) >= 2 and weeks == sorted(set(weeks))
    today = sorted(r["Supplier"] for r in supplier_risk())
    assert [r["Supplier"] for r in frames[-1]["rows"]] == today       # last frame = what Home shows today


def test_replay_starts_calm_then_the_alert_fires():
    frames = replay_frames()
    hits = [i for i, f in enumerate(frames) if f["alert"]]
    if not hits:  # no supplier turned HIGH in the last half year: nothing to stop at
        return
    first = hits[0]
    assert first >= 1 and not any(f["alert"] for f in frames[:first])  # calm weeks before the alert
    alert, rows = frames[first]["alert"], frames[first]["rows"]
    high = {r["Supplier"] for r in rows if r["RiskLevel"] == "HIGH"}
    assert alert.scenario.delayed_supplier in high                    # the alert names the slow supplier