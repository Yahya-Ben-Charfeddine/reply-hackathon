"""
Live mode (Person 4): replay the last weeks as the system saw them.

Each week only uses what was known in that week (tools.supplier_risk looks at as_of, never later),
so the replay shows when the alert would really have fired.

    replay_frames()  -> one dict per week, oldest first:
                        {"week": Timestamp, "rows": [supplier_risk row, ...], "alert": Alert | None}

The replay starts CALM_WEEKS before the latest week a supplier turned HIGH, and ends today.
"""

from __future__ import annotations

import pandas as pd

from tools.supplier_risk import _deliveries, _week, supplier_alerts, supplier_risk

LOOKBACK_WEEKS = 26   # how far back to look for the latest alert
CALM_WEEKS = 4        # weeks shown before the alert fires
NO_ALERT_WEEKS = 8    # replay length when nothing fired in the lookback


def _high(rows: list[dict]) -> set[str]:
    return {r["Supplier"] for r in rows if r["RiskLevel"] == "HIGH"}


def replay_weeks(calm_weeks: int = CALM_WEEKS, lookback: int = LOOKBACK_WEEKS) -> list[pd.Timestamp]:
    """The weeks to play: from a few calm weeks before the latest new alert up to today."""
    today = _week(None, _deliveries())
    weeks = [today - pd.Timedelta(weeks=k) for k in range(lookback, -1, -1)]
    high = [_high(supplier_risk(w)) for w in weeks]
    turned = [i for i in range(1, len(weeks)) if high[i] - high[i - 1]]  # a supplier became HIGH that week
    first = max(0, turned[-1] - calm_weeks) if turned else len(weeks) - NO_ALERT_WEEKS
    return weeks[first:]


def replay_frames(calm_weeks: int = CALM_WEEKS, lookback: int = LOOKBACK_WEEKS) -> list[dict]:
    frames = []
    for week in replay_weeks(calm_weeks, lookback):
        alerts = supplier_alerts(week)
        frames.append({
            "week": week,
            "rows": sorted(supplier_risk(week), key=lambda r: r["Supplier"]),  # fixed order, rows don't jump
            "alert": alerts[0] if alerts else None,
        })
    return frames