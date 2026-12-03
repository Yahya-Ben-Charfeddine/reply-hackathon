"""Run the whole flow in the terminal.

python run.py "What if demand rises 30%?"     start with a question
python run.py --alert                         start with an alert found in the data (no Claude call for the parser)
"""

import sys

from agents.parser import QuestionError
from agents.trigger import run
from tools.supplier_risk import supplier_alerts

if sys.argv[1:] == ["--alert"]:
    alerts = supplier_alerts()  # reads the deliveries in the CSV, worst supplier first
    if not alerts:
        sys.exit("No alert: all suppliers deliver as usual.")
    trigger = alerts[0]
    print(f"ALERT: {trigger.reason}\nScenario: {trigger.scenario}\n")
else:
    trigger = " ".join(sys.argv[1:]) or "What if cement demand rises 30% for 12 weeks and SUP-100 is 4 weeks late?"
    print(f"Question: {trigger}\n")

try:
    for step, output in run(trigger):
        if step == "parser":
            print(f"Scenario: {output['scenario']}\n")
        for proposal in output.get("proposals", []):
            print(f"{proposal.agent.value:12} {proposal.summary}")
        if output.get("missing_units"):
            best = max(option.kpis.service_level_pct for option in output["options"])
            print(f"\nBest plan reaches only {best}%. Still missing: {output['missing_units']}. Round 2:\n")
        if "result" in output:
            result = output["result"]
except QuestionError as error:
    sys.exit(str(error))

print(f"\n{'Plan':22}{'Service':>9}{'Bullwhip':>10}")
print(f"{'Baseline':22}{result.baseline.service_level_pct:>8}%{result.baseline.bullwhip_ratio:>10}")
for option in result.options:
    print(f"{option.name:22}{option.kpis.service_level_pct:>8}%{option.kpis.bullwhip_ratio:>10}")
    for a in option.actions:
        print(f"    {a.week}  {a.type.value:16} {a.quantity:>6} x {a.product}  {a.supplier or 'own plant'}")
print(f"\nRecommended: {result.recommended}\n{result.explanation}")
