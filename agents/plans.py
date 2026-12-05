"""Plan templates: fixed recipes that turn the agents' actions into complete plans. No AI here.

Each template gets all proposed actions and returns the actions of its plan.
An empty list means: this plan isn't possible for this question.
"""

from collections import Counter

from contracts.models import Action, ActionType, AgentProposal, PlanOption, Scenario
from graph.data import network_tables
from tools.interfaces import simulate


def alternative_supplier(actions: list[Action]) -> list[Action]:
    """Buy everything from the other supplier."""
    return [a for a in actions if a.type == ActionType.SWITCH_SUPPLIER]


def split_order(actions: list[Action]) -> list[Action]:
    """Buy about half from the other supplier and half from the main supplier."""
    plan, was_split = [], False
    orders = alternative_supplier(actions)
    per_product = Counter(order.product for order in orders)
    seen = Counter()
    for order in orders:
        supplies = network_tables()["supplies"]
        offers = supplies[supplies.Product == order.product].set_index("Supplier")
        main = offers.index[offers.IsMainSupplier.astype(bool)][0]
        seen[order.product] += 1
        if per_product[order.product] > 1:  # one order per week: every second one goes to the main supplier
            half = order.quantity if seen[order.product] % 2 else 0
        else:
            half = order.quantity // 2

        # Both parts must reach the minimum order quantity, otherwise keep the order in one piece
        rest = order.quantity - half
        if rest < offers.MOQ[main] or 0 < half < offers.MOQ[order.supplier]:
            plan.append(order)
            continue

        was_split = True
        if half:
            plan.append(order.model_copy(update={
                "quantity": half, "cost_eur": round(half * float(offers.NetPriceAmount[order.supplier]), 2)}))
        plan.append(order.model_copy(update={
            "type": ActionType.PURCHASE, "supplier": main,
            "quantity": rest, "cost_eur": round(rest * float(offers.NetPriceAmount[main]), 2)}))
    return plan if was_split else []


def pre_build(actions: list[Action]) -> list[Action]:
    """Produce more in our own plant: earlier or with overtime."""
    return [a for a in actions if a.type in (ActionType.PREBUILD, ActionType.PRODUCE_OVERTIME)]


def supplier_and_pre_build(actions: list[Action]) -> list[Action]:
    """Use both sources together."""
    orders, production = alternative_supplier(actions), pre_build(actions)
    return orders + production if orders and production else []


TEMPLATES = {
    "Alternative supplier": alternative_supplier,
    "Split order": split_order,
    "Pre-build": pre_build,
}
ROUND_2_TEMPLATES = {"Supplier + pre-build": supplier_and_pre_build}  # only if no plan was good enough


NO_ACTIONS = "Coordinated ordering only"  # everyone plans on real demand, nothing extra is bought or produced


def build_plans(scenario: Scenario, proposals: list[AgentProposal], templates: dict = TEMPLATES) -> list[PlanOption]:
    """Fill every template with the agents' actions and test each plan with simulate()."""
    proposed = [action for proposal in proposals for action in proposal.actions]
    filled = {NO_ACTIONS: []} | {name: template(proposed) for name, template in templates.items()}
    plans = []
    for name, actions in filled.items():
        if actions or name == NO_ACTIONS:
            plans.append(PlanOption(
                name=name,
                actions=actions,
                kpis=simulate(scenario, actions, policy="coordinated"),
                tradeoffs="",  # written by the coordinator
            ))
    return plans
