"""P2 (Jamil) - backtest of the forecast models.

Idea: go back in time. Cut the history at a past week T0, forecast the next H weeks with
each model trained only on data before T0, compare with what really happened.

For every product and model:
    WAPE      = sum|y - yhat| / sum y                 overall error, % of volume (model choice)
    MAPE      = mean(|y - yhat| / y) over weeks y > 0  (asked in the to-do; not used to choose)
    Bias      = sum(yhat - y) / sum y                  > 0 over-forecast, < 0 under-forecast
    Coverage  = share of weeks with Lower <= y <= Upper   (target 0.80)

Then per product:
    model      = the one with the lowest WAPE
    band_scale = k such that widening the band by k makes it cover 80 % of the backtest weeks:
                 k = 80th percentile of |y - yhat| / (distance from yhat to the bound on y's side)

Run:  python -m tools.backtest                 26-week holdout x 3 cut-offs, writes data/forecast_model_choice.json
      python -m tools.backtest --origins 1     a single cut-off (faster, less robust)
      python -m tools.backtest --plot          also saves pitch/plots/backtest.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from tools.forecast import MODEL_CHOICE_PATH, MODELS, history, predict, widen

ROOT = Path(__file__).resolve().parent.parent
RESULTS_PATH = ROOT / "pitch" / "backtest_results.csv"   # not in data/: load_tables() reads every CSV there
PLOT_PATH = ROOT / "pitch" / "plots" / "backtest.png"
TARGET_COVERAGE = 0.80
SCALE_LIMITS = (0.5, 3.0)                                # never shrink below half or widen beyond 3x


# ---------- metrics ----------
def metrics(y: np.ndarray, yhat: np.ndarray, lower: np.ndarray, upper: np.ndarray) -> dict:
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    total = max(y.sum(), 1e-9)
    pos = y > 0
    return {"WAPE": np.abs(y - yhat).sum() / total,
            "MAPE": float(np.mean(np.abs(y[pos] - yhat[pos]) / y[pos])) if pos.any() else np.nan,
            "Bias": (yhat - y).sum() / total,
            "Coverage": float(np.mean((y >= lower) & (y <= upper)))}


def needed_scale(y: np.ndarray, yhat: np.ndarray, lower: np.ndarray, upper: np.ndarray,
                 target: float = TARGET_COVERAGE) -> float:
    """Smallest k so that widening each half of the band by k covers `target` of the weeks."""
    half = np.where(y >= yhat, upper - yhat, yhat - lower)          # half-width on y's side
    ratio = np.abs(y - yhat) / np.maximum(half, 1e-9)
    return float(np.clip(np.quantile(ratio, target), *SCALE_LIMITS))


# ---------- backtest ----------
def cutoffs(product: str, holdout: int, origins: int, step: int) -> list[pd.Timestamp]:
    """First forecast week of each origin, the latest last; each window has `holdout` actual weeks."""
    last = history(product).index.max()
    first = last - pd.Timedelta(weeks=holdout - 1)
    return [first - pd.Timedelta(weeks=step * i) for i in reversed(range(origins))]


def run_product(product: str, holdout: int = 26, origins: int = 1, step: int = 8,
                models: tuple[str, ...] = MODELS) -> pd.DataFrame:
    """One row per (model, origin, week): actual, forecast and raw 80 % band."""
    y_all = history(product)["demand"]
    rows = []
    for t0 in cutoffs(product, holdout, origins, step):
        actual = y_all.loc[t0: t0 + pd.Timedelta(weeks=holdout - 1)]
        for m in models:
            raw, used = predict(product, holdout, t0.date(), m)   # trained on data before t0 only
            raw = raw.reindex(actual.index)
            rows.append(pd.DataFrame({
                "Product": product, "Model": m, "ModelUsed": used, "Origin": t0.date(),
                "WeekStart": actual.index.date, "Actual": actual.to_numpy(),
                "Forecast": raw.yhat.clip(lower=0).to_numpy(),
                "Lower": raw.yhat_lower.to_numpy(), "Upper": raw.yhat_upper.to_numpy()}))
    return pd.concat(rows, ignore_index=True)


def summarise(weekly: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Metrics per product x model, the chosen model and its band scale per product."""
    table = (weekly.groupby(["Product", "Model"])
                   .apply(lambda g: pd.Series(metrics(g.Actual, g.Forecast, g.Lower, g.Upper)),
                          include_groups=False)
                   .reset_index())
    choice = {}
    for p, g in table.groupby("Product"):
        best = g.loc[g.WAPE.idxmin()]
        w = weekly[(weekly.Product == p) & (weekly.Model == best.Model)]
        k = needed_scale(w.Actual.to_numpy(), w.Forecast.to_numpy(), w.Lower.to_numpy(), w.Upper.to_numpy())
        cal = widen(w.rename(columns={"Forecast": "yhat", "Lower": "yhat_lower", "Upper": "yhat_upper"}), k)
        cov_cal = float(np.mean((w.Actual >= cal.yhat_lower) & (w.Actual <= cal.yhat_upper)))
        choice[p] = {"model": best.Model, "band_scale": round(k, 3),
                     "wape": round(float(best.WAPE), 4), "bias": round(float(best.Bias), 4),
                     "coverage_raw": round(float(best.Coverage), 3),
                     "coverage_calibrated": round(cov_cal, 3)}
    table["Chosen"] = [choice[p]["model"] == m for p, m in zip(table.Product, table.Model)]
    return table, choice


def run(products: list[str] | None = None, holdout: int = 26, origins: int = 3, step: int = 8,
        models: tuple[str, ...] = MODELS, save: bool = True) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    from tools.interfaces import load_tables
    products = products or list(load_tables()["products"].Product)
    weekly = pd.concat([run_product(p, holdout, origins, step, models) for p in products],
                       ignore_index=True)
    table, choice = summarise(weekly)
    if save:
        MODEL_CHOICE_PATH.write_text(json.dumps(choice, indent=2) + "\n")
        RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        table.round(4).to_csv(RESULTS_PATH, index=False)
    return table, choice, weekly


# ---------- chart for the pitch ----------
def plot(weekly: pd.DataFrame, choice: dict, path: Path = PLOT_PATH) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    last_origin = weekly.Origin.max()
    products = sorted(choice)
    fig, axes = plt.subplots(int(np.ceil(len(products) / 2)), 2, figsize=(14, 2.8 * np.ceil(len(products) / 2)),
                             sharex=True)
    for ax, p in zip(axes.flat, products):
        c = choice[p]
        w = weekly[(weekly.Product == p) & (weekly.Model == c["model"]) & (weekly.Origin == last_origin)]
        cal = widen(w.rename(columns={"Forecast": "yhat", "Lower": "yhat_lower", "Upper": "yhat_upper"}),
                    c["band_scale"])
        x = pd.to_datetime(w.WeekStart)
        ax.fill_between(x, cal.yhat_lower.clip(lower=0), cal.yhat_upper, color="#4a6fa5", alpha=0.18,
                        label="80 % band (calibrated)")
        ax.plot(x, w.Forecast, color="#4a6fa5", lw=1.6, label="forecast")
        ax.plot(x, w.Actual, color="#222", lw=1.2, marker="o", ms=2.5, label="actual")
        ax.set_title(f"{p} - {c['model']} - WAPE {c['wape']:.1%}", fontsize=10)
        ax.grid(alpha=0.3)
    axes.flat[0].legend(fontsize=8)
    fig.suptitle(f"Backtest: forecast made on {last_origin} vs what really happened", fontsize=12)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)


def main() -> None:
    ap = argparse.ArgumentParser(description="Backtest the forecast models and pick one per product.")
    ap.add_argument("--holdout", type=int, default=26, help="weeks forecast and compared (default 26)")
    ap.add_argument("--origins", type=int, default=3, help="number of cut-off points (default 3)")
    ap.add_argument("--step", type=int, default=8, help="weeks between cut-off points (default 8)")
    ap.add_argument("--plot", action="store_true", help="save pitch/plots/backtest.png")
    ap.add_argument("--no-save", action="store_true", help="do not write the model choice file")
    a = ap.parse_args()

    table, choice, weekly = run(holdout=a.holdout, origins=a.origins, step=a.step, save=not a.no_save)

    pd.set_option("display.width", 140)
    print(f"\nBacktest: {a.holdout} weeks x {a.origins} origin(s)\n")
    show = table.copy()
    for col in ("WAPE", "MAPE", "Bias", "Coverage"):
        show[col] = (show[col] * 100).round(1)
    print(show.rename(columns={"WAPE": "WAPE%", "MAPE": "MAPE%", "Bias": "Bias%", "Coverage": "Cover%"})
              .to_string(index=False))

    print("\nChosen per product:")
    summary = pd.DataFrame(choice).T
    print(summary.to_string())
    print(f"\nOverall WAPE of the chosen models: "
          f"{np.average(summary.wape.astype(float), weights=weekly.groupby('Product').Actual.sum().loc[summary.index]):.1%}")
    if not a.no_save:
        print(f"saved {MODEL_CHOICE_PATH.relative_to(ROOT)} and {RESULTS_PATH.relative_to(ROOT)}")
    if a.plot:
        plot(weekly, choice)
        print(f"saved {PLOT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
