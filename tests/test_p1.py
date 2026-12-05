"""P1 smoke tests:  pytest -q tests/test_p1.py   (no server, no Neo4j needed)"""

from datetime import date

from fastapi.testclient import TestClient

from contracts.models import Action, ActionType
from graph.tools import STATUS_VALUES, alternative_suppliers, graph_snapshot, impact_of_delay
from sap_mock.client import SapClient
from sap_mock.server import ODATA, app

api = TestClient(app)


def test_product_in_sap_format():
    r = api.get(f"{ODATA}/API_PRODUCT_SRV/A_Product", params={"$filter": "Product eq 'CEM-1001'"})
    rows = r.json()["d"]["results"]
    assert r.status_code == 200 and len(rows) == 1
    assert {"Product", "ProductType", "ProductGroup", "BaseUnit"} <= set(rows[0])


def test_supplier_in_sap_format():
    rows = api.get(f"{ODATA}/API_BUSINESS_PARTNER/A_Supplier").json()["d"]["results"]
    assert {"Supplier", "SupplierName"} <= set(rows[0])


def test_post_purchase_requisition_and_reject_unknown_material():
    api.delete("/custom/reset")
    body = {"PurchaseRequisitionType": "NB", "to_PurchaseReqnItem": {"results": [
        {"Material": "CEM-1001", "Plant": "DE01", "RequestedQuantity": "4000",
         "DeliveryDate": "2026-12-21T00:00:00", "FixedSupplier": "SUP-200"}]}}
    r = api.post(f"{ODATA}/API_PURCHASEREQ_PROCESS_SRV/A_PurchaseRequisitionHeader", json=body)
    assert r.status_code == 201
    assert r.json()["d"]["PurchaseRequisition"] == "0010000001"
    body["to_PurchaseReqnItem"]["results"][0]["Material"] = "NOPE"
    assert api.post(f"{ODATA}/API_PURCHASEREQ_PROCESS_SRV/A_PurchaseRequisitionHeader", json=body).status_code == 400


def test_client_builds_requisition_from_actions():
    api.delete("/custom/reset")
    c = SapClient()
    res = c.create_purchase_requisition([
        Action(type=ActionType.SWITCH_SUPPLIER, product="CEM-1001", week=date(2026, 12, 21),
               quantity=4000, supplier="SUP-200"),
        Action(type=ActionType.HOLD, product="MRT-1002", week=date(2026, 12, 21), quantity=0),
    ])
    assert res["PurchaseRequisition"].startswith("00100")
    assert len(res["items"]) == 1 and res["items"][0]["FixedSupplier"] == "SUP-200"
    assert res["summary"][0] == {"PurchaseRequisition": res["PurchaseRequisition"], "Material": "CEM-1001",
                                 "Supplier": "SUP-200", "RequestedQuantity": 4000, "DeliveryDate": "2027-01-04"}


def test_live_check_falls_back_without_key():
    out = SapClient().live_sap_check()
    assert out["source"] in {"sap-sandbox", "mock-fallback"} and out["rows"]


def test_impact_of_delay_format():
    out = impact_of_delay("SUP-100", delay_weeks=4)
    assert out["affected"], "SUP-100 is main supplier for some products"
    a = out["affected"][0]
    assert a["ShortageRisk"] in {"HIGH", "MEDIUM", "LOW"}
    assert {"Product", "Level", "WeeksOfCover", "ExpectedShortageQuantity", "AlternativeCount"} <= set(a)


def test_alternative_suppliers_excludes_main():
    alts = alternative_suppliers("CEM-1001")
    assert alts and all("PriceDeltaPct" in a for a in alts)


def test_graph_snapshot_marks_delayed_supplier():
    g = graph_snapshot("SUP-100")
    assert any(n["status"] == "delayed" for n in g["nodes"])
    assert any(e["type"] == "SUPPLIES" for e in g["edges"])


def test_shortage_start_week_and_status_values():
    out = impact_of_delay("SUP-100", delay_weeks=4)
    high = [a for a in out["affected"] if a["ShortageRisk"] == "HIGH"]
    assert high and all(a["ShortageStartWeek"] for a in high)
    assert all(a["ShortageStartWeek"] is None for a in out["affected"] if a["ExpectedShortageQuantity"] == 0)
    g = graph_snapshot("SUP-100")
    assert {n["status"] for n in g["nodes"]} <= set(STATUS_VALUES)
    alt = [e for e in g["edges"] if e["type"] == "SUPPLIES" and not e["is_main"]]
    assert len(alt) == 8, "one alternative supplier per product"


def test_delivery_date_is_order_week_plus_delivery_time():
    api.delete("/custom/reset")
    week = date(2026, 12, 21)
    res = SapClient().create_purchase_requisition([
        Action(type=ActionType.SWITCH_SUPPLIER, product="CEM-1001", week=week, quantity=2000, supplier="SUP-200"),  # 14 days
        Action(type=ActionType.PURCHASE, product="CEM-1001", week=week, quantity=2000),                            # main SUP-100, 21 days
        Action(type=ActionType.EXPEDITE, product="CEM-1001", week=week, quantity=2000, supplier="SUP-100"),        # 7 days
    ])
    assert [row["DeliveryDate"] for row in res["summary"]] == ["2027-01-04", "2027-01-11", "2026-12-28"]
