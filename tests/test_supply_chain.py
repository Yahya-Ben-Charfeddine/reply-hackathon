"""Tests for the Supply Chain network view (Person 4). Uses the local graph, no Neo4j needed."""

import pytest

from graph.tools import alternative_suppliers, graph_snapshot, impact_of_delay
from ui.network import network_svg


@pytest.fixture(autouse=True)
def local_graph(monkeypatch):
    monkeypatch.setenv("GRAPH_MODE", "local")


def names(snapshot):
    return {n["id"]: n["id"] for n in snapshot["nodes"]}


def test_calm_network_shows_every_supplier_and_product():
    snap = graph_snapshot()
    svg = network_svg(snap, None, names(snap), {})
    assert svg.startswith("<svg") and "sc-box delayed" not in svg and "backup" not in svg
    for n in snap["nodes"]:
        assert n["label"] in svg or n["id"] in svg


def test_late_supplier_turns_red_and_backups_light_up():
    late = "SUP-100"
    snap, impact = graph_snapshot(late, 4), impact_of_delay(late, 4)
    at_risk = [a["Product"] for a in impact["affected"] if a["ShortageRisk"] in ("HIGH", "MEDIUM")]
    backups = {p: alternative_suppliers(p, exclude=late)[0]["Supplier"] for p in at_risk if alternative_suppliers(p, exclude=late)}
    svg = network_svg(snap, impact, names(snap), backups)
    assert "sc-box delayed" in svg and f"{late} · 4 weeks late" in svg
    assert svg.count("sc-edge late") == len(impact["affected"])        # every main delivery of the late supplier
    assert svg.count("alt backup") == len(backups)                     # one backup line per product at risk
    for a in impact["affected"]:
        assert f'sc-box {a["ShortageRisk"]}' in svg