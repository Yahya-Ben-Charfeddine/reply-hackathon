import pandas as pd

LEVEL_ORDER = ["Customer", "Distributor", "Wholesaler", "Manufacturer"]


def bullwhip_ratio(df: pd.DataFrame) -> pd.DataFrame:
    """Bullwhip ratio per product and level.

    ratio = variance of the orders at a level / variance of real customer demand
      = 1  -> the level orders as steadily as customers buy
      > 1  -> orders swing more than demand (bullwhip)

    Input:  DataFrame with columns week, product, level, quantity
    Output: DataFrame with columns product, level, variance, ratio, step_ratio
    """
    variance = (
        df.groupby(["product", "level"])["quantity"]
        .var()
        .rename("variance")
        .reset_index()
    )

    customer_var = (
        variance[variance["level"] == "Customer"]
        .set_index("product")["variance"]
    )
    variance["ratio"] = variance["variance"] / variance["product"].map(customer_var)

    # Sort levels along the chain, not alphabetically
    variance["level"] = pd.Categorical(variance["level"], LEVEL_ORDER, ordered=True)
    variance = variance.sort_values(["product", "level"]).reset_index(drop=True)

    # step_ratio = how much THIS level amplifies the level just below it
    # (shows WHERE in the chain the swings grow most)
    variance["step_ratio"] = variance["variance"] / variance.groupby("product")["variance"].shift(1)
    variance["step_ratio"] = variance["step_ratio"].fillna(1.0)
    return variance