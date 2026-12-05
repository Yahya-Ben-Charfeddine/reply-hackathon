"""The building blocks of the Scenario page: question, agent messages, plan table, recommendation.

Every function only draws what it gets. The numbers come from the agents and from simulate().
"""

import re
from datetime import date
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
.msg {{ display: flex; gap: 14px; background: #fff; border: 1px solid #e7e9ee; border-radius: 16px; padding: 10px 16px;
        margin-bottom: 8px; animation: msg-in .3s ease-out; }}
.msg .ic {{ flex: none; width: 36px; height: 36px; border-radius: 12px; display: grid; place-items: center; }}
.msg .who {{ font-size: 13px; font-weight: 700; color: #111827; }}
.msg .text {{ font-size: 15px; line-height: 1.5; color: #374151; overflow-wrap: anywhere; }}
.msg details summary {{ font-size: 13px; font-weight: 600; color: #1f6fd1; cursor: pointer; width: fit-content; }}
.msg .why {{ font-size: 13px; line-height: 1.5; color: #6b7280; margin-top: 4px; }}
.placeholder-tag {{ font-size: 11px; font-weight: 600; color: #92610a; background: #fdf0d5; padding: 2px 8px;
                    border-radius: 999px; margin-left: 8px; white-space: nowrap; }}
.round {{ border-left: 4px solid #ffb547; background: #fff8ec; border-radius: 0 14px 14px 0; padding: 12px 18px; margin-bottom: 10px;
          font-size: 14px; line-height: 1.5; color: #5c430f; }}
.working {{ display: flex; align-items: center; gap: 12px; padding: 10px 4px; font-size: 14px; font-weight: 600; color: #6b7280; }}
.working i {{ width: 18px; height: 18px; border-radius: 50%; border: 3px solid #d5dcea; border-top-color: {NAVY};
              animation: spin .8s linear infinite; }}
.advice {{ background: linear-gradient(120deg, {NAVY} 0%, #1f3f78 100%); color: #fff; border-radius: 20px; padding: 24px 28px; margin: 14px 0;
           display: grid; grid-template-columns: 1fr auto; gap: 28px; align-items: center; }}
.advice .tiles {{ display: flex; gap: 12px; }}
.advice .tiles > div {{ background: rgba(255,255,255,.1); border-radius: 14px; padding: 12px 16px; min-width: 104px; }}
.advice .tiles b {{ display: block; font-size: 26px; font-weight: 800 !important; line-height: 1.25; letter-spacing: -.02em; }}
.advice .tiles span {{ font-size: 12px; color: rgba(255,255,255,.75); white-space: nowrap; }}
@media (max-width: 1000px) {{ .advice {{ grid-template-columns: 1fr; }} }}
.advice .small {{ font-size: 12px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: rgba(255,255,255,.7); }}
.advice .name {{ font-size: 28px; font-weight: 800; letter-spacing: -.02em; margin: 4px 0 8px; }}
.advice .text {{ font-size: 15px; line-height: 1.55; color: rgba(255,255,255,.9); }}
.plans-wrap {{ overflow-x: auto; background: #fff; border: 1px solid #e7e9ee; border-radius: 18px; padding: 6px 18px; margin-bottom: 14px; }}
.plans {{ width: 100%; border-collapse: collapse; font-size: 14px; color: #111827; margin: 0 !important; }}
.plans th, .plans td {{ border: 0 !important; border-bottom: 1px solid #eef0f3 !important; padding: 9px 10px !important;
                        text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.plans th {{ font-size: 12px; font-weight: 600; color: #6b7280; }}
.plans th:first-child, .plans td:first-child {{ text-align: left; font-weight: 600; }}
.plans tr {{ border: 0 !important; }}
.plans tr:last-child td {{ border-bottom: 0 !important; }}
.plans tr.old td {{ color: #6b7280; }}
.plans tr.best td {{ background: #eef4fd; }}
.plans .star {{ font-size: 11px; font-weight: 700; color: #fff; background: {NAVY}; padding: 3px 9px; border-radius: 999px; margin-left: 8px; }}
.plans .note {{ font-size: 13px; font-weight: 400; line-height: 1.45; color: #6b7280; white-space: normal; min-width: 260px; max-width: 420px; margin-top: 3px; }}
.plans .low {{ color: #b42318; font-weight: 700; }}
.plans .ok {{ color: #0a7d5f; font-weight: 700; }}
@keyframes msg-in {{ from {{ opacity: 0; transform: translateY(8px); }} }}
@keyframes spin {{ to {{ transform: rotate(360deg); }} }}
</style>
"""


def short_names(products) -> dict:
    """CEM-1001 -> Cement. Two products in the same group keep their code, so they can't be mixed up."""
    unique = ~products.ProductGroup.duplicated(keep=False)
    return dict(zip(products.Product, products.ProductGroup.str.capitalize().where(unique, products.Product)))


def with_names(text: str, names: dict) -> str:
    """Agents write product codes, 2026-12-14 and 24268; the planner reads names, 14 Dec and 24,268."""
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", lambda m: f"{date.fromisoformat(m.group()):%d %b}".lstrip("0"), text)
    text = re.sub(r"(?<![\d.,-])\d{5,}\b", lambda m: f"{int(m.group()):,}", text)
    return re.sub(r"\b[A-Z]{2,5}-\d+\b", lambda m: names.get(m.group(), m.group()), text)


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


def show_proposal(proposal, product_names: dict) -> None:
    """One line per agent. The reason opens with a click on "Why?"."""
    name, ic, tone = AGENTS[proposal.agent.value]
    bg, fg = TONES[tone]
    summary, tag = _text(with_names(proposal.summary, product_names))
    why = _text(with_names(proposal.rationale, product_names))[0]
    why = f'<details><summary>Why?</summary><div class="why">{why}</div></details>' if why and why != summary else ""
    html(f'<div class="msg"><div class="ic" style="background:{bg}">{icon(ic, 18, fg)}</div>'
         f'<div><span class="who">{name}{tag}</span><div class="text">{summary}</div>{why}</div></div>')


def show_second_round(best: float, missing: dict, product_names: dict, target: int) -> None:
    biggest = sorted(missing.items(), key=lambda item: -item[1])
    units = ", ".join(f"{quantity:,} {escape(product_names.get(p, p))}" for p, quantity in biggest[:3])
    units += f" and {len(biggest) - 3} more" if len(biggest) > 3 else ""
    html(f'<div class="round"><b>Only {best}% on time, the target is {target}%.</b> Second try. Missing: {units}</div>')


def working(text: str) -> str:
    return f'<div class="working" role="status"><i></i>{escape(text)}</div>'


def _euros(amount: float) -> str:
    return f"€{amount / 1e6:.1f}M" if amount >= 1e6 else f"€{amount / 1e3:.0f}k"


def show_recommendation(result: CoordinatorResult, product_names: dict) -> None:
    """The answer at a glance: the plan, three numbers against today, and two sentences."""
    text, tag = _text(with_names(result.explanation, product_names))
    plan = next((o.kpis for o in result.options if o.name == result.recommended), result.baseline)
    today = result.baseline

    def cost(kpis: Kpis) -> float:
        return kpis.inventory_cost_eur + kpis.purchase_cost_eur

    numbers = [
        ("On time", f"{plan.service_level_pct:.0f}%", f"{today.service_level_pct:.0f}%"),
        ("Total cost", _euros(cost(plan)), _euros(cost(today))),
        ("Order swings", f"{plan.bullwhip_ratio:.1f}×", f"{today.bullwhip_ratio:.1f}×"),
    ]
    tiles = "".join(f'<div><span>{label}</span><b>{new}</b><span>today {old}</span></div>' for label, new, old in numbers)
    html(f'<div class="advice"><div><div class="small">Recommended plan{tag}</div>'
         f'<div class="name">{escape(result.recommended)}</div><div class="text">{text}</div></div>'
         f'<div class="tiles">{tiles}</div></div>')


def show_plans(result: CoordinatorResult, target: int) -> None:
    def row(name: str, kpis: Kpis, css: str = "", star: str = "", note: str = "") -> str:
        good = "ok" if kpis.service_level_pct >= target else "low"
        return (f'<tr class="{css}"><td>{escape(name)}{star}<div class="note">{escape(note)}</div></td><td><span class="{good}">{kpis.service_level_pct:.1f}%</span></td>'
                f"<td>{kpis.stockout_units:,}</td><td>€{kpis.inventory_cost_eur:,.0f}</td>"
                f"<td>€{kpis.purchase_cost_eur:,.0f}</td><td>{kpis.bullwhip_ratio:.1f}×</td></tr>")

    rows = row("Today's way of ordering", result.baseline, "old")
    for option in result.options:
        best = option.name == result.recommended
        rows += row(option.name, option.kpis, "best" if best else "", '<span class="star">Recommended</span>' if best else "",
                    option.tradeoffs)
    html('<div class="plans-wrap"><table class="plans"><thead><tr><th>Plan</th><th>On time</th><th>Units late</th>'
         f"<th>Storage cost</th><th>Purchase cost</th><th>Bullwhip</th></tr></thead><tbody>{rows}</tbody></table></div>")
