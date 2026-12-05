"""
Synthetic dataset for the Reply hackathon (bullwhip challenge).

A construction materials manufacturer, weekly data, SAP-style column names.
Three levels:
  CUSTOMER      -> real end demand seen by the distributors
  DISTRIBUTOR   -> orders the distributors place at the manufacturer
  MANUFACTURER  -> purchase orders the manufacturer places at suppliers

Both ordering levels use a naive "order-up-to" policy (forecast = last 4 weeks,
rounded up to lot sizes, extra order when in backlog). That is exactly the
behaviour that creates the bullwhip effect, so it is visible in the data.

Run:  python scripts/generate_data.py            -> writes CSVs into ./data
      python scripts/generate_data.py --seed 7   -> different random history
"""

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

START = "2023-01-02"          # a Monday
WEEKS = 205                   # up to end of Nov 2026
PLANT = "DE01"
DIST_LEAD_WEEKS = 2           # manufacturer -> distributor shipping time
Z = 1.65                      # ~95% service level in the naive policy

# Demo story: from this week on, Rheinkalk (SUP-100) delivers 2 weeks later on every order.
# No extra random draws, so every row before this date is identical to the data without it.
DISRUPTION = {"supplier": "SUP-100", "from_week": "2026-08-10", "extra_delay_weeks": 2}

PRODUCTS = [
    # Product, description, group, unit, base weekly demand, price EUR, lot size, season strength
    ("CEM-1001", "Cement CEM I 42.5 R, 25 kg bag", "CEMENT", "BAG", 4200, 6.90, 500, 0.55),
    ("MRT-1002", "Dry mortar M10, 25 kg bag", "MORTAR", "BAG", 2600, 8.40, 400, 0.50),
    ("BRK-1003", "Clay brick 2DF, pallet", "MASONRY", "PAL", 310, 289.00, 40, 0.60),
    ("INS-1004", "EPS insulation board 100 mm, pack", "INSULATION", "PAK", 900, 42.50, 120, 0.45),
    ("RBR-1005", "Rebar B500B 12 mm, bundle", "STEEL", "BDL", 180, 515.00, 30, 0.40),
    ("PLS-1006", "Gypsum plaster MP75, 30 kg bag", "PLASTER", "BAG", 1900, 11.20, 300, 0.30),
    ("ADH-1007", "Tile adhesive C2TE, 25 kg bag", "ADHESIVE", "BAG", 1300, 14.90, 200, 0.25),
    ("SCR-1008", "Cement screed CT-C25, 40 kg bag", "SCREED", "BAG", 1500, 7.80, 250, 0.50),
]

SUPPLIERS = [
    ("SUP-100", "Rheinkalk Rohstoffe GmbH"),
    ("SUP-200", "Baltic Building Materials SIA"),
    ("SUP-300", "Alpen Bauzulieferer AG"),
]


def season_factor(week_of_year: int, strength: float) -> float:
    """Peak around week 27 (July), low in winter."""
    return 1.0 + strength * math.cos(2 * math.pi * (week_of_year - 27) / 52)


def is_holiday(week_start: pd.Timestamp) -> bool:
    """Christmas / New Year weeks."""
    days = pd.date_range(week_start, periods=7)
    return any((d.month == 12 and d.day >= 22) or (d.month == 1 and d.day <= 3) for d in days)


def round_up(qty: float, lot: int) -> int:
    if qty <= 0:
        return 0
    return int(math.ceil(qty / lot) * lot)


def build(seed: int, disruption: dict | None = DISRUPTION) -> dict[str, pd.DataFrame]:
    cut = pd.Timestamp(disruption["from_week"]) if disruption else None
    weeks = pd.date_range(START, periods=WEEKS, freq="W-MON")

    products_rows, supplier_rows = [], []
    demand_rows, order_rows, stock_rows, delivery_rows = [], [], [], []
    po_counter = 4500000000  # SAP-like purchase order numbers

    for idx, (prod, desc, group, unit, base, price, lot, strength) in enumerate(PRODUCTS):
        # One random stream per product: changing one product never shifts another one's data.
        rng = np.random.default_rng([seed, idx])
        # ---- supplier master (one main + one alternative per product) ----
        main_sup = SUPPLIERS[idx % 3]
        alt_sup = SUPPLIERS[(idx + 1) % 3]
        main_lt_days = int(rng.choice([21, 28, 35]))
        alt_lt_days = int(main_lt_days - 7)
        main_price = round(price * 0.62, 2)
        on_time = round(float(rng.uniform(0.70, 0.90)), 2)
        supplier_rows += [
            dict(Supplier=main_sup[0], SupplierName=main_sup[1], Product=prod,
                 NetPriceAmount=main_price, Currency="EUR",
                 PlannedDeliveryDurationInDays=main_lt_days,
                 WeeklyCapacityQuantity=int(base * 2.2), OnTimeDeliveryRate=on_time,
                 IsMainSupplier=True),
            dict(Supplier=alt_sup[0], SupplierName=alt_sup[1], Product=prod,
                 NetPriceAmount=round(main_price * 1.12, 2), Currency="EUR",
                 PlannedDeliveryDurationInDays=alt_lt_days,
                 WeeklyCapacityQuantity=max(int(base * 0.6), lot * 4),  # can deliver at least one minimum order
                 OnTimeDeliveryRate=0.95,
                 IsMainSupplier=False),
        ]
        sup_lt_weeks = main_lt_days // 7

        products_rows.append(dict(
            Product=prod, ProductDescription=desc, ProductGroup=group, BaseUnit=unit,
            Plant=PLANT, StandardPrice=price, Currency="EUR",
            StorageCostPerUnitWeek=round(price * 0.004, 3),
            MinimumLotSizeQuantity=lot,
            SafetyStockQuantity=int(base * 0.5),
            WeeklyProductionCapacity=int(base * 1.6),
            OvertimeCapacity=int(base * 0.4),
            OvertimeCostPerUnit=round(price * 0.08, 2),
        ))

        # ---- real customer demand ----
        trend = 1 + rng.uniform(-0.01, 0.05)  # per year
        demand = []
        for t, w in enumerate(weeks):
            woy = int(w.isocalendar().week)
            holiday = is_holiday(w)
            promo = (not holiday) and rng.random() < 0.05
            d = base * season_factor(woy, strength) * trend ** (t / 52)
            d *= 0.3 if holiday else 1.0
            d *= 1.30 if promo else 1.0
            d *= rng.lognormal(0, 0.12)
            d = max(0, int(round(d)))
            demand.append(d)
            demand_rows.append(dict(WeekStart=w.date(), Product=prod, Plant=PLANT,
                                    DemandQuantity=d, IsPromotion=promo, IsHoliday=holiday))

        # ---- simulate the two ordering levels (naive policy -> bullwhip) ----
        winter = float(np.mean(demand[:4]))
        dist_stock = winter * 3.0
        dist_backlog = 0.0
        dist_pipeline = [winter] * DIST_LEAD_WEEKS          # shipments on the way to distributor
        mfg_stock = winter * (sup_lt_weeks + 1)
        mfg_backlog = 0.0                                  # unshipped distributor orders
        mfg_pipeline: dict[int, float] = {}                # week index -> quantity arriving
        dist_orders_hist: list[float] = []

        for t, w in enumerate(weeks):
            # receipts
            dist_stock += dist_pipeline.pop(0)
            mfg_stock += mfg_pipeline.pop(t, 0.0)

            # distributor serves customers
            need = demand[t] + dist_backlog
            served = min(need, dist_stock)
            dist_stock -= served
            dist_backlog = need - served

            # distributor orders from manufacturer (naive)
            hist = demand[max(0, t - 3): t + 1]
            fc = float(np.mean(hist))
            sd = float(np.std(demand[max(0, t - 7): t + 1])) if t > 2 else base * 0.2
            target = fc * (DIST_LEAD_WEEKS + 1) + Z * sd * math.sqrt(DIST_LEAD_WEEKS + 1)
            inv_pos = dist_stock + sum(dist_pipeline) - dist_backlog
            q = target - inv_pos
            if dist_backlog > 0:
                q *= 1.25                       # panic ordering
            dist_order = round_up(q, lot)
            dist_orders_hist.append(dist_order)

            # manufacturer ships to distributor
            need_m = dist_order + mfg_backlog
            shipped = min(need_m, mfg_stock)
            mfg_stock -= shipped
            mfg_backlog = need_m - shipped
            dist_pipeline.append(shipped)

            # manufacturer orders from supplier (naive, on distributor orders)
            hist_m = dist_orders_hist[-4:]
            fc_m = float(np.mean(hist_m))
            sd_m = float(np.std(dist_orders_hist[-8:])) if t > 2 else base * 0.3
            target_m = fc_m * (sup_lt_weeks + 1) + Z * sd_m * math.sqrt(sup_lt_weeks + 1)
            inv_pos_m = mfg_stock + sum(mfg_pipeline.values()) - mfg_backlog
            q_m = target_m - inv_pos_m
            if mfg_backlog > 0:
                q_m *= 1.25
            mfg_order = round_up(q_m, lot * 4)   # supplier MOQ = 4 lots

            if mfg_order > 0:
                late = rng.random() > on_time
                delay = int(rng.choice([1, 1, 2, 3])) if late else 0
                if cut is not None and w >= cut and main_sup[0] == disruption["supplier"]:
                    delay += disruption["extra_delay_weeks"]
                arrival = t + sup_lt_weeks + delay
                mfg_pipeline[arrival] = mfg_pipeline.get(arrival, 0.0) + mfg_order
                po_counter += 1
                delivery_rows.append(dict(
                    PurchaseOrder=str(po_counter), Supplier=main_sup[0], Product=prod,
                    OrderWeek=w.date(),
                    PlannedDeliveryWeek=(w + pd.Timedelta(weeks=sup_lt_weeks)).date(),
                    ActualDeliveryWeek=(w + pd.Timedelta(weeks=sup_lt_weeks + delay)).date()
                    if arrival < WEEKS else None,
                    OrderQuantity=mfg_order, DelayWeeks=delay,
                ))

            order_rows += [
                dict(WeekStart=w.date(), Product=prod, Level="DISTRIBUTOR", OrderQuantity=dist_order),
                dict(WeekStart=w.date(), Product=prod, Level="MANUFACTURER", OrderQuantity=mfg_order),
            ]
            stock_rows += [
                dict(WeekStart=w.date(), Product=prod, Level="DISTRIBUTOR",
                     StockQuantity=int(dist_stock), BacklogQuantity=int(dist_backlog)),
                dict(WeekStart=w.date(), Product=prod, Level="MANUFACTURER",
                     StockQuantity=int(mfg_stock), BacklogQuantity=int(mfg_backlog)),
            ]

    return {
        "products": pd.DataFrame(products_rows),
        "suppliers": pd.DataFrame(supplier_rows),
        "customer_demand": pd.DataFrame(demand_rows),
        "orders": pd.DataFrame(order_rows),
        "inventory": pd.DataFrame(stock_rows),
        "supplier_deliveries": pd.DataFrame(delivery_rows),
    }


def bullwhip_report(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    d = tables["customer_demand"].pivot(index="WeekStart", columns="Product", values="DemandQuantity")
    o = tables["orders"]
    dist = o[o.Level == "DISTRIBUTOR"].pivot(index="WeekStart", columns="Product", values="OrderQuantity")
    mfg = o[o.Level == "MANUFACTURER"].pivot(index="WeekStart", columns="Product", values="OrderQuantity")
    return pd.DataFrame({
        "Distributor vs demand": (dist.var() / d.var()).round(2),
        "Manufacturer vs demand": (mfg.var() / d.var()).round(2),
    })


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-disruption", action="store_true",
                    help="no supplier slowdown (all delays random, as before 3 Dec)")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data"))
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tables = build(args.seed, None if args.no_disruption else DISRUPTION)
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)
        print(f"{name:20s} {len(df):6d} rows")
    print("\nBullwhip ratio (variance of orders / variance of real demand):")
    print(bullwhip_report(tables))
