"""Tests for the numbers behind the 3D scene on Home (Person 4)."""

from contracts.models import Scenario
from tools.compare import level_swings


def test_our_agents_calm_the_orders_at_every_level():
    calm = Scenario(name="Normal half year")
    today, ours = level_swings(calm, policy="baseline"), level_swings(calm, policy="coordinated")
    assert set(ours) == {"distributor", "manufacturer"}
    assert ours["manufacturer"] < today["manufacturer"] and ours["distributor"] < today["distributor"]


def test_the_swing_grows_up_the_chain():
    today = level_swings(Scenario(name="Normal half year"), policy="baseline")
    assert today["manufacturer"] > today["distributor"] > 1      # the bullwhip