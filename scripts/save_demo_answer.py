"""Run the agents once for the live-replay alert (26 Oct, Rheinkalk) and save the answer for the demo.

    python scripts/save_demo_answer.py

Needs the internet and the API key once. Afterwards the demo can show the answer from demo/alert_answer.json.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.trigger import run  # noqa: E402
from tools.replay import replay_frames  # noqa: E402
from ui.saved_answer import page_steps, save_answer  # noqa: E402

alert = next(frame["alert"] for frame in replay_frames() if frame["alert"])  # the week Play stops at
print(f"Alert: {alert.reason}\nThe agents are working, about 20 seconds ...")
steps = page_steps(alert, run(alert))
result = steps[-1][1]["result"]
print(f"Recommended: {result.recommended}")
print(f"Saved: {save_answer(alert, steps)}")
