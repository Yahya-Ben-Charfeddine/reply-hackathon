"""The front door: start the agents from a typed question or from an automatic alert."""

from collections.abc import Iterator

from agents.graph import graph
from agents.parser import check
from contracts.models import Alert


def run(trigger: str | Alert, mode: str = "coordinated") -> Iterator[tuple[str, dict]]:
    """Yields (step name, what it wrote on the whiteboard) as soon as each step finishes."""
    if isinstance(trigger, Alert):
        check(trigger.scenario)  # same check as for questions: do the product and supplier exist?
        start = {"mode": mode, "alert_reason": trigger.reason, "scenario": trigger.scenario}
    else:
        start = {"mode": mode, "question": trigger}

    for step in graph.stream(start, stream_mode="updates"):
        yield from step.items()
