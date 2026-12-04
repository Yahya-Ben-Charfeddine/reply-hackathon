"""P2 demand signal check + Demand agent:  pytest -q tests/test_demand_signal.py"""

from agents.demand import demand_agent
from contracts.models import AgentName, Scenario
from tools.demand_signal import demand_alerts, demand_signal
from tools.forecast import history

P = "CEM-1001"


def _no_promo():
    return history(P)["is_promotion"] * 0


def test_last_week_is_normal():
    assert demand_signal(P)["Signal"] == "NORMAL"


def test_two_weeks_well_above_the_range_is_real_demand():
    y = history(P)["demand"].copy()
    y.iloc[-2:] *= 1.4
    s = demand_signal(P, demand=y, promotions=_no_promo())
    assert s["Signal"] == "REAL_DEMAND" and s["Alert"]
    assert s["WeeksAboveRange"] == 2 and s["ExcessPct"] > 20


def test_one_week_spike_is_only_watched():
    y = history(P)["demand"].copy()
    y.iloc[-1] *= 1.6
    assert demand_signal(P, demand=y, promotions=_no_promo())["Signal"] == "WATCH"


def test_spike_in_a_promotion_week_is_a_promotion():
    y = history(P)["demand"].copy()
    y.iloc[-1] *= 1.6
    promo = _no_promo()
    promo.iloc[-1] = 1
    assert demand_signal(P, demand=y, promotions=promo)["Signal"] == "PROMOTION"


def test_orders_far_above_normal_demand_is_bullwhip():
    y = history(P)["demand"]
    orders = y * 2.0                      # distributors order twice what customers buy
    s = demand_signal(P, demand=y.copy(), promotions=_no_promo(), orders=orders)
    assert s["Signal"] == "ORDER_AMPLIFICATION" and not s["Alert"]


def test_no_alert_in_the_real_data_last_week():
    assert demand_alerts() == []


def test_demand_agent_returns_forecasts_and_a_proposal():
    out = demand_agent({"scenario": Scenario(products=[P], demand_uplift_pct=30, uplift_weeks=12)})
    proposal = out["proposals"][0]
    assert proposal.agent == AgentName.DEMAND
    assert 0.5 <= proposal.confidence <= 0.95
    assert len(out["forecasts"][P]) == 12
    total = int(out["forecasts"][P].ForecastQuantity.sum())
    assert f"{total:,}" in proposal.summary      # tests run without Claude: the fallback carries the real total
