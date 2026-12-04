"""Demand agent ("Demand Intelligence"), P2 (Jamil).

Goal: give an accurate forecast and warn about uncertain products.

Every number comes from the tools, never from the LLM:
    forecast()          the forecast per product, with the scenario's uplift (tools/forecast.py)
    flag_products()     rising and uncertain products (forecast vs last year, width of the 80 % band)
    demand_signal()     what the latest weeks really were: real demand, promotion, spike or bullwhip
    model_choice()      the backtest error (WAPE) of each product's model -> confidence
Claude only turns these facts into a sentence (agents/explain.py), with a plain fallback.

Test it alone (no API key needed):
    python -m agents.demand
"""

from __future__ import annotations

import pandas as pd

from agents.explain import explain
from agents.state import State
from contracts.models import AgentName, AgentProposal
from tools.demand_signal import demand_signal
from tools.forecast import flag_products, model_choice
from tools.interfaces import forecast, load_tables

GOAL = "Give an accurate forecast and warn about uncertain products"
DEFAULT_HORIZON = 12
FLAG_HORIZON = 12


def _signal_week(scenario) -> str | None:
    """Check the last week before the scenario starts (None = last week with data)."""
    if scenario.start_week is None:
        return None
    return (pd.Timestamp(scenario.start_week) - pd.Timedelta(weeks=1)).date().isoformat()


def demand_facts(state: State) -> tuple[dict, dict[str, pd.DataFrame]]:
    """All numbers the agent talks about, plus the forecasts it passes on. No AI here."""
    scenario = state["scenario"]
    all_products = list(load_tables()["products"].Product)
    products = scenario.products or all_products
    horizon = scenario.uplift_weeks or DEFAULT_HORIZON

    forecasts = {p: forecast(p, horizon, scenario.demand_uplift_pct, scenario.start_week) for p in products}

    # flags are relative to the whole range of products, so compute them for all, then keep ours
    flags = flag_products(FLAG_HORIZON).set_index("Product").loc[products]
    choice = model_choice()
    as_of = _signal_week(scenario)

    per_product = []
    for p in products:
        fc, f = forecasts[p], flags.loc[p]
        sig = demand_signal(p, as_of)
        per_product.append({
            "product": p,
            "forecast_total_units": int(fc.ForecastQuantity.sum()),
            "forecast_weeks": len(fc),
            "first_week": fc.WeekStart.iloc[0],
            "range_80pct_units": [int(fc.Lower.sum()), int(fc.Upper.sum())],
            "growth_vs_last_year_pct": None if pd.isna(f.GrowthPct) else float(f.GrowthPct),
            "uncertainty_pct_of_normal_week": float(f.UncertaintyPct),
            "rising": bool(f.Increasing),
            "uncertain": bool(f.Uncertain),
            "signal": sig["Signal"],
            "signal_reason": sig["Reason"],
            "model": fc.attrs.get("model"),
            "backtest_wape_pct": round(100 * choice.get(p, {}).get("wape", float("nan")), 1)
                                 if p in choice else None,
        })

    facts = {
        "scenario_uplift_pct": scenario.demand_uplift_pct,
        "horizon_weeks": horizon,
        "products": per_product,
        "rising_products": [r["product"] for r in per_product if r["rising"]],
        "uncertain_products": [r["product"] for r in per_product if r["uncertain"]],
        "real_demand_signals": [r["product"] for r in per_product if r["signal"] == "REAL_DEMAND"],
        "bullwhip_signals": [r["product"] for r in per_product if r["signal"] == "ORDER_AMPLIFICATION"],
    }
    if state.get("alert_reason"):
        facts["alert_reason"] = state["alert_reason"]
    return facts, forecasts


def summary_sentence(facts: dict) -> str:
    """Plain sentence with the real numbers, used when Claude is not available."""
    rows = facts["products"]
    total = sum(r["forecast_total_units"] for r in rows)
    names = ", ".join(r["product"] for r in rows) if len(rows) <= 3 else f"{len(rows)} products"
    uplift = f" incl. the +{facts['scenario_uplift_pct']:g} % scenario" if facts["scenario_uplift_pct"] else ""
    parts = [f"Forecast for {names}: {total:,} units over {facts['horizon_weeks']} weeks{uplift}."]
    if facts["real_demand_signals"]:
        parts.append(f"Real demand increase seen for {', '.join(facts['real_demand_signals'])}.")
    if facts["bullwhip_signals"]:
        parts.append(f"Orders for {', '.join(facts['bullwhip_signals'])} are amplified "
                     f"(bullwhip), customer demand is normal.")
    if facts["uncertain_products"]:
        parts.append(f"Most uncertain: {', '.join(facts['uncertain_products'])}.")
    return " ".join(parts)


def confidence_score(facts: dict) -> float:
    """1 - backtest error, lower for every uncertain product or unresolved spike. Between 0.5 and 0.95."""
    wapes = [r["backtest_wape_pct"] for r in facts["products"] if r["backtest_wape_pct"] is not None]
    base = 1 - (sum(wapes) / len(wapes) / 100 if wapes else 0.2)
    penalty = 0.05 * len(facts["uncertain_products"]) + 0.03 * sum(r["signal"] == "WATCH" for r in facts["products"])
    return round(min(0.95, max(0.5, base - penalty)), 2)


def demand_agent(state: State) -> dict:
    facts, forecasts = demand_facts(state)
    fallback = summary_sentence(facts)
    text = explain(goal=GOAL, facts=facts, fallback=fallback)
    proposal = AgentProposal(
        agent=AgentName.DEMAND,
        summary=text.summary,
        rationale=text.rationale,
        confidence=confidence_score(facts),
    )
    return {"forecasts": forecasts, "proposals": [proposal]}


if __name__ == "__main__":
    from contracts.models import Scenario

    state = {"scenario": Scenario(products=["CEM-1001"], demand_uplift_pct=30, uplift_weeks=12,
                                  delayed_supplier="SUP-100", supplier_delay_weeks=4)}
    out = demand_agent(state)
    print(out["proposals"][0])
    print(out["forecasts"]["CEM-1001"].head())
