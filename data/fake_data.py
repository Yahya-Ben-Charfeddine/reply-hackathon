import numpy as np
import pandas as pd

# Base weekly customer demand per product
PRODUCTS = {
    "CEM-1001": 400,  # cement
    "SND-2001": 250,  # sand
    "BRK-3001": 150,  # bricks
}
PRODUCT_NAMES = {"CEM-1001": "Cement", "SND-2001": "Sand", "BRK-3001": "Bricks"}

# The chain, from the end customer up to the manufacturer
LEVELS = ["Customer", "Distributor", "Wholesaler", "Manufacturer"]

N_WEEKS = 104        # 2 years
FORECAST_WINDOW = 4  # each level averages the last 4 incoming orders
PANIC = 0.6          # default: how strongly a level over-reacts to a surprise (0.6 -> ~2.9x at the manufacturer)


def customer_demand(base, weeks):
    """Real end-customer demand: base + seasonal wave + noise."""
    wave = np.sin(2 * np.pi * (weeks - 13) / 52)  # peak in summer, low in winter
    noise = np.random.normal(0, 0.05 * base, size=len(weeks))
    demand = base + 0.25 * base * wave + noise
    return np.maximum(demand, 0)


def naive_orders(incoming, panic=PANIC):
    """Orders a level places, seeing only the orders coming in from below.

    forecast = average of the last few incoming orders
    order    = incoming + panic * (incoming - forecast)
    -> if this week's incoming order is above the forecast, the level orders extra.
    panic = 0 means no over-reaction: the level passes on exactly what it receives.
    """
    orders = []
    for t in range(len(incoming)):
        start = max(0, t - FORECAST_WINDOW)
        history = incoming[start:t]
        forecast = np.mean(history) if len(history) > 0 else incoming[t]
        order = incoming[t] + panic * (incoming[t] - forecast)
        orders.append(max(0, order))
    return np.array(orders)


def generate_data(seed=42, panic=PANIC):
    """Return one DataFrame with columns: week, product, level, quantity."""
    np.random.seed(seed)
    weeks = np.arange(1, N_WEEKS + 1)
    rows = []

    for product, base in PRODUCTS.items():
        quantity = customer_demand(base, weeks)
        for level in LEVELS:
            if level != "Customer":
                quantity = naive_orders(quantity, panic)  # orders based on the level below
            for week, q in zip(weeks, quantity):
                rows.append({
                    "week": int(week),
                    "product": product,
                    "level": level,
                    "quantity": round(float(q)),
                })

    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = generate_data()
    print(df.head(10))
    print("Rows:", len(df))
    print(df.groupby(["product", "level"], sort=False)["quantity"].std().round(1))