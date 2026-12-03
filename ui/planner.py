"""The building blocks of the Scenario page: question, agent messages, plan table, recommendation.

Every function only draws what it gets. The numbers come from the agents and from simulate().
"""

from html import escape

from contracts.models import Alert, CoordinatorResult, Kpis, Scenario
from ui.style import NAVY, TONES, html, icon

AGENTS = {  # agent -> (name on the page, icon, tone)
    "demand": ("Demand agent", "trend", "blue"),
    "inventory": ("Inventory agent", "box", "green"),
    "procurement": ("Procurement agent", "distributor", "orange"),
    "production": ("Production agent", "manufacturer", "navy"),
}

CSS = f"""
<style>
.st-key-question_box [data-testid="stChatInput"] > div {{ background: #fff; border-radius: 16px; }}
.ask {{ margin: 22px 0 10px auto; width: fit-content; max-width: 80%; background: {NAVY}; color: #fff;
        padding: 12px 18px; border-radius: 18px 18px 4px 18px; font-size: 15px; }}
.understood {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 4px 0 8px; font-size: 14px; color: #6b7280; }}
.understood span {{ background: #e8edf6; color: {NAVY}; font-weight: 600; padding: 5px 12px; border-radius: 999px; }}
.msg {{ display: flex; gap: 14px; background: #fff; border: 1px solid #e7e9ee; border-radius: 16px; padding: 14px 18px;
        margin-bottom: 10px; animation: msg-in .3s ease-out; }}
.msg .ic {{ flex: none; width: 40px; height: 40px; border-radius: 12px; display: grid; place-items: center; }}
.msg .who {{ font-size: 13px; font-weight: 700; color: #111827; }}
.msg .text {{ font-size: 15px; line-height: 1.5; color: #374151; overflow-wrap: anywhere; }}
.msg .why {{ font-size: 13px; line-height: 1.5; color: #6b7280; margin-top: 4px; }}
.placeholder-tag {{ font-size: 11px; font-weight: 600; color: #92610a; background: #fdf0d5; padding: 2px 8px;
                    border-radius: 999px; margin-left: 8px; white-space: nowrap; }}
.round {{ border-left: 4px solid #ffb547; background: #fff8ec; border-radius: 0 14px 14px 0; padding: 12px 18px; margin-bottom: 10px;
          font-size: 14px; line-height: 1.5; color: #5c430f; }}
.working {{ display: flex; align-items: center; gap: 12px; padding: 10px 4px; font-size: 14px; font-weight: 600; color: #6b7280; }}
.working i {{ width: 18px; height: 18px; border-radius: 50%; border: 3px solid #d5dcea; border-top-color: {NAVY};
              animation: spin .8s linear infinite; }}
.advice {{ background: linear-gradient(120deg, {NAVY} 0%, #1f3f78 100%); color: #fff; border-radius: 20px; padding: 24px 28px; margin: 14px 0; }}
.advice .small {{ font-size: 12px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: rgba(255,255,255,.7); }}
.advice .name {{ font-size: 28px; font-weight: 800; letter-spacing: -.02em; margin: 4px 0 8px; }}
.advice .text {{ font-size: 15px; line-height: 1.55; color: rgba(255,255,255,.9); }}
.plans-wrap {{ overflow-x: auto; background: #fff; border: 1px solid #e7e9ee; border-radius: 18px; padding: 6px 18px; margin-bottom: 14px; }}
.plans {{ width: 100%; border-collapse: collapse; font-size: 14px; color: #111827; margin: 0 !important; }}
.plans th, .plans td {{ border: 0 !important; border-bottom: 1px solid #eef0f3 !important; padding: 13px 10px !important;
                        text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.plans th {{ font-size: 12px; font-weight: 600; color: #6b7280; }}
.plans th:first-child, .plans td:first-child {{ text-align: left; font-weight: 600; }}
.plans tr {{ border: 0 !important; }}
.plans tr:last-child td {{ border-bottom: 0 !important; }}
.plans tr.old td {{ color: #6b7280; }}
.plans tr.best td {{ background: #eef4fd; }}
.plans .star {{ font-size: 11px; font-weight: 700; color: #fff; background: {NAVY}; padding: 3px 9px; border-radius: 999px; margin-left: 8px; }}
.plans .low {{ color: #b42318; font-weight: 700; }}
.plans .ok {{ color: #0a7d5f; font-weight: 700; }}
@keyframes msg-in {{ from {{ opacity: 0; transform: translateY(8px); }} }}
@keyframes spin {{ to {{ transform: rotate(360deg); }} }}
</style>
"""


def _text(text: str) -> tuple[str, str]:
    """Texts of the fake agents start with [stub]: show that as a small tag, so nobody takes them for real."""
    if text.startswith("[stub]"):
        return escape(text.removeprefix("[stub]").strip()), '<span class="placeholder-tag">placeholder</span>'
    return escape(text), ""


def show_trigger(trigger: str | Alert) -> None:
    text = trigger.reason if isinstance(trigger, Alert) else trigger
    html(f'<div class="ask">{escape(text)}</div>')


def show_scenario(scenario: Scenario, product_names: dict, supplier_names: dict) -> None:
    """What Claude understood, so the planner can see a misunderstanding at once."""
    parts = [product_names.get(p, p) for p in scenario.products] or ["All products"]
    if scenario.demand_uplift_pct:
        parts.append(f"Demand {scenario.demand_uplift_pct:+g}% for {scenario.uplift_weeks or 'all'} weeks")
    if scenario.delayed_supplier:
        name = supplier_names.get(scenario.delayed_supplier, "")
        parts.append(f"{scenario.delayed_supplier} {name} {scenario.supplier_delay_weeks} weeks late")
    if scenario.start_week:
        parts.append(f"From {scenario.start_week:%d %b %Y}")
    html('<div class="understood">I understood: ' + "".join(f"<span>{escape(p)}</span>" for p in parts) + "</div>")


def show_proposal(proposal) -> None:
    name, ic, tone = AGENTS[proposal.agent.value]
    bg, fg = TONES[tone]
    summary, tag = _text(proposal.summary)
    why = _text(proposal.rationale)[0]
    why = f'<div class="why">{why}</div>' if why and why != summary else ""
    html(f'<div class="msg"><div class="ic" style="background:{bg}">{icon(ic, 20, fg)}</div>'
         f'<div><div class="who">{name}{tag}</div><div class="text">{summary}</div>{why}</div></div>')


def show_second_round(best: float, missing: dict, product_names: dict, target: int) -> None:
    units = ", ".join(f"{quantity:,} × {escape(product_names.get(p, p))}" for p, quantity in missing.items())
    html(f'<div class="round"><b>The best plan delivers only {best}% on time, below the {target}% target.</b><br>'
         f'Still missing: {units}. Procurement and Production try again.</div>')


def working(text: str) -> str:
    return f'<div class="working" role="status"><i></i>{escape(text)}</div>'


def show_recommendation(result: CoordinatorResult) -> None:
    text, tag = _text(result.explanation)
    html(f'<div class="advice"><div class="small">Recommended plan{tag}</div>'
         f'<div class="name">{escape(result.recommended)}</div><div class="text">{text}</div></div>')


def show_plans(result: CoordinatorResult, target: int) -> None:
    def row(name: str, kpis: Kpis, css: str = "", star: str = "") -> str:
        good = "ok" if kpis.service_level_pct >= target else "low"
        return (f'<tr class="{css}"><td>{escape(name)}{star}</td><td><span class="{good}">{kpis.service_level_pct:.1f}%</span></td>'
                f"<td>{kpis.stockout_units:,}</td><td>€{kpis.inventory_cost_eur:,.0f}</td>"
                f"<td>€{kpis.purchase_cost_eur:,.0f}</td><td>{kpis.bullwhip_ratio:.1f}×</td></tr>")

    rows = row("Today's way of ordering", result.baseline, "old")
    for option in result.options:
        best = option.name == result.recommended
        rows += row(option.name, option.kpis, "best" if best else "", '<span class="star">Recommended</span>' if best else "")
    html('<div class="plans-wrap"><table class="plans"><thead><tr><th>Plan</th><th>On time</th><th>Units late</th>'
         f"<th>Storage cost</th><th>Purchase cost</th><th>Bullwhip</th></tr></thead><tbody>{rows}</tbody></table></div>")
