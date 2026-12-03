"""
Graph tools for the Procurement agent and the Supply Chain page.

GRAPH_MODE=neo4j  -> Cypher queries on the local Neo4j
GRAPH_MODE=local  -> same answers from pandas (fallback, no Neo4j needed)
Both modes return EXACTLY the same format (agreed with Kacem).

  impact_of_delay(supplier_id, delay_weeks)  -> dict   (see docs/P1_formats.md)
  alternative_suppliers(material_id, exclude) -> list[dict]
  graph_snapshot(delayed_supplier)            -> {"nodes": [...], "edges": [...]}
"""

import math
import os

import pandas as pd

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from graph.data import network_tables


# Every status a node can have in graph_snapshot(), with the agreed colour.
STATUS_VALUES = ["delayed", "HIGH", "MEDIUM", "LOW", "ok"]
STATUS_COLORS = {"delayed": "#d62728", "HIGH": "#d62728", "MEDIUM": "#ff7f0e",
                 "LOW": "#8c8c8c", "ok": "#8c8c8c"}


def _mode() -> str:
    return os.getenv("GRAPH_MODE", "local")


# ------------------------------------------------------------ raw rows (mode-specific)

def _neo4j_rows(query: str, **params) -> pd.DataFrame:
    from neo4j import GraphDatabase
    drv = GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                               auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "")))
    with drv.session() as s:
        rows = [r.data() for r in s.run(query, **params)]
    drv.close()
    return pd.DataFrame(rows)


def _supplied_by(supplier_id: str) -> pd.DataFrame:
    """One row per material the supplier delivers, with manufacturer stock."""
    if _mode() == "neo4j":
        return _neo4j_rows("""
            MATCH (s:Supplier {id: $sid})-[e:SUPPLIES]->(m:Material)-[st:STOCKED_AT]->(:Level {name:'MANUFACTURER'})
            OPTIONAL MATCH (alt:Supplier)-[:SUPPLIES]->(m) WHERE alt.id <> $sid
            RETURN m.id AS Product, m.description AS ProductDescription, s.name AS SupplierName,
                   e.is_main AS IsMainSupplier, e.lead_time_weeks AS LeadTimeWeeks,
                   st.stock AS StockQuantity, st.backlog AS BacklogQuantity, st.week AS StockWeek,
                   m.avg_weekly_orders AS AvgWeeklyOrders, count(alt) AS AlternativeCount""",
                           sid=supplier_id)
    t = network_tables()
    sup, mat, stock = t["supplies"], t["materials"], t["stock"]
    mine = sup[sup.Supplier == supplier_id]
    alt_count = (sup[sup.Supplier != supplier_id].groupby("Product").size().rename("AlternativeCount"))
    mstock = (stock[stock.Level == "MANUFACTURER"].rename(columns={"WeekStart": "StockWeek"})
              .set_index("Product")[["StockQuantity", "BacklogQuantity", "StockWeek"]])
    return (mine.set_index("Product")
            .join(mat.set_index("Product")[["ProductDescription", "AvgWeeklyOrders"]])
            .join(mstock).join(alt_count).fillna({"AlternativeCount": 0}).reset_index()
            [["Product", "ProductDescription", "SupplierName", "IsMainSupplier", "LeadTimeWeeks",
              "StockQuantity", "BacklogQuantity", "StockWeek", "AvgWeeklyOrders", "AlternativeCount"]])


def _suppliers_of(material_id: str) -> pd.DataFrame:
    if _mode() == "neo4j":
        return _neo4j_rows("""
            MATCH (s:Supplier)-[e:SUPPLIES]->(m:Material {id: $mid})
            RETURN s.id AS Supplier, s.name AS SupplierName, e.is_main AS IsMainSupplier,
                   e.price AS NetPriceAmount, e.lead_time_weeks AS LeadTimeWeeks, e.moq AS MOQ,
                   e.weekly_capacity AS WeeklyCapacityQuantity, e.on_time_rate AS OnTimeDeliveryRate""",
                           mid=material_id)
    sup = network_tables()["supplies"]
    return sup[sup.Product == material_id].drop(columns="Product")


# ------------------------------------------------------------ public tools (same output in both modes)

def impact_of_delay(supplier_id: str, delay_weeks: int = 4) -> dict:
    rows = _supplied_by(supplier_id)
    if rows.empty:
        return {"supplier": supplier_id, "supplier_name": None, "delay_weeks": delay_weeks,
                "affected": [], "high_risk_count": 0}
    affected = []
    for r in rows.itertuples():
        if not bool(r.IsMainSupplier):
            continue                       # an alternative supplier being late hurts nobody today
        weekly = max(float(r.AvgWeeklyOrders or 0), 1.0)
        stock = float(r.StockQuantity or 0) - float(r.BacklogQuantity or 0)
        cover = max(stock, 0) / weekly
        gap_weeks = int(r.LeadTimeWeeks) + delay_weeks
        shortage = max(0, math.ceil(weekly * gap_weeks - max(stock, 0)))
        risk = "HIGH" if cover < gap_weeks else "MEDIUM" if cover < gap_weeks + 2 else "LOW"
        # first week without enough stock (None = the stock lasts until the delayed delivery arrives)
        start = None
        if shortage > 0:
            start = (pd.Timestamp(str(r.StockWeek)) + pd.Timedelta(weeks=int(math.floor(cover)))).date().isoformat()
        affected.append({
            "Product": r.Product, "ProductDescription": r.ProductDescription, "Level": "MANUFACTURER",
            "StockQuantity": int(max(stock, 0)), "AvgWeeklyOrders": int(weekly),
            "WeeksOfCover": round(cover, 1), "LeadTimeWeeks": int(r.LeadTimeWeeks),
            "ExpectedShortageQuantity": shortage, "ShortageStartWeek": start, "ShortageRisk": risk,
            "AlternativeCount": int(r.AlternativeCount),
        })
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    affected.sort(key=lambda a: (order[a["ShortageRisk"]], -a["ExpectedShortageQuantity"]))
    return {"supplier": supplier_id, "supplier_name": rows.SupplierName.iloc[0],
            "delay_weeks": delay_weeks, "affected": affected,
            "high_risk_count": sum(a["ShortageRisk"] == "HIGH" for a in affected)}


def alternative_suppliers(material_id: str, exclude: str | None = None) -> list[dict]:
    s = _suppliers_of(material_id)
    if s.empty:
        return []
    main = s[s.IsMainSupplier.astype(bool)]
    main_price = float(main.NetPriceAmount.iloc[0]) if len(main) else None
    alts = s[~s.IsMainSupplier.astype(bool)]
    if exclude:
        alts = alts[alts.Supplier != exclude]
    out = []
    for r in alts.sort_values(["LeadTimeWeeks", "NetPriceAmount"]).itertuples():
        out.append({
            "Supplier": r.Supplier, "SupplierName": r.SupplierName,
            "NetPriceAmount": float(r.NetPriceAmount),
            "PriceDeltaPct": round((float(r.NetPriceAmount) / main_price - 1) * 100, 1) if main_price else None,
            "LeadTimeWeeks": int(r.LeadTimeWeeks), "MOQ": int(r.MOQ),
            "WeeklyCapacityQuantity": int(r.WeeklyCapacityQuantity),
            "OnTimeDeliveryRate": float(r.OnTimeDeliveryRate),
        })
    return out


def graph_snapshot(delayed_supplier: str | None = None, delay_weeks: int = 4) -> dict:
    """Nodes and edges for the Supply Chain page (pyvis / plotly).
    status: "delayed" (the supplier), HIGH/MEDIUM/LOW (materials), "ok" otherwise."""
    t = network_tables()
    risk = {}
    if delayed_supplier:
        risk = {a["Product"]: a["ShortageRisk"] for a in impact_of_delay(delayed_supplier, delay_weeks)["affected"]}
    nodes, edges = [], []
    for s in t["supplies"].drop_duplicates("Supplier").itertuples():
        nodes.append({"id": s.Supplier, "label": s.SupplierName, "type": "Supplier",
                      "status": "delayed" if s.Supplier == delayed_supplier else "ok"})
    for m in t["materials"].itertuples():
        nodes.append({"id": m.Product, "label": m.ProductDescription, "type": "Material",
                      "status": risk.get(m.Product, "ok")})
    for lvl in ["MANUFACTURER", "DISTRIBUTOR"]:
        nodes.append({"id": lvl, "label": lvl.title(), "type": "Level", "status": "ok"})
    for e in t["supplies"].itertuples():
        edges.append({"source": e.Supplier, "target": e.Product, "type": "SUPPLIES",
                      "is_main": bool(e.IsMainSupplier), "lead_time_weeks": int(e.LeadTimeWeeks),
                      "price": float(e.NetPriceAmount), "status": "delayed"
                      if e.Supplier == delayed_supplier and bool(e.IsMainSupplier) else "ok"})
    for st in t["stock"].itertuples():
        edges.append({"source": st.Product, "target": st.Level, "type": "STOCKED_AT",
                      "stock": int(st.StockQuantity)})
    return {"nodes": nodes, "edges": edges}
