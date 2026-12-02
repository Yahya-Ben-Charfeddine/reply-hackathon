"""P2 (Jamil) - visualise customer demand from data/customer_demand.csv.

Usage:  python scripts/plot_demand.py      -> shows 3 charts and saves them in pitch/plots/
"""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "customer_demand.csv"
OUT = ROOT / "pitch" / "plots"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(DATA, parse_dates=["WeekStart"])
df["IsPromotion"] = df["IsPromotion"].astype(bool)
df["IsHoliday"] = df["IsHoliday"].astype(bool)
products = sorted(df.Product.unique())


# ---------- 1. time series per product ----------
fig, axes = plt.subplots(4, 2, figsize=(14, 12), sharex=True)
for ax, p in zip(axes.flat, products):
    s = df[df.Product == p]
    ax.plot(s.WeekStart, s.DemandQuantity, lw=1, color="#4a6fa5")
    promo, hol = s[s.IsPromotion], s[s.IsHoliday]
    ax.scatter(promo.WeekStart, promo.DemandQuantity, s=14, color="#d9822b", zorder=3, label="promotion")
    ax.scatter(hol.WeekStart, hol.DemandQuantity, s=10, color="#888", marker="x", zorder=3, label="holiday")
    ax.set_title(p, fontsize=10)
    ax.grid(alpha=0.3)
axes[0, 0].legend(fontsize=8)
fig.suptitle("Weekly customer demand per product", fontsize=13)
fig.tight_layout()
fig.savefig(OUT / "1_timeseries.png", dpi=110)


# ---------- 2. seasonal profile: mean demand per month / yearly mean ----------
df["Month"] = df.WeekStart.dt.month
profile = df.groupby(["Product", "Month"]).DemandQuantity.mean().unstack(0)
profile = profile / profile.mean()            # 1.0 = average month

fig, ax = plt.subplots(figsize=(11, 6))
for p in products:
    ax.plot(profile.index, profile[p], marker="o", lw=1.5, label=p)
ax.axhline(1, color="black", lw=0.8, ls="--")
ax.set_xticks(range(1, 13))
ax.set_xticklabels(["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
ax.set_ylabel("demand / yearly average")
ax.set_title("Seasonal profile (1.0 = average month)")
ax.legend(fontsize=8, ncol=2)
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(OUT / "2_seasonality.png", dpi=110)


# ---------- 3. raw effect of promotions and holidays ----------
def effect(flag: str) -> pd.Series:
    """Mean demand in flagged weeks / mean demand in other weeks - 1, in %."""
    g = df.groupby(["Product", flag]).DemandQuantity.mean().unstack()
    return (g[True] / g[False] - 1) * 100 if True in g.columns else pd.Series(dtype=float)

effects = pd.DataFrame({"promotion": effect("IsPromotion"),
                        "holiday": effect("IsHoliday")}).reindex(products)

fig, ax = plt.subplots(figsize=(11, 5))
effects.plot.bar(ax=ax, color=["#d9822b", "#888"])
ax.axhline(0, color="black", lw=0.8)
ax.set_ylabel("% vs normal weeks")
ax.set_title("Average effect of promotions and holidays (raw, not controlled for season)")
ax.tick_params(axis="x", rotation=0)
ax.grid(axis="y", alpha=0.3)
fig.tight_layout()
fig.savefig(OUT / "3_effects.png", dpi=110)

print(f"saved 3 charts to {OUT}")
plt.show()
