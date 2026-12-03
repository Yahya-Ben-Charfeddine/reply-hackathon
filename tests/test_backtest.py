"""P2 forecast + backtest:  pytest -q tests/test_backtest.py"""

import numpy as np
import pandas as pd

from tools.backtest import metrics, needed_scale, run_product, summarise
from tools.forecast import flag_products, forecast_table, history, widen


def test_metrics_on_known_numbers():
    y = np.array([100, 100, 100, 100])
    m = metrics(y, yhat=np.array([110, 90, 100, 100]), lower=np.array([90] * 4), upper=np.array([105] * 4))
    assert m["WAPE"] == 20 / 400
    assert m["Bias"] == 0
    assert m["Coverage"] == 1.0


def test_needed_scale_widens_a_too_narrow_band():
    y = np.array([100, 120, 80, 130, 70])
    yhat = np.full(5, 100.0)
    k = needed_scale(y, yhat, lower=yhat - 10, upper=yhat + 10)
    wide = widen(pd.DataFrame({"yhat": yhat, "yhat_lower": yhat - 10, "yhat_upper": yhat + 10}), k)
    assert k > 1
    assert np.mean((y >= wide.yhat_lower) & (y <= wide.yhat_upper)) >= 0.8


def test_backtest_never_sees_the_future():
    weekly = run_product("CEM-1001", holdout=8, origins=1, models=("naive",))
    assert len(weekly) == 8
    # naive, trained before the cut-off: first hidden week = actual demand one year earlier
    first = pd.Timestamp(weekly.WeekStart.iloc[0])
    one_year_before = history("CEM-1001")["demand"].loc[first - pd.Timedelta(weeks=52)]
    assert weekly.Forecast.iloc[0] == one_year_before


def test_summary_picks_one_model_per_product():
    weekly = run_product("RBR-1005", holdout=8, origins=1, models=("naive", "prophet_additive"))
    table, choice = summarise(weekly)
    assert set(table.Model) == {"naive", "prophet_additive"}
    assert table.Chosen.sum() == 1
    assert 0 <= choice["RBR-1005"]["coverage_calibrated"] <= 1


def test_forecast_contract_unchanged():
    fc = forecast_table("CEM-1001", 6, uplift_pct=30)
    assert list(fc.columns) == ["WeekStart", "Product", "ForecastQuantity", "Lower", "Upper"]
    assert (fc.Lower <= fc.ForecastQuantity).all() and (fc.ForecastQuantity <= fc.Upper).all()


def test_flags_have_one_row_per_product():
    flags = flag_products(horizon_weeks=4)
    assert len(flags) == 8
    assert {"GrowthPct", "UncertaintyPct", "Increasing", "Uncertain"} <= set(flags.columns)
