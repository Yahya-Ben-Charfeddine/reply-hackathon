"""
Loads the supply network into Neo4j.

  (:Supplier)-[:SUPPLIES {lead_time_weeks, moq, price, on_time_rate, is_main, weekly_capacity}]->(:Material)
  (:Material)-[:STOCKED_AT {stock, backlog, week}]->(:Level {name: DISTRIBUTOR | MANUFACTURER})
  (:Material {avg_weekly_demand, avg_weekly_orders})

Run (Neo4j running locally, .env filled):
    python -m graph.load_graph
Then look at it in Neo4j Browser:
    MATCH p=(:Supplier)-[:SUPPLIES]->(:Material)-[:STOCKED_AT]->(:Level) RETURN p
"""

import os

from neo4j import GraphDatabase

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from graph.data import network_tables


def load(uri: str | None = None, user: str | None = None, password: str | None = None) -> dict:
    uri = uri or os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = user or os.getenv("NEO4J_USER", "neo4j")
    password = password or os.getenv("NEO4J_PASSWORD", "")
    t = network_tables()

    driver = GraphDatabase.driver(uri, auth=(user, password))
    with driver.session() as s:
        s.run("MATCH (n) DETACH DELETE n")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (s:Supplier) REQUIRE s.id IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (m:Material) REQUIRE m.id IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (l:Level) REQUIRE l.name IS UNIQUE")

        s.run("""UNWIND $rows AS r
                 MERGE (m:Material {id: r.Product})
                 SET m.description = r.ProductDescription, m.group = r.ProductGroup,
                     m.unit = r.BaseUnit, m.avg_weekly_demand = r.AvgWeeklyDemand,
                     m.avg_weekly_orders = r.AvgWeeklyOrders""",
              rows=t["materials"].to_dict("records"))

        s.run("""UNWIND $rows AS r
                 MERGE (s:Supplier {id: r.Supplier}) SET s.name = r.SupplierName
                 WITH s, r MATCH (m:Material {id: r.Product})
                 MERGE (s)-[e:SUPPLIES]->(m)
                 SET e.lead_time_weeks = r.LeadTimeWeeks, e.moq = r.MOQ, e.price = r.NetPriceAmount,
                     e.on_time_rate = r.OnTimeDeliveryRate, e.is_main = r.IsMainSupplier,
                     e.weekly_capacity = r.WeeklyCapacityQuantity""",
              rows=t["supplies"].to_dict("records"))

        s.run("""UNWIND $rows AS r
                 MERGE (l:Level {name: r.Level})
                 WITH l, r MATCH (m:Material {id: r.Product})
                 MERGE (m)-[e:STOCKED_AT]->(l)
                 SET e.stock = r.StockQuantity, e.backlog = r.BacklogQuantity, e.week = r.WeekStart""",
              rows=t["stock"].to_dict("records"))

        counts = s.run("""MATCH (n) WITH count(n) AS nodes
                          MATCH ()-[r]->() RETURN nodes, count(r) AS rels""").single()
    driver.close()
    return {"nodes": counts["nodes"], "relationships": counts["rels"]}


if __name__ == "__main__":
    print(load())
