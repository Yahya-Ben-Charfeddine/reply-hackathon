# Reply Hackathon – Bullwhip & SAP starter

Python 3.11.

    pip install -r requirements.txt
    cp .env.example .env
    python scripts/generate_data.py          # data/*.csv + bullwhip ratios
    pytest -q                                # everything should pass

## P1 (Yahya) – SAP layer + graph
    uvicorn sap_mock.server:app --reload --port 8000     # mock S/4HANA, docs at /docs
    python -m graph.load_graph                           # only with Neo4j running, GRAPH_MODE=neo4j

- sap_mock/server.py   mock S/4HANA (same paths and field names as the real OData APIs)
- sap_mock/client.py   the ONLY way others talk to SAP (get_client()); falls back to in-process mock
- graph/tools.py       impact_of_delay, alternative_suppliers, graph_snapshot (neo4j | local)
- docs/P1_formats.md   output formats agreed with Kacem

contracts/models.py and the signatures in tools/interfaces.py are fixed – announce changes first.
