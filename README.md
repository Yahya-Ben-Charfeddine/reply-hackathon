# Bullwhip Control Tower

Multi-agent planner for a construction-materials supply chain that keeps orders calm (less bullwhip effect).
AI Hackathon @Reply, 7 Dec 2026.

Python makes every number (forecast, stock, digital twin). Claude only understands the question, explains and recommends.
A person approves before anything goes to SAP.

## Setup (once)

Python 3.11.

    python -m venv .venv
    .venv\Scripts\activate            # Windows (Git Bash: source .venv/Scripts/activate)
    pip install -r requirements.txt
    cp .env.example .env              # then put your ANTHROPIC_API_KEY in .env

`.env` is git-ignored. Never commit it.
The data in `data/` is already in the repo: do **not** run `scripts/generate_data.py`, it overwrites it.

## Run the app

    python -m streamlit run app/Home.py

Opens http://localhost:8501. The first visit takes a few seconds (the agents' libraries load once).

| Page | What it shows |
|---|---|
| Home | Stock, slow suppliers, order swings, 3D chain, ▶ Play: the last weeks replayed until an alert fires |
| Overview | Where the bullwhip builds up, level by level |
| Forecast | Demand forecast per product |
| Supply chain | Suppliers, plant and distributor as a network |
| Scenario | Ask a what-if question (or come from an alert): the agents plan, the digital twin tests, you approve |
| Results | Traditional chain vs. our system on the client's five metrics |

Without an API key everything works except asking the agents a new question.

## Demo

1. Before: `rm -f sap_mock/purchase_requisitions.json` (empty practice SAP), then start the app with
   `python -m streamlit run app/Home.py --server.fileWatcherType none` and open Home once.
2. Home → **▶ Play** → the replay stops on 26 Oct 2026: Rheinkalk Rohstoffe (SUP-100) is getting slower.
3. **Find a solution** → the question types itself on the Scenario page and the agents start.
4. Compare the plans → **Approve** → the calm orders are sent to the practice SAP as a purchase requisition.

Backup if Claude or the internet fails: put `DEMO_ANSWER=saved` in `.env` and restart the app.
The demo alert is then answered from `demo/alert_answer.json` (a saved real answer), step by step like a live run.
Typed questions always run live. Refresh the file after agent changes with `python scripts/save_demo_answer.py`.

## The agents

| On the page | Code | Does |
|---|---|---|
| Demand Intelligence Agent | `agents/demand.py` | Forecast, real demand vs. amplified orders |
| Inventory Agent | `agents/inventory_agent.py` | When the stock runs out, how much is missing |
| Supplier Agent | `agents/procurement.py` | Buys the missing units from another supplier |
| Planning Agent | `agents/production.py` | Covers the shortage with the own plant (pre-build, overtime) |
| Coordinating Agent | `agents/coordinator.py` | Picks the plan (≥ 95 % on time, then cost and calm orders) |
| Digital twin | `tools/simulation.py` | Plays every plan week by week; all KPIs come from here |

Flow (LangGraph, `agents/graph.py`): question → parser → Demand → Inventory → Supplier → Planning →
plan builder (digital twin) → round 2 if no plan is good enough → Coordinating Agent → you approve.

Run it in the terminal without the app:

    python run.py "What if cement demand rises 30% for 12 weeks?"
    python run.py --alert

## SAP

`sap_mock/` is a practice S/4HANA with the real OData paths and field names (e.g. `API_PURCHASEREQ_PROCESS_SRV`).
Nothing is sent to a real SAP. `SAP_MODE=sandbox` with `SAP_API_KEY` also reads (read-only) from the
SAP Business Accelerator Hub sandbox; without it the mock is used.

    uvicorn sap_mock.server:app --reload --port 8000     # optional: mock as a server, docs at /docs

## Tests

    pytest -q

## Team

| | Owns |
|---|---|
| Yahya (P1) | SAP mock, graph tools, supplier risk, Supplier Agent |
| Jamil (P2) | Forecast, Demand Intelligence Agent, Planning Agent, Forecast page |
| Yassine (P3) | LangGraph flow, Coordinating Agent, Scenario page, integration |
| Kacem (P4) | Inventory Agent, digital twin, dashboard, live replay, Supply chain and Results pages |

`contracts/models.py` and the signatures in `tools/interfaces.py` are shared: announce changes first.
