"""P2 (Jamil) - demand forecast behind tools.interfaces.forecast().

Three models:
    naive                   same week last year, band = +/- z * std(year-over-year change)
    prophet_additive        trend + yearly seasonality + IsHoliday / IsPromotion, 80 % band
    prophet_multiplicative  same, but seasonality scales with the level

Which model each product uses, and how much its band is widened so it really covers
80 %, comes from the backtest (python -m tools.backtest -> data/forecast_model_choice.json).

Public:
    forecast_table()   the team contract: WeekStart | Product | ForecastQuantity | Lower | Upper
                       (model used in df.attrs["model"])
    flag_products()    rising and uncertain products, for the Demand agent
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
MODEL_CHOICE_PATH = DATA_DIR / "forecast_model_choice.json"   # written by tools/backtest.py

Z80 = 1.2816                 # Phi^-1(0.90): two-sided 80 % interval
MIN_WEEKS_FOR_PROPHET = 104  # 2 full years for yearly seasonality
MODELS = ("naive", "prophet_additive", "prophet_multiplicative")
DEFAULT_MODEL = "prophet_additive"
CONTRACT_COLUMNS = ["WeekStart", "Product", "ForecastQuantity", "Lower", "Upper"]

GROWTH_THRESHOLD_PCT = 10.0  # forecast > +10 % vs the same weeks last year            -> "increasing"
UNCERTAINTY_FACTOR = 1.15    # band > 1.15 x the median product's band (relative to size) -> "uncertain"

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


# ---------- models (yhat / yhat_lower / yhat_upper indexed by week, before uplift) ----------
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
    np.random.seed(0)                    # Prophet samples its band at random: same input -> same band
    fc = m.predict(pd.DataFrame({"ds": future, "is_holiday": hol, "is_promotion": 0.0}))
    return pd.DataFrame({"yhat": fc["yhat"].to_numpy(), "yhat_lower": fc["yhat_lower"].to_numpy(),
                         "yhat_upper": fc["yhat_upper"].to_numpy()}, index=future)


# ---------- model choice (from the backtest) ----------
def model_choice() -> dict[str, dict]:
    """{product: {"model": ..., "band_scale": ...}}. No file yet -> {} (defaults)."""
    try:
        raw = json.loads(MODEL_CHOICE_PATH.read_text())
    except FileNotFoundError:
        return {}
    # accept the short form {"CEM-1001": "naive"} too
    return {p: (v if isinstance(v, dict) else {"model": v}) for p, v in raw.items()}


@lru_cache(maxsize=512)
def predict(product: str, horizon: int, start_week: date | None, model: str) -> tuple[pd.DataFrame, str]:
    """Uncalibrated forecast with one given model. Cached: Prophet fits once per
    (product, horizon, start week, model). Returns (table, model actually used)."""
    s = history(product, until=start_week)
    future = _future_weeks(s, horizon, start_week)
    if model != "naive" and len(s) >= MIN_WEEKS_FOR_PROPHET:
        try:
            return prophet(s, future, mode=model.removeprefix("prophet_")), model
        except Exception as e:                       # never break the agents
            log.warning("prophet failed for %s (%s), using naive", product, e)
    return naive(s, future), "naive"


def widen(raw: pd.DataFrame, band_scale: float) -> pd.DataFrame:
    """Scale the distance from yhat to each bound by band_scale (1.0 = unchanged)."""
    out = raw.copy()
    out["yhat_lower"] = raw.yhat - band_scale * (raw.yhat - raw.yhat_lower)
    out["yhat_upper"] = raw.yhat + band_scale * (raw.yhat_upper - raw.yhat)
    return out


# ---------- public ----------
def forecast_table(product: str, horizon_weeks: int = 12, uplift_pct: float = 0.0,
                   start_week: date | None = None, model: str | None = None) -> pd.DataFrame:
    """Team contract: WeekStart (date) | Product | ForecastQuantity | Lower | Upper (80 %).
    uplift_pct = 30.0 means +30 % on the forecast and both bounds.
    model: force a model (backtest); None = the one chosen by the backtest, calibrated band."""
    choice = model_choice().get(product, {})
    use = model or choice.get("model", DEFAULT_MODEL)
    raw, used = predict(product, int(horizon_weeks), start_week, use)
    scale = choice.get("band_scale", 1.0) if model is None and used == choice.get("model") else 1.0
    vals = (widen(raw, scale) * (1 + uplift_pct / 100)).clip(lower=0).round().astype(int)
    out = pd.DataFrame({"WeekStart": raw.index.date, "Product": product,
                        "ForecastQuantity": vals["yhat"].to_numpy(),
                        "Lower": vals["yhat_lower"].to_numpy(),
                        "Upper": vals["yhat_upper"].to_numpy()})[CONTRACT_COLUMNS]
    out.attrs["model"] = used
    out.attrs["band_scale"] = scale
    return out


def flag_products(horizon_weeks: int = 12, products: list[str] | None = None) -> pd.DataFrame:
    """One row per product, for the Demand agent:
        ForecastTotal    sum of the forecast over the horizon
        LastYearTotal    actual demand in the same weeks one year earlier
        GrowthPct        ForecastTotal / LastYearTotal - 1, in %
        UncertaintyPct   mean half-width of the 80 % band / average weekly demand of the last 52 weeks,
                         in % ("the forecast is +/- X % of a normal week")
        Increasing       GrowthPct > 10
        Uncertain        UncertaintyPct > 1.15 x the median UncertaintyPct of all products
    Uncertainty is scaled by a normal week, not by the forecast itself: in winter the forecast is
    low and band / forecast would flag almost everything."""
    from tools.interfaces import load_tables
    products = products or list(load_tables()["products"].Product)
    rows = []
    for p in products:
        fc = forecast_table(p, horizon_weeks)
        y = history(p)["demand"]
        last_year = y.reindex(pd.to_datetime(fc.WeekStart) - pd.Timedelta(weeks=52))
        total = float(fc.ForecastQuantity.sum())
        ly = float(last_year.sum()) if last_year.notna().all() else np.nan
        growth = (total / ly - 1) * 100 if ly and ly > 0 else np.nan
        half = float(((fc.Upper - fc.Lower) / 2).mean())
        uncertainty = half / max(float(y.tail(52).mean()), 1.0) * 100
        rows.append({"Product": p, "Model": fc.attrs["model"],
                     "ForecastTotal": round(total), "LastYearTotal": None if np.isnan(ly) else round(ly),
                     "GrowthPct": round(growth, 1), "UncertaintyPct": round(uncertainty, 1)})
    out = pd.DataFrame(rows)
    out["Increasing"] = out.GrowthPct > GROWTH_THRESHOLD_PCT
    out["Uncertain"] = out.UncertaintyPct > UNCERTAINTY_FACTOR * out.UncertaintyPct.median()
    return out


if __name__ == "__main__":
    from tools.interfaces import load_tables
    for p in load_tables()["products"].Product:
        fc = forecast_table(p, 4, uplift_pct=30)
        print(f"{p}  model={fc.attrs['model']}  band_scale={fc.attrs['band_scale']}")
        print(fc.to_string(index=False), "\n")
    print(flag_products().to_string(index=False))
