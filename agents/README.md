# How to build your agent

Your agent is **one Python function** that does three things:

1. **Tools** calculate the numbers (math).
2. **Claude** explains the numbers (AI).
3. It **returns a proposal** for the coordinator.

A fake version of every agent is already in `stubs.py`. You replace yours with a real one.

| You | Your function | Your new file | Tools you use |
|---|---|---|---|
| Jamil | `demand_agent` | `agents/demand.py` | `forecast` |
| Kacem | `inventory_agent` | `agents/inventory.py` | `project_inventory`, `safety_stock` |
| Yahya | `procurement_agent` | `agents/procurement.py` | `impact_of_delay`, `alternative_suppliers` |
| Jamil | `production_agent` | `agents/production.py` | `capacity` |

## Step 1: Get the latest code

```
git pull origin main
pip install -r requirements.txt
```

Work on your own branch, not on `main`.

## Step 2: Copy the fake agent

1. Create your new file (see the table).
2. Copy your function from `stubs.py` into it.
3. Copy the imports from the top of `stubs.py` too.

## Step 3: Do the math

Replace everything marked `[stub]` with results from your tools:

- `summary`: one simple sentence with your real numbers (Claude improves it in step 5)
- `rationale`: leave it for now, Claude writes it in step 5
- `confidence`: how sure you are, from 0 to 1
- `actions`: what to order or produce (only Procurement and Production)

Keep the function name and the `return` line as they are.

**Procurement and Production run a second time** if no plan delivers 95% of the demand on time. Add the units that are still missing to your quantity, otherwise round 2 changes nothing:

```python
missing = state.get("missing_units", {})           # empty in round 1, e.g. {"CEM-1001": 700} in round 2
quantity = shortage + missing.get(product, 0)
```

## Step 4: Test it alone

Put this at the end of your file and change `inventory_agent` to your function:

```python
if __name__ == "__main__":
    from contracts.models import Scenario
    from tools.interfaces import forecast, project_inventory

    table = forecast("CEM-1001", 12, 30)
    state = {
        "scenario": Scenario(products=["CEM-1001"], demand_uplift_pct=30, uplift_weeks=12,
                             delayed_supplier="SUP-100", supplier_delay_weeks=4),
        "forecasts": {"CEM-1001": table},
        "projections": {"CEM-1001": project_inventory("CEM-1001", table)},
    }
    print(inventory_agent(state)["proposals"][0])
```

Run it with your file name, without `.py`:

```
python -m agents.inventory
```

It works if you see your proposal. You don't need an API key for this step.

## Step 5: Let Claude explain it

Put your API key in your `.env` file. Use your own key and never commit it:

```
ANTHROPIC_API_KEY=your-key
```

Then call `explain()` after your math, for example in Inventory:

```python
from agents.explain import explain

text = explain(
    goal="Keep the service level at 95% or higher",
    facts={"product": "CEM-1001", "shortage_units": 1200, "first_shortage_week": "2027-01-11"},
    fallback="CEM-1001 is 1,200 units short from 2027-01-11.",
)
```

- `goal`: what your agent wants (see below)
- `facts`: the numbers from **your** tools; the ones above are only an example
- If your agent proposes something, put the decision in `facts` too, like `"proposal": "Order 2,000 units from SUP-200"`. Otherwise Claude only describes the situation.
- `fallback`: your simple sentence from step 3, shown if Claude or the internet fails

Use the answer in your proposal: `summary=text.summary, rationale=text.rationale`

| Agent | Goal |
|---|---|
| Demand | Give an accurate forecast and warn about uncertain products |
| Inventory | Keep the service level at 95% or higher |
| Procurement | Keep costs low and orders stable |
| Production | Use the capacity evenly with little overtime |

Run your test from step 4 again. Now you should see Claude's explanation.

## Step 6: Plug it in

In `agents/graph.py`, remove your function from the `agents.stubs` import and import it from your file:

```python
from agents.inventory import inventory_agent
```

Then run everything:

```
python run.py "What if cement demand rises 30% and SUP-100 is 4 weeks late?"
python -m pytest -q
```

If your sentence appears and the tests pass, push your branch and open a pull request. The tests never call Claude, so they are free.

## 4 rules

1. **Numbers come from tools, never from the AI.** Claude only explains them.
2. **Use the codes from the CSV files**, like `CEM-1001` and `SUP-200`.
3. **`week` in an action is a date** (a Monday), not a week number.
4. **Tell the team before you change** `contracts/models.py`, `agents/state.py` or `tools/interfaces.py`.
