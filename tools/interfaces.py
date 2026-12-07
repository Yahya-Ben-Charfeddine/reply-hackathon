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
    """Columns: WeekStart, Product, ForecastQuantity, Lower, Upper (80 % interval).

    Prophet (or same-week-last-year as fallback), see tools/forecast.py.
    start_week: first forecast week; history from that week on is ignored (backtesting).
    The model used is in df.attrs["model"].
    """
    from tools.forecast import forecast_table
    return forecast_table(product, horizon_weeks, uplift_pct, start_week)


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
    """Keys: SafetyStockQuantity, ReorderPoint, OrderUpToLevel.

    SS = z * sqrt(LT*sd_d^2 + d^2*sd_LT^2), lead time variability from supplier_deliveries.csv.
    All inputs (z, d, sd_d, LT, sd_LT, ...): tools.inventory.safety_stock_details().
    """
    from tools.inventory import safety_stock_details
    d = safety_stock_details(product, service_level)
    return {k: d[k] for k in ("SafetyStockQuantity", "ReorderPoint", "OrderUpToLevel")}


def project_inventory(product: str, forecast_df: pd.DataFrame,
                      actions: list[Action] | None = None, scenario: Scenario | None = None) -> pd.DataFrame:
    """Columns: WeekStart, Product, ProjectedStock, ShortageQuantity.

    Manufacturer stock: last stock + open purchase orders + requisitions already in SAP + actions - forecast demand.
    scenario (optional): if it makes a supplier late, that supplier's SAP requisitions arrive later too.
    How each action type adds stock: tools.inventory.action_arrival().
    """
    from tools.inventory import project_inventory_table
    return project_inventory_table(product, forecast_df, actions, scenario)


def simulate(scenario: Scenario, actions: list[Action] | None = None,
             policy: str = "baseline") -> Kpis:
    """policy = "baseline" (old naive ordering) | "coordinated" (our approach).
    Returns KPIs over the scenario horizon. The ONLY source of KPI numbers.

    The digital twin: tools/simulation.py. Week-by-week traces per product:
    tools.simulation.simulate_detail(). Any demand series: tools.simulation.simulate_series().
    """
    from tools.simulation import run
    return run(scenario, actions, policy)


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
