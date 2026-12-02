"""P2 (Jamil) - demand forecast behind tools.interfaces.forecast().

Two models:
    naive    same week last year, band = +/- z * std(year-over-year change)
    prophet  trend + yearly seasonality + IsHoliday / IsPromotion regressors, 80 % band

Public entry point: forecast_table(). It returns exactly the team contract
(see tools/interfaces.py):  WeekStart | Product | ForecastQuantity | Lower | Upper
The model that produced the numbers is in df.attrs["model"].
"""
from __future__ import annotations

import json
import logging
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MODEL_CHOICE_PATH = DATA_DIR / "forecast_model_choice.json"   # written later by the backtest

Z80 = 1.2816                 # Phi^-1(0.90): two-sided 80 % interval
MIN_WEEKS_FOR_PROPHET = 104  # 2 full years for yearly seasonality
DEFAULT_MODEL = "prophet_additive"
CONTRACT_COLUMNS = ["WeekStart", "Product", "ForecastQuantity", "Lower", "Upper"]

log = logging.getLogger(__name__)


# ---------- data ----------
def _demand() -> pd.DataFrame:
    from tools.interfaces import load_tables          # late import: avoids a circular import
    return load_tables()["customer_demand"]


def history(product: str, until: date | None = None) -> pd.DataFrame:
    """Regular weekly series for one product, columns demand / is_holiday / is_promotion.
    until: keep only weeks strictly before this date (used to forecast from a past week)."""
    d = _demand()
    d = d[d.Product == product]
    if d.empty:
        raise ValueError(f"unknown product: {product}")
    s = (d.assign(WeekStart=pd.to_datetime(d.WeekStart))
          .groupby("WeekStart")
          .agg(demand=("DemandQuantity", "sum"),
               is_holiday=("IsHoliday", "max"),
               is_promotion=("IsPromotion", "max"))
          .asfreq("W-MON"))
    s = s.fillna({"demand": 0, "is_holiday": 0, "is_promotion": 0}).astype(float)
    if until is not None:
        s = s[s.index < pd.Timestamp(until)]
    return s


def _future_weeks(s: pd.DataFrame, horizon: int, start_week: date | None) -> pd.DatetimeIndex:
    first = pd.Timestamp(start_week) if start_week else s.index.max() + pd.Timedelta(weeks=1)
    first = first - pd.Timedelta(days=first.weekday())  # snap to Monday
    return pd.date_range(first, periods=horizon, freq="W-MON")


# ---------- models (return yhat / yhat_lower / yhat_upper indexed by week, before uplift) ----------
def naive(s: pd.DataFrame, future: pd.DatetimeIndex) -> pd.DataFrame:
    y = s["demand"]
    # same week last year; go back 52, 104, ... weeks until the date is inside the history
    base = []
    for w in future:
        k = 1
        while w - pd.Timedelta(weeks=52 * k) > y.index.max():
            k += 1
        base.append(y.get(w - pd.Timedelta(weeks=52 * k), np.nan))
    base = np.array(base, dtype=float)
    base = np.where(np.isnan(base), y.tail(4).mean(), base)   # not enough history -> recent mean

    sd = y.diff(52).std()
    sd = y.std() if np.isnan(sd) else sd
    return pd.DataFrame({"yhat": base, "yhat_lower": base - Z80 * sd,
                         "yhat_upper": base + Z80 * sd}, index=future)


def prophet(s: pd.DataFrame, future: pd.DatetimeIndex, mode: str = "additive") -> pd.DataFrame:
    from prophet import Prophet
    logging.getLogger("cmdstanpy").disabled = True

    train = pd.DataFrame({"ds": s.index, "y": s["demand"].to_numpy(),
                          "is_holiday": s["is_holiday"].to_numpy(),
                          "is_promotion": s["is_promotion"].to_numpy()})
    m = Prophet(yearly_seasonality=True, weekly_seasonality=False, daily_seasonality=False,
                seasonality_mode=mode, interval_width=0.80)
    m.add_regressor("is_holiday")
    m.add_regressor("is_promotion")
    m.fit(train)

    # holidays recur in the same week every year; future promotions are unknown -> 0
    hol = [s["is_holiday"].get(w - pd.Timedelta(weeks=52), 0.0) for w in future]
    fc = m.predict(pd.DataFrame({"ds": future, "is_holiday": hol, "is_promotion": 0.0}))
    return pd.DataFrame({"yhat": fc["yhat"].to_numpy(), "yhat_lower": fc["yhat_lower"].to_numpy(),
                         "yhat_upper": fc["yhat_upper"].to_numpy()}, index=future)


# ---------- model choice ----------
def model_choice() -> dict[str, str]:
    """Best model per product, written by the backtest. No file yet -> Prophet additive."""
    try:
        return json.loads(MODEL_CHOICE_PATH.read_text())
    except FileNotFoundError:
        return {}


@lru_cache(maxsize=256)
def _raw_forecast(product: str, horizon: int, start_week: date | None) -> tuple[pd.DataFrame, str]:
    """Cached: Prophet is fitted once per (product, horizon, start week)."""
    s = history(product, until=start_week)
    future = _future_weeks(s, horizon, start_week)
    model = model_choice().get(product, DEFAULT_MODEL)
    if model != "naive" and len(s) >= MIN_WEEKS_FOR_PROPHET:
        try:
            return prophet(s, future, mode=model.removeprefix("prophet_")), model
        except Exception as e:                       # never break the agents
            log.warning("prophet failed for %s (%s), using naive", product, e)
    return naive(s, future), "naive"


# ---------- public ----------
def forecast_table(product: str, horizon_weeks: int = 12, uplift_pct: float = 0.0,
                   start_week: date | None = None) -> pd.DataFrame:
    """Team contract: WeekStart (date) | Product | ForecastQuantity | Lower | Upper (80 %).
    uplift_pct = 30.0 means +30 % on the forecast and both bounds."""
    raw, model = _raw_forecast(product, int(horizon_weeks), start_week)
    factor = 1 + uplift_pct / 100
    vals = (raw * factor).clip(lower=0).round().astype(int)
    out = pd.DataFrame({"WeekStart": raw.index.date, "Product": product,
                        "ForecastQuantity": vals["yhat"].to_numpy(),
                        "Lower": vals["yhat_lower"].to_numpy(),
                        "Upper": vals["yhat_upper"].to_numpy()})[CONTRACT_COLUMNS]
    out.attrs["model"] = model
    return out


if __name__ == "__main__":
    from tools.interfaces import load_tables
    for p in load_tables()["products"].Product:
        fc = forecast_table(p, 4, uplift_pct=30)
        print(f"{p}  model={fc.attrs['model']}")
        print(fc.to_string(index=False), "\n")
