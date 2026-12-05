"""The Inventory agent as a step in the graph."""

from agents import inventory_agent as module
from agents.explain import Explanation
from agents.inventory_agent import inventory_agent, run_inventory_agent
from contracts.models import Scenario
from tools.interfaces import forecast

SCENARIO = Scenario(products=["CEM-1001", "ADH-1007"], delayed_supplier="SUP-100", supplier_delay_weeks=8,
                    demand_uplift_pct=60, uplift_weeks=12)


def test_step_gives_numbers_to_the_next_agents_and_keeps_its_actions(monkeypatch):
    seen = {}

    def fake_explain(goal, facts, fallback):
        seen.update(facts)
        return Explanation(summary="From Claude", rationale="Why")
    monkeypatch.setattr(module, "explain", fake_explain)

    forecasts = {p: forecast(p, 12, 60) for p in SCENARIO.products}
    output = inventory_agent({"scenario": SCENARIO, "forecasts": forecasts})
    proposal = output["proposals"][0]
    assert list(output["projections"]) == SCENARIO.products
    assert proposal.summary == "From Claude"
    assert proposal.actions == run_inventory_agent(SCENARIO, forecasts).actions

    # Week numbers count from 1 and match the dates in the stock table
    for row in seen["products"]:
        table = output["projections"][row["product"]]
        if row["first_shortage_week"]:
            assert table.ShortageQuantity.iloc[int(row["first_shortage_week"]) - 1] > 0
