"""The Scenario page: question in, agents' messages and plans out. Claude is replaced by a fixed answer."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from agents import parser
from contracts.models import Scenario

HOME = str(Path(__file__).resolve().parents[1] / "app" / "Home.py")


@pytest.fixture
def page(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    return AppTest.from_file(HOME, default_timeout=120).run().switch_page("pages/3_Scenario.py").run()


def _ask(page, monkeypatch, scenario):
    monkeypatch.setattr(parser, "ask_claude", lambda question: scenario)
    page.chat_input[0].set_value("What if <b>cement</b> is late?").run()
    assert not page.exception
    return "\n".join(m.value for m in page.markdown)


def test_question_shows_agents_and_plans(page, monkeypatch):
    scenario = Scenario(products=["CEM-1001"], delayed_supplier="SUP-100", supplier_delay_weeks=4)
    text = _ask(page, monkeypatch, scenario)
    for expected in ["I understood", "Demand Intelligence Agent", "Supplier Agent", "Recommended plan", "Alternative supplier"]:
        assert expected in text
    assert "<b>cement</b>" not in text  # what the planner types is never run as HTML

    page.run()  # the answer stays on the page after a rerun
    assert "Recommended plan" in "\n".join(m.value for m in page.markdown)


def test_alert_on_home_starts_the_agents(monkeypatch):
    monkeypatch.setattr(parser, "ask_claude", lambda question: pytest.fail("an alert needs no question"))
    page = AppTest.from_file(HOME, default_timeout=120).run()
    page.button(key="solve_SUP-100").click().run()  # one click: opens the Scenario page and starts
    assert not page.exception
    text = "\n".join(m.value for m in page.markdown)
    for expected in ["What if Rheinkalk Rohstoffe GmbH (SUP-100) is 3 weeks late for Adhesive, Cement and Insulation?",
                     "From the alert", "Planning for", "Demand Intelligence Agent", "Recommended plan"]:
        assert expected in text
    assert "alert" not in page.session_state  # it starts only once


def test_vague_question_shows_the_hint(page, monkeypatch):
    text = _ask(page, monkeypatch, Scenario())
    assert "Please say how much demand changes" in page.warning[0].value
    assert "Recommended plan" not in text


def test_missing_key_is_explained(page, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    page.chat_input[0].set_value("What if cement demand rises 30%?").run()
    assert "ANTHROPIC_API_KEY" in page.error[0].value


def test_agent_texts_are_easy_to_read():
    from ui.planner import with_names
    text = with_names("CEM-1001 runs out 2026-12-04: 24268 units, 4,000 from SUP-100", {"CEM-1001": "Cement"})
    assert text == "Cement runs out 4 Dec: 24,268 units, 4,000 from SUP-100"


@pytest.fixture
def practice_sap(monkeypatch, tmp_path):
    """The practice SAP, with its own empty storage, so tests never touch the demo data."""
    from sap_mock import client, server
    monkeypatch.setenv("SAP_MOCK_URL", "http://127.0.0.1:9")  # nothing runs there: SAP runs inside the test
    monkeypatch.setattr(server, "PR_STORE", tmp_path / "requests.json")
    sap = client.SapClient()
    monkeypatch.setattr(client, "get_client", lambda: sap)
    return server


def _choose_and_approve(page, plan):
    page.radio(key="chosen_plan").set_value(plan).run()
    page.button(key="approve").click().run()
    assert not page.exception
    return "\n".join(m.value for m in page.markdown)


def test_approve_creates_one_purchase_request(page, monkeypatch, practice_sap):
    _ask(page, monkeypatch, Scenario(products=["CEM-1001"], delayed_supplier="SUP-100", supplier_delay_weeks=4))
    assert practice_sap._load_prs() == []  # nothing is sent before the click
    text = _choose_and_approve(page, "Alternative supplier")
    assert "Purchase request 0010000001 created" in text

    page.run()  # no second request, and the button is gone
    assert len(practice_sap._load_prs()) == 1
    assert not [b for b in page.button if b.key == "approve"]

    _ask(page, monkeypatch, Scenario(products=["CEM-1001"], demand_uplift_pct=30))
    assert page.button(key="approve")  # a new answer can be approved again


def test_the_plant_is_told_and_only_the_calm_orders_go_to_sap(page, monkeypatch, practice_sap):
    _ask(page, monkeypatch, Scenario(products=["CEM-1001"], delayed_supplier="SUP-100", supplier_delay_weeks=4))
    text = _choose_and_approve(page, "Pre-build")
    assert "created" in text and "tell your plant" in text
    [request] = practice_sap._load_prs()
    assert {item["Material"] for item in request["to_PurchaseReqnItem"]["results"]} == {"CEM-1001"}


def test_calm_orders_come_from_the_simulation():
    from contracts.models import Kpis, PlanOption
    from tools.simulation import simulate_detail
    from ui.approval import calm_orders

    scenario = Scenario(products=["CEM-1001", "ADH-1007"], delayed_supplier="SUP-100", supplier_delay_weeks=2)
    plan = PlanOption(name="Coordinated ordering only", actions=[], tradeoffs="",
                      kpis=Kpis(service_level_pct=100, stockout_units=0, avg_inventory_units=0, inventory_cost_eur=0,
                                purchase_cost_eur=0, bullwhip_ratio=1))
    traces = simulate_detail(scenario, [], "coordinated")[1]
    orders = calm_orders(plan, scenario)
    assert orders and all(o.supplier == "SUP-100" and o.week == traces[o.product].WeekStart.iloc[0] for o in orders)
    assert [o.quantity for o in orders] == [int(traces[o.product].ManufacturerOrders.iloc[0]) for o in orders]


def test_a_failed_request_is_not_shown_as_approved(page, monkeypatch, practice_sap):
    _ask(page, monkeypatch, Scenario(products=["CEM-1001"], delayed_supplier="SUP-100", supplier_delay_weeks=4))
    monkeypatch.setattr("sap_mock.client.SapClient.create_purchase_requisition", lambda *a: 1 / 0)
    text = _choose_and_approve(page, "Alternative supplier")
    assert "did not confirm" in page.error[0].value and "created" not in text
    assert page.button(key="approve")  # the planner can try again
