"""Run the whole flow in the terminal:  python run.py "What if demand rises 30%?" """

import sys

from agents.graph import graph
from agents.parser import QuestionError

question = " ".join(sys.argv[1:]) or "What if cement demand rises 30% for 12 weeks and SUP-100 is 4 weeks late?"
print(f"Question: {question}\n")

try:
    # "updates" gives us each agent's output as soon as it finishes
    for step in graph.stream({"question": question, "mode": "coordinated"}, stream_mode="updates"):
        for node, output in step.items():
            if node == "parser":
                print(f"Scenario: {output['scenario']}\n")
            for proposal in output.get("proposals", []):
                print(f"{proposal.agent.value:12} {proposal.summary}")
            if "result" in output:
                result = output["result"]
except QuestionError as error:
    sys.exit(str(error))

print(f"\n{'Plan':20}{'Service':>9}{'Bullwhip':>10}")
print(f"{'baseline':20}{result.baseline.service_level_pct:>8}%{result.baseline.bullwhip_ratio:>10}")
for option in result.options:
    print(f"{option.name:20}{option.kpis.service_level_pct:>8}%{option.kpis.bullwhip_ratio:>10}")
print(f"\nRecommended: {result.recommended}\n{result.explanation}")
