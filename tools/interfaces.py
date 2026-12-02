"""
Tool functions the agents call. Signatures are FIXED (team contract).
Person 2 replaces the placeholder bodies with the real logic; the return
shapes must stay the same so agents and dashboard keep working.

load_tables() and bullwhip_ratio() are already real.
"""

from datetime import date
from pathlib import Path

import pandas as pd

from contracts.models import Action, Kpis, Scenario

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_CACHE: dict[str, pd.DataFrame] = {}


def load_tables() -> dict[str, pd.DataFrame]:
    """All CSVs from /data as DataFrames, keyed by file name without .csv."""
    if not _CACHE:
        for f in DATA_DIR.glob("*.csv"):
            _CACHE[f.stem] = pd.read_csv(f)
    return _CACHE


# ---------- Person 2: forecast & analytics ----------

def forecast(product: str, horizon_weeks: int = 12, uplift_pct: float = 0.0,
             start_week: date | None = None) -> pd.DataFrame:
    """Columns: WeekStart, Product, ForecastQuantity, Lower, Upper (80 % interval)."""
    d = load_tables()["customer_demand"]
    hist = d[d.Product == product].tail(8)
    level = hist.DemandQuantity.mean() * (1 + uplift_pct / 100)
    last = pd.to_datetime(hist.WeekStart.iloc[-1])
    weeks = pd.date_range(last + pd.Timedelta(weeks=1), periods=horizon_weeks, freq="W-MON")
    # PLACEHOLDER: flat forecast. Replace with Prophet / XGBoost.
    return pd.DataFrame({"WeekStart": weeks.date, "Product": product,
                         "ForecastQuantity": round(level), "Lower": round(level * 0.8),
                         "Upper": round(level * 1.2)})


def bullwhip_ratio(product: str | None = None, last_weeks: int = 52) -> pd.DataFrame:
    """Columns: Product, Level, BullwhipRatio  (Var(orders at level) / Var(customer demand))."""
    t = load_tables()
    d, o = t["customer_demand"], t["orders"]
    if product:
        d, o = d[d.Product == product], o[o.Product == product]
    rows = []
    for p, dp in d.groupby("Product"):
        var_d = dp.DemandQuantity.tail(last_weeks).var()
        for lvl, op in o[o.Product == p].groupby("Level"):
            rows.append({"Product": p, "Level": lvl,
                         "BullwhipRatio": round(op.OrderQuantity.tail(last_weeks).var() / var_d, 2)})
    return pd.DataFrame(rows)


def safety_stock(product: str, service_level: float = 0.95) -> dict:
    """Keys: SafetyStockQuantity, ReorderPoint, OrderUpToLevel."""
    # PLACEHOLDER: use SS = z * sqrt(LT*sd_d^2 + d^2*sd_LT^2)
    p = load_tables()["products"].set_index("Product").loc[product]
    ss = int(p.SafetyStockQuantity)
    return {"SafetyStockQuantity": ss, "ReorderPoint": ss * 3, "OrderUpToLevel": ss * 5}


def project_inventory(product: str, forecast_df: pd.DataFrame,
                      actions: list[Action] | None = None) -> pd.DataFrame:
    """Columns: WeekStart, Product, ProjectedStock, ShortageQuantity."""
    # PLACEHOLDER
    return forecast_df.assign(ProjectedStock=0, ShortageQuantity=0)[
        ["WeekStart", "Product", "ProjectedStock", "ShortageQuantity"]]


def simulate(scenario: Scenario, actions: list[Action] | None = None,
             policy: str = "baseline") -> Kpis:
    """policy = "baseline" (old naive ordering) | "coordinated" (our approach).
    Returns KPIs over the scenario horizon. The ONLY source of KPI numbers."""
    # PLACEHOLDER numbers so the dashboard can be built
    if policy == "baseline":
        return Kpis(service_level_pct=81.0, stockout_units=5200, avg_inventory_units=14100,
                    inventory_cost_eur=48200, purchase_cost_eur=612000, bullwhip_ratio=8.7)
    return Kpis(service_level_pct=96.0, stockout_units=700, avg_inventory_units=9800,
                inventory_cost_eur=33500, purchase_cost_eur=640000, bullwhip_ratio=2.1)


# ---------- Person 1: SAP layer (agents call these, they hit the mock S/4HANA) ----------

def get_suppliers(product: str) -> pd.DataFrame:
    """Columns as in suppliers.csv. Later: GET from the mock S/4HANA."""
    s = load_tables()["suppliers"]
    return s[s.Product == product]


def capacity(product: str) -> dict:
    """Keys: WeeklyProductionCapacity, OvertimeCapacity, OvertimeCostPerUnit."""
    p = load_tables()["products"].set_index("Product").loc[product]
    return {k: float(p[k]) for k in ["WeeklyProductionCapacity", "OvertimeCapacity", "OvertimeCostPerUnit"]}


def create_purchase_requisition(actions: list[Action]) -> dict:
    """POSTs to the mock S/4HANA purchase requisition API, returns the SAP response."""
    raise NotImplementedError("Person 1: call sap_mock POST A_PurchaseRequisitionHeader")
