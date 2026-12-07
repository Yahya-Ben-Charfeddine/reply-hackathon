"""The last step on the Scenario page: the planner chooses a plan and approves it.

Every plan was tested with coordinated weekly ordering plus its extra actions. So approving sends
next week's calm orders from that test, plus the plan's extra orders, to our practice SAP as one
purchase request. Nothing is sent before the click.
"""

import logging
from html import escape

import pandas as pd
import streamlit as st

from contracts.models import Action, ActionType, CoordinatorResult, PlanOption, Scenario
from ui.style import html, icon, loading

ORDERS = (ActionType.PURCHASE, ActionType.SWITCH_SUPPLIER, ActionType.EXPEDITE)
PRODUCTION = (ActionType.PREBUILD, ActionType.PRODUCE_OVERTIME)
QUANTITY = {"Quantity": st.column_config.NumberColumn(format="localized")}  # 43,287

CSS = """
<style>
.decide { font-family: var(--display); font-size: 20px; font-weight: 700; letter-spacing: -.02em; }
.decide-info { font-size: 14px; line-height: 1.5; color: var(--fg2); margin-bottom: 10px; }
.decide-info .low { color: var(--bad-t); font-weight: 600; }
.approved { margin: 4px 0 10px; align-items: center; font-weight: 400; }
.approved b { display: block; font-family: var(--display); font-size: 18px; }
/* The plans as cards to choose from */
.st-key-chosen_plan [role="radiogroup"] { gap: 10px; }
.st-key-chosen_plan label { border: 1px solid var(--line2); border-radius: 12px; padding: 10px 14px !important; margin: 0 !important; background: var(--card); cursor: pointer;
                            transition: border-color .15s ease, background .15s ease; }
.st-key-chosen_plan label:hover { border-color: var(--cyan); }
.st-key-chosen_plan label:has(input:checked) { border-color: var(--cyan); background: rgba(10,133,212,.06); }
</style>
"""


def _count(number: int, word: str) -> str:
    return f"{number:,} {word}{'' if number == 1 else 's'}"


def already_sent(product: str, supplier: str, arrival) -> int:
    """Units of this product already requested in SAP from this supplier, arriving in the same week."""
    from tools.inventory import monday, sap_requisitions
    prs = sap_requisitions(product)
    same = (prs.Supplier == supplier).to_numpy() & (monday(prs.DeliveryDate) == monday([arrival])[0]).to_numpy()
    return int(prs.RequestedQuantity[same].sum())


def calm_orders(plan: PlanOption, scenario: Scenario) -> list[Action]:
    """Next week's orders of the coordinated ordering, from the same simulation that tested the plan.
    What is already in SAP for that week (an earlier Approve) is not sent again."""
    from tools.interfaces import load_tables
    from tools.simulation import simulate_detail

    suppliers = load_tables()["suppliers"]
    main = suppliers[suppliers.IsMainSupplier.astype(bool)].set_index("Product")
    orders = []
    for product, trace in simulate_detail(scenario, plan.actions, "coordinated")[1].items():
        week = pd.Timestamp(trace.WeekStart.iloc[0]).date()
        supplier = main.Supplier.get(product)
        arrival = week + pd.Timedelta(days=int(main.PlannedDeliveryDurationInDays.get(product, 0)))  # as SAP stores it
        quantity = int(trace.ManufacturerOrders.iloc[0]) - already_sent(product, supplier, arrival)
        if quantity > 0:
            orders.append(Action(type=ActionType.PURCHASE, product=product, week=week, quantity=quantity, supplier=supplier))
    return orders


def orders_to_send(plan: PlanOption, scenario: Scenario) -> list[Action]:
    return calm_orders(plan, scenario) + [a for a in plan.actions if a.type in ORDERS]


def describe(plan: PlanOption, scenario: Scenario) -> str:
    """What the planner says yes to, in one line."""
    calm = calm_orders(plan, scenario)
    extra = [a for a in plan.actions if a.type in ORDERS]
    built = sum(a.quantity for a in plan.actions if a.type in PRODUCTION)
    parts = []
    if calm:
        parts.append(f"{_count(len(calm), 'calm order')} for next week")
    if extra:
        parts.append(f"{_count(len(extra), 'extra order')} to {_count(len({a.supplier for a in extra}), 'supplier')}")
    text = " + ".join(parts).capitalize() + ", sent to SAP" if parts else "Nothing to order next week"
    return text + (f" · {built:,} extra units from your own plant" if built else "")


def send_to_sap(orders: list[Action], plan_name: str) -> dict | None:
    """One purchase request with all orders. None: there is nothing to order."""
    if not orders:
        return None
    from sap_mock import client  # ui/warmup.py has usually loaded it already
    try:
        return client.get_client().create_purchase_requisition(orders, f"AI plan: {plan_name}"[:40])  # SAP allows 40 characters
    except Exception:
        client._client = None  # connect again on the next try
        raise


def show_decision(result: CoordinatorResult, product_names: dict, supplier_names: dict, target: int) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    if "approved" in st.session_state:
        _show_approved(*st.session_state["approved"], product_names, supplier_names)
        return

    with st.container(key="card_decision"):
        _choose(result, target)


def _choose(result: CoordinatorResult, target: int) -> None:
    html('<div class="decide">Your decision</div>')
    plans = {option.name: option for option in result.options}
    name = st.radio("Choose a plan", list(plans), index=list(plans).index(result.recommended), horizontal=True,
                    key="chosen_plan", label_visibility="collapsed")
    plan = plans[name]
    service = plan.kpis.service_level_pct
    low = f' · <span class="low">only {service}% on time, the target is {target}%</span>' if service < target else ""
    html(f'<div class="decide-info">{escape(describe(plan, result.scenario))}{low}</div>')

    if st.button(f"Approve: {name}", type="primary", key="approve"):
        try:
            with loading("Sending the plan to SAP"):
                orders = orders_to_send(plan, result.scenario)
                answer = send_to_sap(orders, plan.name)
        except Exception:  # whatever goes wrong, the planner must know that nothing is confirmed
            logging.exception("The purchase request failed")
            st.error("SAP did not confirm the purchase request. Please try again.")
            return
        st.session_state["approved"] = (plan, answer, orders)  # an answer can be approved only once
        st.rerun()


def _show_approved(plan: PlanOption, answer: dict | None, orders: list[Action], product_names: dict, supplier_names: dict) -> None:
    built = sum(a.quantity for a in plan.actions if a.type in PRODUCTION)
    title = f"Purchase request {answer['PurchaseRequisition']} created" if answer else "Plan approved"
    text = f"You approved: {plan.name}."
    if not answer:
        text += " There is nothing to order next week, so nothing was sent to SAP."
    if built:
        text += f" Please tell your plant to build the {built:,} extra units. This is not sent to SAP."
    html(f'<div class="notice ok approved" role="status">{icon("check", 26)}<div><b>{escape(title)}</b>{escape(text)}</div></div>')
    if answer:
        with st.expander("What was ordered"):
            st.dataframe([{"Order week": a.week, "Product": product_names.get(a.product, a.product), "Quantity": a.quantity,
                           "Supplier": supplier_names.get(a.supplier, a.supplier),
                           "Why": "Extra order of the plan" if a in plan.actions else "Calm weekly order"} for a in orders],
                         hide_index=True, width="stretch", column_config=QUANTITY)
