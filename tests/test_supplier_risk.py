"""Supplier risk signal: finds the SUP-100 slowdown, raises no false alarm, never looks into the future."""

import pandas as pd

import tools.interfaces as ti
from agents.parser import check
from tools.supplier_risk import supplier_alerts, supplier_risk


def _levels(as_of=None):
    return {r["Supplier"]: r["RiskLevel"] for r in supplier_risk(as_of)}


def test_latest_week_flags_only_rheinkalk():
    assert _levels() == {"SUP-100": "HIGH", "SUP-200": "LOW", "SUP-300": "LOW"}


def test_no_alert_before_the_slowdown_shows():
    assert _levels("2026-09-28")["SUP-100"] != "HIGH"


def test_alert_is_ready_for_the_coordinator():
    alerts = supplier_alerts()
    assert len(alerts) == 1
    a = alerts[0]
    assert a.scenario.delayed_supplier == "SUP-100"
    assert a.scenario.supplier_delay_weeks >= 2
    assert set(a.scenario.products) == {"CEM-1001", "INS-1004", "ADH-1007"}
    assert "getting later" in a.reason
    check(a.scenario)  # the same check run(trigger) does


def test_never_uses_data_from_after_as_of(monkeypatch):
    as_of = "2026-11-02"
    with_future = supplier_risk(as_of)

    d = ti.load_tables()["supplier_deliveries"].copy()
    cut = pd.Timestamp(as_of)
    d = d[pd.to_datetime(d.OrderWeek) <= cut].copy()
    arrived_later = pd.to_datetime(d.ActualDeliveryWeek) > cut
    d.loc[arrived_later, ["ActualDeliveryWeek", "DelayWeeks"]] = [None, None]
    tables = dict(ti.load_tables(), supplier_deliveries=d)
    monkeypatch.setattr("tools.supplier_risk.load_tables", lambda: tables)

    assert supplier_risk(as_of) == with_future
