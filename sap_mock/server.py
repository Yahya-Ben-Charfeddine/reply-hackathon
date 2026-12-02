"""
Mock S/4HANA – same paths, entity names and field names as the real OData v2 APIs.
Going live = change the base URL + authentication, nothing else.

Run:   uvicorn sap_mock.server:app --reload --port 8000
Docs:  http://localhost:8000/docs

Real APIs copied (check details on api.sap.com):
  API_PRODUCT_SRV            A_Product, A_ProductPlantMRPArea
  API_BUSINESS_PARTNER       A_Supplier
  API_PURCHASEORDER_PROCESS_SRV  A_PurchaseOrder        (simplified, flat)
  API_PURCHASEREQ_PROCESS_SRV    A_PurchaseRequisitionHeader (+ deep insert to_PurchaseReqnItem)
Not a standard S/4 API (would come from IBP / analytics):
  /custom/demand, /custom/orders, /custom/inventory, /custom/supplier_info
"""

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PR_STORE = Path(__file__).resolve().parent / "purchase_requisitions.json"
ODATA = "/sap/opu/odata/sap"

app = FastAPI(title="Mock S/4HANA", version="1.0")


# ---------------------------------------------------------------- helpers

def _csv(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / f"{name}.csv")


def _apply_query(rows: list[dict], params: dict) -> list[dict]:
    """Minimal OData: $filter (Field eq 'x' [and ...]), $select, $top, $skip."""
    flt = params.get("$filter")
    if flt:
        for field, value in re.findall(r"(\w+)\s+eq\s+'?([^' ]+)'?", flt):
            rows = [r for r in rows if str(r.get(field)) == value]
    if params.get("$skip"):
        rows = rows[int(params["$skip"]):]
    if params.get("$top"):
        rows = rows[: int(params["$top"])]
    if params.get("$select"):
        keep = [f.strip() for f in params["$select"].split(",")]
        rows = [{k: r[k] for k in keep if k in r} for r in rows]
    return rows


def _odata(entity: str, rows: list[dict]) -> dict:
    for r in rows:
        r["__metadata"] = {"type": entity}
    return {"d": {"results": rows}}


def _records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.to_json(orient="records", date_format="iso"))


def _sap_date(d: date) -> str:
    ms = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
    return f"/Date({ms})/"


def _parse_date(v: Any) -> date:
    """Accepts '2026-12-14', '2026-12-14T00:00:00' or SAP '/Date(1765670400000)/'."""
    s = str(v)
    m = re.match(r"/Date\((\d+)\)/", s)
    if m:
        return datetime.fromtimestamp(int(m.group(1)) / 1000, tz=timezone.utc).date()
    return date.fromisoformat(s[:10])


def _load_prs() -> list[dict]:
    return json.loads(PR_STORE.read_text()) if PR_STORE.exists() else []


def _save_prs(prs: list[dict]) -> None:
    PR_STORE.write_text(json.dumps(prs, indent=2))


# ---------------------------------------------------------------- master data

@app.get(f"{ODATA}/API_PRODUCT_SRV/A_Product")
def products(request: Request):
    p = _csv("products")
    rows = [{"Product": r.Product, "ProductType": "FERT", "ProductGroup": r.ProductGroup,
             "BaseUnit": r.BaseUnit, "ProductDescription": r.ProductDescription}
            for r in p.itertuples()]
    return _odata("API_PRODUCT_SRV.A_ProductType", _apply_query(rows, dict(request.query_params)))


@app.get(f"{ODATA}/API_PRODUCT_SRV/A_ProductPlantMRPArea")
def product_plant_mrp(request: Request):
    p = _csv("products")
    rows = [{"Product": r.Product, "Plant": r.Plant, "MRPArea": r.Plant,
             "SafetyStockQuantity": str(r.SafetyStockQuantity),
             "MinimumLotSizeQuantity": str(r.MinimumLotSizeQuantity)}
            for r in p.itertuples()]
    return _odata("API_PRODUCT_SRV.A_ProductPlantMRPAreaType",
                  _apply_query(rows, dict(request.query_params)))


@app.get(f"{ODATA}/API_BUSINESS_PARTNER/A_Supplier")
def suppliers(request: Request):
    s = _csv("suppliers").drop_duplicates("Supplier")
    rows = [{"Supplier": r.Supplier, "SupplierName": r.SupplierName} for r in s.itertuples()]
    return _odata("API_BUSINESS_PARTNER.A_SupplierType", _apply_query(rows, dict(request.query_params)))


@app.get(f"{ODATA}/API_PURCHASEORDER_PROCESS_SRV/A_PurchaseOrder")
def purchase_orders(request: Request):
    rows = _records(_csv("supplier_deliveries"))
    return _odata("API_PURCHASEORDER_PROCESS_SRV.A_PurchaseOrderType",
                  _apply_query(rows, dict(request.query_params)))


# ---------------------------------------------------------------- purchase requisition

PR_EXAMPLE = {
    "PurchaseRequisitionType": "NB",
    "PurchaseReqnDescription": "Created by AI agents",
    "to_PurchaseReqnItem": {"results": [
        {"Material": "CEM-1001", "Plant": "DE01", "RequestedQuantity": "4000",
         "DeliveryDate": "2026-12-21T00:00:00", "FixedSupplier": "SUP-200"}]},
}


@app.post(f"{ODATA}/API_PURCHASEREQ_PROCESS_SRV/A_PurchaseRequisitionHeader", status_code=201)
def create_purchase_requisition(
    body: dict = Body(..., openapi_examples={"cement": {"summary": "4000 bags cement from SUP-200",
                                                        "value": PR_EXAMPLE}}),
):
    items_in = body.get("to_PurchaseReqnItem", {})
    items_in = items_in.get("results", items_in) if isinstance(items_in, dict) else items_in
    if not items_in:
        raise HTTPException(400, "to_PurchaseReqnItem must contain at least one item")

    known = set(_csv("products").Product)
    prs = _load_prs()
    number = f"{10000001 + len(prs):010d}"          # 0010000001, 0010000002, ...
    items_out = []
    for i, it in enumerate(items_in, start=1):
        material = it.get("Material")
        if material not in known:
            return JSONResponse(status_code=400, content={"error": {
                "code": "MEPO/001", "message": {"lang": "en", "value": f"Material {material} does not exist"}}})
        qty = float(it.get("RequestedQuantity", 0))
        if qty <= 0:
            raise HTTPException(400, f"Item {i}: RequestedQuantity must be > 0")
        items_out.append({
            "PurchaseRequisition": number,
            "PurchaseRequisitionItem": str(i * 10),
            "Material": material,
            "Plant": it.get("Plant", "DE01"),
            "RequestedQuantity": f"{qty:.3f}",
            "BaseUnit": it.get("BaseUnit", ""),
            "DeliveryDate": _sap_date(_parse_date(it["DeliveryDate"])),
            "FixedSupplier": it.get("FixedSupplier", ""),
            "PurchaseRequisitionPrice": str(it.get("PurchaseRequisitionPrice", "0")),
            "PurReqnItemCurrency": it.get("PurReqnItemCurrency", "EUR"),
        })

    header = {
        "PurchaseRequisition": number,
        "PurchaseRequisitionType": body.get("PurchaseRequisitionType", "NB"),
        "PurchaseReqnDescription": body.get("PurchaseReqnDescription", "Created by AI agents"),
        "CreationDate": _sap_date(date.today()),
        "to_PurchaseReqnItem": {"results": items_out},
    }
    prs.append(header)
    _save_prs(prs)
    return {"d": header}


@app.get(f"{ODATA}/API_PURCHASEREQ_PROCESS_SRV/A_PurchaseRequisitionHeader")
def list_purchase_requisitions(request: Request):
    rows = _load_prs()
    return _odata("API_PURCHASEREQ_PROCESS_SRV.A_PurchaseRequisitionHeaderType",
                  _apply_query(rows, dict(request.query_params)))


@app.delete("/custom/reset")
def reset():
    """Deletes all created purchase requisitions (use before the demo)."""
    PR_STORE.unlink(missing_ok=True)
    return {"ok": True}


# ---------------------------------------------------------------- planning data (not standard S/4)

@app.get("/custom/{table}")
def custom(table: str, request: Request):
    allowed = {"demand": "customer_demand", "orders": "orders", "inventory": "inventory",
               "supplier_info": "suppliers", "products": "products"}
    if table not in allowed:
        raise HTTPException(404, f"Unknown table, use one of {sorted(allowed)}")
    rows = _records(_csv(allowed[table]))
    return {"results": _apply_query(rows, dict(request.query_params))}


@app.get("/health")
def health():
    return {"status": "ok", "mode": "mock"}
