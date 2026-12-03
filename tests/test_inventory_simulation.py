"""Tests for safety_stock, project_inventory and simulate (Person 4)."""

from datetime import timedelta

import pandas as pd

from contracts.models import Action, ActionType, Kpis, Scenario
from tools.interfaces import load_tables, project_inventory, safety_stock, simulate
from tools.simulation import scenario_demand

CHALLENGE = Scenario(name="Challenge", demand_uplift_pct=30, uplift_weeks=12,
                     delayed_supplier="SUP-100", supplier_delay_weeks=4)


def test_safety_stock_keys_and_order():
    for p in load_tables()["products"].Product:
        s = safety_stock(p)
        assert set(s) == {"SafetyStockQuantity", "ReorderPoint", "OrderUpToLevel"}
        assert 0 < s["SafetyStockQuantity"] < s["ReorderPoint"] < s["OrderUpToLevel"]


def test_higher_service_level_needs_more_safety_stock():
    assert safety_stock("CEM-1001", 0.99)["SafetyStockQuantity"] > safety_stock("CEM-1001", 0.90)["SafetyStockQuantity"]


def test_project_inventory_shape_and_actions():
    demand = scenario_demand("CEM-1001", Scenario(demand_uplift_pct=30), horizon=12)
    fc = pd.DataFrame({"WeekStart": demand.index, "Product": "CEM-1001", "ForecastQuantity": demand.values})
    base = project_inventory("CEM-1001", fc)
    assert list(base.columns) == ["WeekStart", "Product", "ProjectedStock", "ShortageQuantity"]
    assert len(base) == 12 and (base.ProjectedStock >= 0).all()
    extra = [Action(type=ActionType.PRODUCE_OVERTIME, product="CEM-1001",
                    week=demand.index[0].date(), quantity=5000)]
    more = project_inventory("CEM-1001", fc, extra)
    assert more.ShortageQuantity.sum() <= base.ShortageQuantity.sum()
    assert more.ProjectedStock.iloc[0] == base.ProjectedStock.iloc[0] + 5000


def test_simulate_returns_kpis():
    k = simulate(Scenario(), policy="baseline")
    assert isinstance(k, Kpis) and 0 <= k.service_level_pct <= 100


def test_coordinated_beats_baseline_in_the_challenge():
    b = simulate(CHALLENGE, policy="baseline")
    c = simulate(CHALLENGE, policy="coordinated")
    assert c.bullwhip_ratio < b.bullwhip_ratio / 2
    assert c.stockout_units < b.stockout_units
    assert c.service_level_pct > b.service_level_pct
    assert c.inventory_cost_eur < b.inventory_cost_eur


def test_simulate_is_reproducible():
    assert simulate(CHALLENGE, policy="coordinated") == simulate(CHALLENGE, policy="coordinated")


def test_actions_change_the_result():
    sc = CHALLENGE.model_copy(update={"products": ["CEM-1001"]})
    start = scenario_demand("CEM-1001", sc).index[0].date()
    plan = [Action(type=ActionType.SWITCH_SUPPLIER, product="CEM-1001", week=start + timedelta(weeks=0),
                   quantity=8000, supplier="SUP-200")]
    assert simulate(sc, plan, "baseline").stockout_units < simulate(sc, None, "baseline").stockout_units