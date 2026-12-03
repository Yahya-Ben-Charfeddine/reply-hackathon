"""
Supplier risk signal (P1): is a supplier's delivery getting worse?

Looks only at what was known in the week `as_of` (no peeking into the future):
  - deliveries that already arrived, and
  - open orders that are past their planned week (overdue = late, even before they arrive).

Compares the last `window_weeks` with the year before:
  recent average delay vs. normal average delay, and the share of late deliveries.

    supplier_risk(as_of)    -> one dict per supplier, for the agent and the dashboard
    supplier_alerts(as_of)  -> list[Alert] for suppliers at HIGH risk, ready for agents.trigger.run()
"""

import math
from datetime import date

import pandas as pd

from contracts.models import Alert, Scenario
from tools.interfaces import load_tables

WINDOW_WEEKS = 8       # "recent"
BASELINE_WEEKS = 52    # "normal" = the year before the recent window
MIN_RECENT = 3         # fewer recent deliveries than this -> not enough evidence

# HIGH: clearly worse than normal. MEDIUM: worth watching.
HIGH = {"extra_delay": 0.75, "min_delay": 1.0, "late_share": 0.5}
MEDIUM = {"extra_delay": 0.4, "late_share": 0.35}


def _week(as_of: date | str | None, deliveries: pd.DataFrame) -> pd.Timestamp:
    if as_of is None:
        return deliveries.PlannedDeliveryWeek.max() if deliveries.ActualDeliveryWeek.isna().all() \
            else max(deliveries.ActualDeliveryWeek.max(), deliveries.OrderWeek.max())
    return pd.Timestamp(as_of)


def _deliveries() -> pd.DataFrame:
    d = load_tables()["supplier_deliveries"].copy()
    for c in ["OrderWeek", "PlannedDeliveryWeek", "ActualDeliveryWeek"]:
        d[c] = pd.to_datetime(d[c])
    return d


def supplier_risk(as_of: date | str | None = None, window_weeks: int = WINDOW_WEEKS) -> list[dict]:
    """One row per supplier, sorted HIGH first:
    Supplier, SupplierName, AsOf, RecentDeliveries, OverdueOrders, RecentAvgDelayWeeks,
    NormalAvgDelayWeeks, RecentLateShare, MaxRecentDelayWeeks, RiskLevel, Reason"""
    t = load_tables()
    d = _deliveries()
    week = _week(as_of, d)
    names = t["suppliers"].drop_duplicates("Supplier").set_index("Supplier").SupplierName
    window_start = week - pd.Timedelta(weeks=window_weeks)
    baseline_start = window_start - pd.Timedelta(weeks=BASELINE_WEEKS)

    rows = []
    for supplier, g in d[d.OrderWeek <= week].groupby("Supplier"):
        arrived = g[g.ActualDeliveryWeek.notna() & (g.ActualDeliveryWeek <= week)]
        recent = arrived[arrived.ActualDeliveryWeek > window_start]
        normal = arrived[(arrived.ActualDeliveryWeek <= window_start) & (arrived.ActualDeliveryWeek > baseline_start)]
        overdue = g[(g.PlannedDeliveryWeek < week) & ~(g.ActualDeliveryWeek.notna() & (g.ActualDeliveryWeek <= week))]
        overdue_delays = ((week - overdue.PlannedDeliveryWeek).dt.days // 7).tolist()

        delays = recent.DelayWeeks.tolist() + overdue_delays
        recent_avg = sum(delays) / len(delays) if delays else 0.0
        normal_avg = float(normal.DelayWeeks.mean()) if len(normal) else 0.0
        late_share = sum(x > 0 for x in delays) / len(delays) if delays else 0.0
        extra = recent_avg - normal_avg

        if len(delays) < MIN_RECENT:
            level, reason = "LOW", "not enough recent deliveries to judge"
        elif extra >= HIGH["extra_delay"] and recent_avg >= HIGH["min_delay"] and late_share >= HIGH["late_share"]:
            level = "HIGH"
            reason = (f"deliveries are getting later: {recent_avg:.1f} weeks late on average in the last "
                      f"{window_weeks} weeks (normally {normal_avg:.1f}), {late_share:.0%} of them late")
        elif extra >= MEDIUM["extra_delay"] and late_share >= MEDIUM["late_share"]:
            level = "MEDIUM"
            reason = f"slightly later than usual: {recent_avg:.1f} vs {normal_avg:.1f} weeks"
        else:
            level, reason = "LOW", "delivering as usual"

        rows.append({
            "Supplier": supplier, "SupplierName": names.get(supplier, supplier), "AsOf": week.date().isoformat(),
            "RecentDeliveries": len(recent), "OverdueOrders": len(overdue),
            "RecentAvgDelayWeeks": round(recent_avg, 2), "NormalAvgDelayWeeks": round(normal_avg, 2),
            "RecentLateShare": round(late_share, 2), "MaxRecentDelayWeeks": max(delays) if delays else 0,
            "RiskLevel": level, "Reason": reason,
        })
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    return sorted(rows, key=lambda r: (order[r["RiskLevel"]], -r["RecentAvgDelayWeeks"]))


def supplier_alerts(as_of: date | str | None = None, window_weeks: int = WINDOW_WEEKS) -> list[Alert]:
    """An Alert for every supplier at HIGH risk. The scenario: this supplier is late by the worst
    recent delay (at least 2 weeks), for all products it is the main supplier of."""
    sup = load_tables()["suppliers"]
    alerts = []
    for r in supplier_risk(as_of, window_weeks):
        if r["RiskLevel"] != "HIGH":
            continue
        products = sorted(sup[(sup.Supplier == r["Supplier"]) & sup.IsMainSupplier.astype(bool)].Product)
        delay = max(2, math.ceil(r["MaxRecentDelayWeeks"]))
        alerts.append(Alert(
            reason=f"{r['SupplierName']} ({r['Supplier']}): {r['Reason']}",
            scenario=Scenario(name=f"{r['Supplier']} delay", products=products,
                              delayed_supplier=r["Supplier"], supplier_delay_weeks=delay),
        ))
    return alerts
