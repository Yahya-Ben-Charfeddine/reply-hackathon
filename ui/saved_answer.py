"""A finished answer of the Scenario page, saved as a file: the demo still works without internet or Claude.

    save_answer(trigger, steps)    writes demo/alert_answer.json
    load_answer()                  -> (trigger, steps), exactly what the Scenario page keeps in st.session_state["answer"]

To show a saved answer:
    st.session_state["answer"] = load_answer()
    st.switch_page("pages/3_Scenario.py")

Create the file with: python scripts/save_demo_answer.py
"""

import json
import os
import time
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from contracts import models

ANSWER_FILE = Path(__file__).resolve().parents[1] / "demo" / "alert_answer.json"
PAGE_ONLY = ("forecasts", "projections")  # big tables the page never draws


def page_steps(trigger, run_steps) -> list[tuple[str, dict]]:
    """The steps the way the Scenario page keeps them (see answer() in app/pages/3_Scenario.py)."""
    steps = [("alert", {"scenario": trigger.scenario})] if isinstance(trigger, models.Alert) else []
    return steps + [(step, {k: v for k, v in output.items() if k not in PAGE_ONLY}) for step, output in run_steps]


def _pack(value):
    if isinstance(value, BaseModel):  # remember the type, so it comes back as the same object
        return {"__model__": type(value).__name__, "data": value.model_dump(mode="json")}
    if isinstance(value, (list, tuple)):
        return [_pack(v) for v in value]
    if isinstance(value, dict):
        return {k: _pack(v) for k, v in value.items()}
    return value


def _unpack(value):
    if isinstance(value, dict) and "__model__" in value:
        return getattr(models, value["__model__"]).model_validate(value["data"])
    if isinstance(value, list):
        return [_unpack(v) for v in value]
    if isinstance(value, dict):
        return {k: _unpack(v) for k, v in value.items()}
    return value


def save_answer(trigger, steps: list, path: Path = ANSWER_FILE) -> Path:
    if not steps or "result" not in steps[-1][1]:
        raise ValueError("Only a finished answer can be saved")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"saved": datetime.now().isoformat(timespec="seconds"), "trigger": _pack(trigger),
            "steps": [[step, _pack(output)] for step, output in steps]}
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def load_answer(path: Path = ANSWER_FILE) -> tuple:
    data = json.loads(path.read_text(encoding="utf-8"))
    return _unpack(data["trigger"]), [(step, _unpack(output)) for step, output in data["steps"]]


# --- Demo from the cache (Person 4) -------------------------------------------------------------
# DEMO_ANSWER=saved in .env: the demo alert is answered from the saved file, step by step like a live run,
# with no Claude and no internet. Typed questions always run live.

PAUSE = {"demand": 1.4, "inventory": 1.2, "procurement": 1.2, "production": 1.2,
         "plan_builder": 2.0, "coordinator": 1.6}  # seconds before each step appears, like the agents working


def use_saved() -> bool:
    return os.getenv("DEMO_ANSWER", "").strip().lower() == "saved"


def saved_steps(trigger, path: Path = ANSWER_FILE) -> list | None:
    """The saved steps for this alert, without the leading "alert" step (the page draws that itself), or None.

    Matches on the scenario (supplier, products, delay), not on the wording of the alert."""
    if not isinstance(trigger, models.Alert) or not path.exists():
        return None
    saved_trigger, steps = load_answer(path)
    if saved_trigger.scenario != trigger.scenario:
        return None
    return [(step, output) for step, output in steps if step != "alert"]


def replay(steps: list, speed: float = 1.0):
    """Yield the saved steps the way agents.trigger.run() yields live ones, with short pauses."""
    for step, output in steps:
        time.sleep(PAUSE.get(step, 1.0) * speed)
        yield step, output