# P1 formats – to agree with Kacem (Wednesday)

Kacem builds the Supply Chain page and the "Approve → SAP" panel on top of these.
If something must change, change it here first, then in code.

## 1. `impact_of_delay(supplier_id, delay_weeks=4) -> dict`

```json
{
  "supplier": "SUP-100",
  "supplier_name": "Rheinkalk Rohstoffe GmbH",
  "delay_weeks": 4,
  "high_risk_count": 2,
  "affected": [
    {"Product": "ADH-1007", "ProductDescription": "Tile adhesive C2TE, 25 kg bag", "Level": "MANUFACTURER",
     "StockQuantity": 2539, "AvgWeeklyOrders": 1175, "WeeksOfCover": 2.2,
     "LeadTimeWeeks": 3, "ExpectedShortageQuantity": 5686,
     "ShortageStartWeek": "2026-12-14", "ShortageRisk": "HIGH", "AlternativeCount": 1}
  ]
}
```
- Only products where this supplier is the MAIN supplier.
- `ShortageRisk`: HIGH if cover < lead time + delay, MEDIUM if within 2 extra weeks, else LOW.
- `ShortageStartWeek`: Monday of the first week without enough stock; `null` when the stock lasts until the delayed delivery arrives.
- Sorted HIGH first, then biggest shortage.

## 2. `alternative_suppliers(material_id, exclude=None) -> list[dict]`

```json
[{"Supplier": "SUP-200", "SupplierName": "Baltic Building Materials SIA",
  "NetPriceAmount": 4.79, "PriceDeltaPct": 11.9, "LeadTimeWeeks": 2, "MOQ": 2000,
  "WeeklyCapacityQuantity": 2520, "OnTimeDeliveryRate": 0.95}]
```
Sorted by lead time, then price. Empty list = no alternative.

## 3. `graph_snapshot(delayed_supplier=None, delay_weeks=4) -> dict` (network view)

```json
{"nodes": [{"id": "SUP-100", "label": "Rheinkalk Rohstoffe GmbH", "type": "Supplier", "status": "delayed"},
           {"id": "ADH-1007", "label": "Tile adhesive ...", "type": "Material", "status": "HIGH"},
           {"id": "MANUFACTURER", "label": "Manufacturer", "type": "Level", "status": "ok"}],
 "edges": [{"source": "SUP-100", "target": "ADH-1007", "type": "SUPPLIES", "is_main": true, "lead_time_weeks": 3, "price": 9.24, "status": "delayed"},
           {"source": "SUP-200", "target": "ADH-1007", "type": "SUPPLIES", "is_main": false, "lead_time_weeks": 2, "price": 10.35, "status": "ok"},
           {"source": "ADH-1007", "target": "MANUFACTURER", "type": "STOCKED_AT", "stock": 2539}]}
```
Every product has one main supplier edge (`is_main: true`) and one alternative (`is_main: false`).

Status values (also in code: `graph.tools.STATUS_VALUES` and `STATUS_COLORS`):

| status | on | meaning | colour |
|---|---|---|---|
| `delayed` | supplier node, main edge | this supplier is late in the scenario | red `#d62728` |
| `HIGH` | material | runs out before the delayed delivery arrives | red `#d62728` |
| `MEDIUM` | material | less than 2 weeks of safety left | orange `#ff7f0e` |
| `LOW` | material | enough stock | grey `#8c8c8c` |
| `ok` | anything else | not affected | grey `#8c8c8c` |

Main supplier edge solid, alternative edge dashed.

## 4. Approve → SAP: `get_client().create_purchase_requisition(actions) -> dict`

Input: list of `contracts.models.Action` (only PURCHASE, SWITCH_SUPPLIER, EXPEDITE are sent; HOLD etc. are skipped).

```json
{"PurchaseRequisition": "0010000001",
 "transport": "http",
 "summary": [{"PurchaseRequisition": "0010000001", "Material": "CEM-1001", "Supplier": "SUP-200",
              "RequestedQuantity": 4000, "DeliveryDate": "2026-12-21"}],
 "items": [{"PurchaseRequisition": "0010000001", "PurchaseRequisitionItem": "10",
            "Material": "CEM-1001", "Plant": "DE01", "RequestedQuantity": "4000.000",
            "BaseUnit": "BAG", "DeliveryDate": "/Date(1766275200000)/",
            "FixedSupplier": "SUP-200", "PurchaseRequisitionPrice": "4.79",
            "PurReqnItemCurrency": "EUR"}],
 "payload": { "...": "exact JSON sent to S/4 – show it in an expander, the jury likes it" }}
```
Kacem: show `summary` in the panel (one row per item). `items` is the raw S/4 answer, `payload` what we sent.

Errors: raises `ValueError` if no purchasable action, `httpx.HTTPStatusError` (400) if a material doesn't exist.

## 5. Live SAP proof: `get_client().live_sap_check() -> dict`

`{"source": "sap-sandbox" | "mock-fallback", "rows": [...], "error": null | "..."}`
Show a small green badge "Live SAP API" when source is `sap-sandbox`.

## SAP field names used (checked against SAP's API docs)

| Our data | Real S/4HANA API | Entity | Fields |
|---|---|---|---|
| products.csv | API_PRODUCT_SRV | A_Product | Product, ProductType, ProductGroup, BaseUnit |
| products.csv | API_PRODUCT_SRV | A_ProductPlantMRPArea | Product, Plant, MRPArea, SafetyStockQuantity, MinimumLotSizeQuantity |
| suppliers.csv | API_BUSINESS_PARTNER | A_Supplier | Supplier, SupplierName |
| approved plan | API_PURCHASEREQ_PROCESS_SRV | A_PurchaseRequisitionHeader + to_PurchaseReqnItem | PurchaseRequisitionType, PurchaseReqnDescription / Material, Plant, RequestedQuantity, BaseUnit, DeliveryDate, FixedSupplier, PurchaseRequisitionPrice, PurReqnItemCurrency |

Simplifications (fine for the demo, know them for jury questions):
- Product API uses `Product`, purchase requisition uses `Material` – same ID, SAP just names it differently.
- In real S/4 the description lives in A_ProductDescription; the mock puts it on A_Product for convenience.
- Supplier IDs are "SUP-100" here; in S/4 they are up to 10 characters (e.g. "17300001").
- Prices, lead times, capacity come from `/custom/supplier_info`; in S/4 that's the purchasing info record.

## 6. Supplier risk signal: `tools/supplier_risk.py`

Is a supplier's delivery getting worse? Uses only what was known in week `as_of`
(arrived deliveries + overdue open orders), so the replay loop can call it week by week.

`supplier_risk(as_of=None) -> list[dict]`, one row per supplier, HIGH first:
```json
{"Supplier": "SUP-100", "SupplierName": "Rheinkalk Rohstoffe GmbH", "AsOf": "2026-11-30",
 "RecentDeliveries": 6, "OverdueOrders": 1, "RecentAvgDelayWeeks": 2.0, "NormalAvgDelayWeeks": 0.62,
 "RecentLateShare": 1.0, "MaxRecentDelayWeeks": 3, "RiskLevel": "HIGH",
 "Reason": "deliveries are getting later: 2.0 weeks late on average in the last 8 weeks (normally 0.6), 100% of them late"}
```
- Recent = last 8 weeks, normal = the 52 weeks before that.
- HIGH: at least 0.75 weeks later than normal, at least 1 week late on average, at least half the deliveries late (needs 3+ recent deliveries).
- MEDIUM: at least 0.4 weeks later than normal and 35% late.

`supplier_alerts(as_of=None) -> list[Alert]`: one `Alert` per HIGH supplier, ready for `agents.trigger.run(alert)`.
Scenario = that supplier late by its worst recent delay (min 2 weeks), for all products it is the main supplier of.

In the generated data, Rheinkalk (SUP-100) slows down from orders of 10 Aug 2026 (+2 weeks each).
Replayed week by week, the alert first fires on **2026-10-26** and stays on until today.
(One earlier, genuine bad patch: SUP-200 in late Jan / early Feb 2025.)
`python scripts/generate_data.py --no-disruption` creates the data without the slowdown.
