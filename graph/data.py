"""Builds the network tables once, used by both the Neo4j loader and the local fallback."""

import pandas as pd

from tools.interfaces import load_tables

RECENT_WEEKS = 8


def network_tables() -> dict[str, pd.DataFrame]:
    t = load_tables()
    products, suppliers = t["products"], t["suppliers"]
    demand, orders, inv = t["customer_demand"], t["orders"], t["inventory"]

    last_weeks = sorted(demand.WeekStart.unique())[-RECENT_WEEKS:]
    avg_demand = (demand[demand.WeekStart.isin(last_weeks)]
                  .groupby("Product").DemandQuantity.mean().rename("AvgWeeklyDemand"))
    dist = orders[(orders.Level == "DISTRIBUTOR") & orders.WeekStart.isin(last_weeks)]
    avg_orders = dist.groupby("Product").OrderQuantity.mean().rename("AvgWeeklyOrders")

    materials = (products.set_index("Product")
                 .join(avg_demand).join(avg_orders).reset_index()
                 [["Product", "ProductDescription", "ProductGroup", "BaseUnit",
                   "AvgWeeklyDemand", "AvgWeeklyOrders"]]
                 .round({"AvgWeeklyDemand": 0, "AvgWeeklyOrders": 0}))

    supplies = suppliers.merge(products[["Product", "MinimumLotSizeQuantity"]], on="Product")
    supplies = supplies.assign(
        LeadTimeWeeks=(supplies.PlannedDeliveryDurationInDays // 7).astype(int),
        MOQ=supplies.MinimumLotSizeQuantity * 4,          # same rule as the generator
    )[["Supplier", "SupplierName", "Product", "NetPriceAmount", "LeadTimeWeeks", "MOQ",
       "WeeklyCapacityQuantity", "OnTimeDeliveryRate", "IsMainSupplier"]]

    latest = inv.WeekStart.max()
    stock = inv[inv.WeekStart == latest][["Product", "Level", "StockQuantity", "BacklogQuantity", "WeekStart"]]

    return {"materials": materials, "supplies": supplies, "stock": stock}
