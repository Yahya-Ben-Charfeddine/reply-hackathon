"""The building blocks of the Scenario page: question, agent messages, plan table, recommendation.

Every function only draws what it gets. The numbers come from the agents and from simulate().
"""

import re
from datetime import date
from html import escape

from contracts.models import Alert, CoordinatorResult, Kpis, Scenario
import streamlit as st

from ui.style import count_up, html, icon

AGENTS = {  # agent -> (name on the page, icon). The client's names (Johannes, idea C); the code keeps ours
    "demand": ("Demand Intelligence Agent", "trend"),
    "inventory": ("Inventory Agent", "box"),
    "procurement": ("Supplier Agent", "distributor"),
    "production": ("Planning Agent", "manufacturer"),
}

CSS = """
<style>
.st-key-question_box [data-testid="stChatInput"] > div { background: var(--card); border-radius: 16px; box-shadow: var(--shadow);
                                                      border-color: var(--line) !important; }  /* no blue frame when typing */
.st-key-question_box textarea:focus-visible { outline: none !important; }  /* no second box inside */
.ask { margin: 18px 0 10px auto; width: fit-content; max-width: 80%; background: var(--navy); color: var(--on-acc);
       padding: 12px 18px; border-radius: 18px 18px 4px 18px; font-size: 15px; animation: msg-in .3s ease-out; }
.from-alert { display: flex; justify-content: flex-end; align-items: flex-start; gap: 6px; margin: -4px 0 8px auto; max-width: 80%;
              font-size: 12px; color: var(--mute); text-align: right; }
.understood { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 4px 0 8px; font-size: 14px; color: var(--mute); }
.msg { display: flex; gap: 14px; background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 10px 16px;
       margin-bottom: 8px; box-shadow: var(--shadow); animation: msg-in .3s ease-out; }
.msg .ic { flex: none; width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; background: var(--soft); color: var(--blue); }
.msg .who { font-size: 13px; font-weight: 700; }
.msg .text { font-size: 15px; line-height: 1.5; color: var(--fg2); overflow-wrap: anywhere; }
.msg details summary { font-size: 13px; font-weight: 600; color: var(--cyan); cursor: pointer; width: fit-content; }
.msg .why { font-size: 13px; line-height: 1.5; color: var(--mute); margin-top: 4px; }
.placeholder-tag { font-size: 11px; font-weight: 600; color: var(--ink); background: var(--warn); padding: 2px 8px;
                   border-radius: 999px; margin-left: 8px; white-space: nowrap; }
.round { margin-bottom: 10px; animation: msg-in .3s ease-out; }
.working { display: flex; align-items: center; gap: 12px; padding: 10px 4px; font-size: 14px; font-weight: 600; color: var(--fg2); }
.working i { width: 18px; height: 18px; border-radius: 50%; border: 3px solid var(--line2); border-top-color: var(--blue);
             animation: spin .8s linear infinite; }
.advice { background: var(--navy); color: var(--on-acc); border-radius: 18px; padding: 24px 28px; margin: 14px 0; box-shadow: var(--shadow-lg);
          display: grid; grid-template-columns: 1fr auto; gap: 28px; align-items: center; animation: msg-in .3s ease-out; }
.advice .tiles { display: flex; gap: 12px; flex-wrap: wrap; }
.advice .tiles > div { background: rgba(255,255,255,.1); border-radius: 12px; padding: 12px 16px; min-width: 112px; }
.advice .tiles .big { display: block; color: var(--on-acc); font-family: var(--display); font-size: 28px; font-weight: 800; line-height: 1.25; letter-spacing: -.02em; }
.advice .tiles span:not(.big) { font-size: 12px; color: rgba(255,255,255,.8); white-space: nowrap; }
.advice .small { font-size: 12px; font-weight: 600; letter-spacing: .16em; text-transform: uppercase; color: rgba(255,255,255,.8); }
.advice .name { font-family: var(--display); font-size: 30px; font-weight: 800; letter-spacing: -.02em; line-height: 1.2; margin: 4px 0 8px; }
.advice .text { font-size: 15px; line-height: 1.55; color: rgba(255,255,255,.92); }
@media (max-width: 1000px) { .advice { grid-template-columns: 1fr; } }
.tbl tr.old td { color: var(--mute); }
.tbl tr.best td { background: rgba(10,133,212,.06); }
.tbl td .plan { font-weight: 600; }
.tbl .low { color: var(--bad-t); font-weight: 700; }
.tbl .good { color: var(--ok-t); font-weight: 700; }
@keyframes msg-in { from { opacity: 0; transform: translateY(8px); } }
@keyframes spin { to { transform: rotate(360deg); } }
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


def _and(parts: list[str]) -> str:
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else "".join(parts)


def alert_question(alert: Alert, product_names: dict, supplier_names: dict) -> str:
    """The alert as the question a planner would type. Written from the alert's values, never read by Claude."""
    s = alert.scenario
    supplier = supplier_names.get(s.delayed_supplier, s.delayed_supplier)
    products = _and([product_names.get(p, p) for p in s.products])
    text = f"What if {supplier} ({s.delayed_supplier}) is {s.supplier_delay_weeks} weeks late"
    return text + (f" for {products}?" if products else "?")


def show_trigger(trigger: str | Alert, product_names: dict, supplier_names: dict) -> None:
    if isinstance(trigger, Alert):
        html(f'<div class="ask">{escape(alert_question(trigger, product_names, supplier_names))}</div>'
             f'<div class="from-alert"><span>{icon("alert", 14)} From the alert: {escape(trigger.reason)}</span></div>')
    else:
        html(f'<div class="ask">{escape(trigger)}</div>')


_TYPE_JS = """
export default function ({ parentElement, data }) {
  if (parentElement.dataset.typed) return;  // Streamlit calls this again after every rerun: type only once
  parentElement.dataset.typed = "1";
  const box = document.querySelector('[data-testid="stChatInputTextArea"]');
  if (!box) return;
  const setValue = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
  const write = text => { setValue.call(box, text); box.dispatchEvent(new Event("input", { bubbles: true })); };
  let shown = 0;
  const timer = setInterval(() => {
    shown += 1;
    write(data.text.slice(0, shown));
    if (shown >= data.text.length) { clearInterval(timer); setTimeout(() => write(""), data.pause_ms); }  // "sent"
  }, data.letter_ms);
}
"""
_type_component = st.components.v2.component("type_question", html="<span></span>", js=_TYPE_JS, isolate_styles=False)
LETTER_MS, PAUSE_MS = 28, 450


def type_question(text: str) -> int:
    """Types the text into the question box like a person, then clears it. Returns how long that takes (ms)."""
    _type_component(data={"text": text, "letter_ms": LETTER_MS, "pause_ms": PAUSE_MS}, key="type_question")
    return len(text) * LETTER_MS + PAUSE_MS


def show_scenario(scenario: Scenario, product_names: dict, supplier_names: dict, label: str = "I understood") -> None:
    """What Claude understood, so the planner can see a misunderstanding at once."""
    parts = [product_names.get(p, p) for p in scenario.products] or ["All products"]
    if scenario.demand_uplift_pct:
        parts.append(f"Demand {scenario.demand_uplift_pct:+g}% for {scenario.uplift_weeks or 'all'} weeks")
    if scenario.delayed_supplier:
        name = supplier_names.get(scenario.delayed_supplier, "")
        parts.append(f"{scenario.delayed_supplier} {name} {scenario.supplier_delay_weeks} weeks late")
    if scenario.start_week:
        parts.append(f"From {scenario.start_week:%d %b %Y}")
    html(f'<div class="understood">{label}: ' + "".join(f'<span class="pill">{escape(p)}</span>' for p in parts) + "</div>")


def show_proposal(proposal, product_names: dict) -> None:
    """One line per agent. The reason opens with a click on "Why?"."""
    name, ic = AGENTS[proposal.agent.value]
    summary, tag = _text(with_names(proposal.summary, product_names))
    why = _text(with_names(proposal.rationale, product_names))[0]
    why = f'<details><summary>Why?</summary><div class="why">{why}</div></details>' if why and why != summary else ""
    html(f'<div class="msg"><div class="ic">{icon(ic, 18)}</div>'
         f'<div><span class="who">{name}{tag}</span><div class="text">{summary}</div>{why}</div></div>')


def show_second_round(best: float, missing: dict, product_names: dict, target: int) -> None:
    biggest = sorted(missing.items(), key=lambda item: -item[1])
    units = ", ".join(f"{quantity:,} {escape(product_names.get(p, p))}" for p, quantity in biggest[:3])
    units += f" and {len(biggest) - 3} more" if len(biggest) > 3 else ""
    html(f'<div class="notice round" role="status">{icon("alert", 18)}<div><b>Only {best}% on time, the target is {target}%.</b> '
         f'Second try. Missing: {units}</div></div>')


def working(text: str) -> str:
    return f'<div class="working" role="status"><i></i>{escape(text)}</div>'


def _euros(amount: float) -> str:
    return f"€{amount / 1e6:.1f}M" if amount >= 1e6 else f"€{amount / 1e3:.0f}k"


def _percent(value: float) -> str:
    """99.9 stays 99.9 % (rounding it to 100 % would hide the late units), 100.0 becomes 100 %."""
    return f"{value:.1f}".removesuffix(".0") + "%"


def show_recommendation(result: CoordinatorResult, product_names: dict) -> None:
    """The answer at a glance: the plan, three numbers against today, and two sentences."""
    text, tag = _text(with_names(result.explanation, product_names))
    plan = next((o.kpis for o in result.options if o.name == result.recommended), result.baseline)
    today = result.baseline

    def cost(kpis: Kpis) -> float:
        return kpis.inventory_cost_eur + kpis.purchase_cost_eur

    numbers = [
        ("On time", _percent(plan.service_level_pct), _percent(today.service_level_pct)),
        ("Total cost", _euros(cost(plan)), _euros(cost(today))),
        ("Order swings", f"{plan.bullwhip_ratio:.1f}×", f"{today.bullwhip_ratio:.1f}×"),
    ]
    tiles = "".join(f'<div><span>{label}</span><span class="big">{count_up(new)}</span><span>old way {old}</span></div>' for label, new, old in numbers)
    html(f'<div class="advice"><div><div class="small">Recommended plan{tag}</div>'
         f'<div class="name">{escape(result.recommended)}</div><div class="text">{text}</div></div>'
         f'<div class="tiles">{tiles}</div></div>')


def show_plans(result: CoordinatorResult, target: int) -> None:
    def row(name: str, kpis: Kpis, css: str = "", star: str = "", note: str = "") -> str:
        good = "good" if kpis.service_level_pct >= target else "low"
        return (f'<tr class="{css}"><td><span class="plan">{escape(name)}</span> {star}<small>{escape(note)}</small></td><td class="r"><span class="{good}">{kpis.service_level_pct:.1f}%</span></td>'
                f'<td class="r">{kpis.stockout_units:,}</td><td class="r">€{kpis.inventory_cost_eur:,.0f}</td>'
                f'<td class="r">€{kpis.purchase_cost_eur:,.0f}</td><td class="r">{kpis.bullwhip_ratio:.1f}×</td></tr>')

    rows = row("Old way of ordering", result.baseline, "old", note="today's ordering rules, played through this scenario")
    for option in result.options:
        best = option.name == result.recommended
        rows += row(option.name, option.kpis, "best" if best else "", '<span class="pill p-ok">Recommended</span>' if best else "",
                    option.tradeoffs)
    html('<div class="tbl-wrap plans"><table class="tbl"><thead><tr><th>Plan</th><th class="r">On time</th><th class="r">Units late</th>'
         f'<th class="r">Storage cost</th><th class="r">Purchase cost</th><th class="r">Bullwhip</th></tr></thead><tbody>{rows}</tbody></table></div>')
