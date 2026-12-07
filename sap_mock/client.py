"""
SAP client used by the tools and the dashboard. Nobody else calls URLs directly.

Modes (.env  SAP_MODE):
  mock     -> everything goes to our mock S/4HANA
  sandbox  -> same, PLUS live_sap_check() reads real data from the SAP
              Business Accelerator Hub sandbox (read-only, needs SAP_API_KEY)

Fallbacks, so the demo never dies:
  - mock server not running  -> calls the FastAPI app in-process
  - sandbox down / no key     -> live_sap_check() returns mock data, flagged
"""

import os
from datetime import date

import httpx
import pandas as pd

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from datetime import timedelta

from contracts.models import Action, ActionType

ODATA = "/sap/opu/odata/sap"
BUYABLE = {ActionType.PURCHASE, ActionType.SWITCH_SUPPLIER, ActionType.EXPEDITE}
EXPEDITE_DAYS = 7  # an expedited order arrives after one week (same as tools/inventory.py)


def _date(value: str) -> date:
    """SAP OData v2 date ("/Date(1799020800000)/") or ISO text -> date."""
    if value.startswith("/Date("):
        return date(1970, 1, 1) + timedelta(milliseconds=int(value[6:].split(")")[0].split("+")[0]))
    return date.fromisoformat(value[:10])


class SapClient:
    def __init__(self):
        self.mode = os.getenv("SAP_MODE", "mock")
        self.mock_url = os.getenv("SAP_MOCK_URL", "http://localhost:8000")
        self.sandbox_url = os.getenv("SAP_SANDBOX_URL", "https://sandbox.api.sap.com/s4hanacloud")
        self.api_key = os.getenv("SAP_API_KEY", "")
        self._http = self._connect()

    # ------------------------------------------------------------ transport
    def _connect(self):
        try:
            c = httpx.Client(base_url=self.mock_url, timeout=5)
            c.get("/health").raise_for_status()
            self.transport = "http"
            return c
        except Exception:
            from fastapi.testclient import TestClient
            from sap_mock.server import app
            self.transport = "in-process"
            return TestClient(app)

    def _get(self, path: str, **params) -> list[dict]:
        r = self._http.get(path, params={k: v for k, v in params.items() if v is not None})
        r.raise_for_status()
        body = r.json()
        rows = body["d"]["results"] if "d" in body else body["results"]
        for row in rows:
            row.pop("__metadata", None)
        return rows

    # ------------------------------------------------------------ reads (S/4 format)
    def products(self) -> pd.DataFrame:
        return pd.DataFrame(self._get(f"{ODATA}/API_PRODUCT_SRV/A_Product"))

    def product_plant(self, product: str | None = None) -> pd.DataFrame:
        flt = f"Product eq '{product}'" if product else None
        return pd.DataFrame(self._get(f"{ODATA}/API_PRODUCT_SRV/A_ProductPlantMRPArea", **{"$filter": flt}))

    def suppliers(self) -> pd.DataFrame:
        return pd.DataFrame(self._get(f"{ODATA}/API_BUSINESS_PARTNER/A_Supplier"))

    def supplier_info(self, product: str | None = None) -> pd.DataFrame:
        """Prices, lead times, capacity per supplier and product (info-record style)."""
        flt = f"Product eq '{product}'" if product else None
        return pd.DataFrame(self._get("/custom/supplier_info", **{"$filter": flt}))

    def purchase_orders(self, product: str | None = None) -> pd.DataFrame:
        flt = f"Product eq '{product}'" if product else None
        return pd.DataFrame(self._get(f"{ODATA}/API_PURCHASEORDER_PROCESS_SRV/A_PurchaseOrder",
                                      **{"$filter": flt}))

    def purchase_requisitions(self) -> pd.DataFrame:
        """Items of the purchase requisitions already in SAP (ordered by us, not arrived yet).
        Columns: PurchaseRequisition, Material, RequestedQuantity, DeliveryDate, Supplier ("" = main supplier)"""
        rows = [{"PurchaseRequisition": item["PurchaseRequisition"], "Material": item["Material"],
                 "RequestedQuantity": float(item["RequestedQuantity"]), "DeliveryDate": _date(item["DeliveryDate"]),
                 "Supplier": item.get("FixedSupplier", "")}
                for header in self._get(f"{ODATA}/API_PURCHASEREQ_PROCESS_SRV/A_PurchaseRequisitionHeader")
                for item in header["to_PurchaseReqnItem"]["results"]]
        return pd.DataFrame(rows, columns=["PurchaseRequisition", "Material", "RequestedQuantity", "DeliveryDate", "Supplier"])

    # ------------------------------------------------------------ write
    def create_purchase_requisition(self, actions: list[Action],
                                    description: str = "Created by AI agents") -> dict:
        """Turns approved actions into ONE purchase requisition in S/4 format.
        Returns: {"PurchaseRequisition", "summary", "items", "payload", "transport"}"""
        items = []
        info = self.supplier_info()
        units = self.products().set_index("Product")["BaseUnit"].to_dict()
        for a in actions:
            if a.type not in BUYABLE or a.quantity <= 0:
                continue
            offers = info[info.Product == a.product]
            # a.week is the order week; S/4 wants the date the goods arrive
            offer = offers[offers.Supplier == a.supplier] if a.supplier else offers[offers.IsMainSupplier.astype(bool)]
            price = str(offer.NetPriceAmount.iloc[0]) if a.supplier and len(offer) else ""
            days = EXPEDITE_DAYS if a.type == ActionType.EXPEDITE else \
                int(offer.PlannedDeliveryDurationInDays.iloc[0]) if len(offer) else 0
            delivery = a.week + timedelta(days=days)
            items.append({
                "Material": a.product,
                "Plant": "DE01",
                "RequestedQuantity": str(a.quantity),
                "BaseUnit": units.get(a.product, ""),
                "DeliveryDate": delivery.isoformat() + "T00:00:00",
                "FixedSupplier": a.supplier or "",
                "PurchaseRequisitionPrice": price,
                "PurReqnItemCurrency": "EUR",
            })
        if not items:
            raise ValueError("No purchasable actions (PURCHASE, SWITCH_SUPPLIER, EXPEDITE) to send")

        payload = {"PurchaseRequisitionType": "NB", "PurchaseReqnDescription": description,
                   "to_PurchaseReqnItem": {"results": items}}
        r = self._http.post(f"{ODATA}/API_PURCHASEREQ_PROCESS_SRV/A_PurchaseRequisitionHeader", json=payload)
        r.raise_for_status()
        d = r.json()["d"]
        raw_items = d["to_PurchaseReqnItem"]["results"]
        summary = [{"PurchaseRequisition": d["PurchaseRequisition"], "Material": it["Material"],
                    "Supplier": it["FixedSupplier"], "RequestedQuantity": int(float(it["RequestedQuantity"])),
                    "DeliveryDate": it_in["DeliveryDate"][:10]}
                   for it, it_in in zip(raw_items, items)]
        return {"PurchaseRequisition": d["PurchaseRequisition"],
                "summary": summary,          # simple rows for the dashboard
                "items": raw_items,          # exactly what S/4 returned
                "payload": payload, "transport": self.transport}

    # ------------------------------------------------------------ live SAP proof
    def live_sap_check(self, top: int = 3) -> dict:
        """Reads real products from the SAP Accelerator Hub sandbox.
        Returns {"source": "sap-sandbox" | "mock-fallback", "rows": [...], "error": str|None}"""
        if self.mode == "sandbox" and self.api_key:
            try:
                r = httpx.get(f"{self.sandbox_url}{ODATA}/API_PRODUCT_SRV/A_Product",
                              params={"$top": top, "$select": "Product,ProductType,BaseUnit",
                                      "$format": "json"},
                              headers={"APIKey": self.api_key, "Accept": "application/json"},
                              timeout=8)
                r.raise_for_status()
                rows = r.json()["d"]["results"]
                for row in rows:
                    row.pop("__metadata", None)
                return {"source": "sap-sandbox", "rows": rows, "error": None}
            except Exception as e:
                err = str(e)
        else:
            err = "SAP_MODE is not 'sandbox' or SAP_API_KEY is empty"
        rows = self.products().head(top)[["Product", "ProductType", "BaseUnit"]].to_dict("records")
        return {"source": "mock-fallback", "rows": rows, "error": err}


_client: SapClient | None = None


def get_client() -> SapClient:
    global _client
    if _client is None:
        _client = SapClient()
    return _client
