"""Live mode on Home (Person 4): press Play and the last weeks tick by until the alert fires.

Python prepares every week once (tools.replay), the browser plays them, like ui/live_slider.py.
Python only hears from the browser twice: when Play starts and when the replay stops,
so the page doesn't reload every week.

    shown = live_mode()     # None, or {"alert": Alert, "supplier": supplier_risk row} of the week on screen
"""

import streamlit as st

from tools.replay import replay_frames

STATUS = {"HIGH": ("Slower", "bad"), "MEDIUM": ("Watch", "warn"), "LOW": ("As usual", "ok")}  # as on Home

_CSS = """
.live-top { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.live-eyebrow { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 600; letter-spacing: .14em;
                text-transform: uppercase; color: var(--blue); }
.live-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--mute); }
.live.playing .live-dot { background: var(--blue); animation: live-pulse 1s ease-in-out infinite; }
.live-week { font-family: var(--display); font-size: 26px; font-weight: 800; letter-spacing: -.02em; color: var(--fg);
             margin-top: 4px; font-variant-numeric: tabular-nums; }
.live-play { border: 0; border-radius: 999px; padding: 10px 20px; font-size: 14px; font-weight: 600; cursor: pointer;
             background: var(--grad); color: var(--on-acc); font-family: inherit;
             box-shadow: inset 0 1px 0 rgba(255,255,255,.25), var(--glow, 0 6px 18px -8px rgba(26,111,240,.6));
             transition: transform .15s ease, box-shadow .2s ease; }
.live-play:hover { transform: translateY(-1px);
                   box-shadow: inset 0 1px 0 rgba(255,255,255,.3), var(--glow-lg, 0 12px 26px -8px rgba(26,111,240,.65)); }
.live-play:disabled { opacity: .6; cursor: default; transform: none; }
.live-steps { display: grid; grid-template-columns: repeat(var(--n), 1fr); gap: 4px; margin: 14px 0 6px; }
.live-steps i { height: 6px; border-radius: 99px; background: var(--line); transition: background .3s ease; }
.live-steps i.on { background: var(--blue); }
.live-steps i.hit { background: var(--bad-t); }
.live-row { display: grid; grid-template-columns: minmax(170px, 1.2fr) 2fr 150px 100px; align-items: center; gap: 16px;
            padding: 11px 0; border-top: 1px solid var(--line); }
.live-row:first-of-type { border-top: 0; }
.live-name b { display: block; font-size: 14px; color: var(--fg); }
.live-name small { font-size: 12px; color: var(--mute); }
.live-bar { position: relative; height: 10px; border-radius: 99px; background: var(--line); }
.live-bar b { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 99px; background: var(--blue);
              transition: width .5s ease, background .3s ease; }
.live-bar b.MEDIUM { background: var(--warn-t, var(--warn)); }
.live-bar b.HIGH { background: var(--bad-t); }
.live-bar em { position: absolute; top: -4px; bottom: -4px; width: 2px; margin-left: -1px; border-radius: 1px; background: var(--fg2);
               transition: left .5s ease; }
.live-val { font-size: 14px; font-weight: 700; color: var(--fg); font-variant-numeric: tabular-nums; }
.live-val small { display: block; font-size: 12px; font-weight: 400; color: var(--mute); }
.live-row .pill { justify-self: end; }
.live-foot { font-size: 12px; color: var(--mute); margin-top: 8px; }
@keyframes live-pulse { 50% { opacity: .3; } }
@media (max-width: 800px) { .live-row { grid-template-columns: 1fr 1fr; } }
"""

_HTML = """
<div class="live">
  <div class="live-top">
    <div><div class="live-eyebrow"><i class="live-dot"></i>Live replay · suppliers</div><div class="live-week" aria-live="polite"></div></div>
    <button class="live-play" type="button"></button>
  </div>
  <div class="live-steps" aria-hidden="true"></div>
  <div class="live-rows"></div>
  <div class="live-foot">Bar: average delay of the last 8 weeks. Line: the supplier's normal delay.
  Each week the system only knows the deliveries that had happened by then.</div>
</div>
"""

_JS = """
export default function ({ parentElement, data, setStateValue }) {
  const $ = s => parentElement.querySelector(s), root = $(".live"), frames = data.frames, last = frames.length - 1;
  const button = $(".live-play"), steps = () => parentElement.querySelectorAll(".live-steps i");
  const label = () => `▶ Play the last ${frames.length} weeks`;

  const draw = i => {
    const f = frames[i];
    window.dispatchEvent(new CustomEvent("live-week", { detail: f }));  // the 3D scene on Home listens
    const fact = document.querySelector(".week-fact");  // the week at the top of Home
    if (fact) fact.textContent = (i === last ? "Week of " : "Replay · week of ") + f.week;
    $(".live-week").textContent = "Week of " + f.week;
    steps().forEach((el, k) => { el.className = k > i ? "" : (frames[k].alert ? "hit" : "on"); });
    f.rows.forEach(r => {
      const row = $(`[data-id="${r.id}"]`);
      if (!row) return;
      const bar = row.querySelector(".live-bar b");
      bar.style.width = Math.min(100, 100 * r.delay / data.scale) + "%";
      bar.className = r.level;
      row.querySelector(".live-bar em").style.left = Math.min(100, 100 * r.normal / data.scale) + "%";
      row.querySelector(".live-val").innerHTML = `${r.delay.toFixed(1)} wk late<small>normally ${r.normal.toFixed(1)}</small>`;
      const pill = row.querySelector(".pill");
      pill.className = "pill dot p-" + r.tone;
      pill.textContent = r.status;
    });
  };

  // Streamlit calls this function again after every rerun: build only once, never restart the replay
  if (!root.dataset.ready) {
    root.dataset.ready = "1";
    $(".live-steps").style.setProperty("--n", frames.length);
    $(".live-steps").innerHTML = frames.map(() => "<i></i>").join("");
    $(".live-rows").innerHTML = frames[0].rows.map(r => `<div class="live-row" data-id="${r.id}">
      <div class="live-name"><b>${r.name}</b><small>${r.id}</small></div>
      <div class="live-bar"><b></b><em></em></div><div class="live-val"></div><span class="pill"></span></div>`).join("");
    button.textContent = label();
    draw(data.start);
  }

  button.onclick = () => {
    clearInterval(root._timer);
    root.classList.add("playing");
    button.disabled = true;
    button.textContent = "Playing…";
    let i = 0;
    draw(0);
    setStateValue("position", 0);  // Python hides the alert while the calm weeks play
    root._timer = setInterval(() => {
      i += 1;
      draw(i);
      if (frames[i].alert || i === last) {
        clearInterval(root._timer);
        root.classList.remove("playing");
        button.disabled = false;
        button.textContent = "↻ Play again";
        setStateValue("position", i);  // Python shows the alert and "Find a solution"
      }
    }, data.tick_ms);
  };
}
"""

_component = st.components.v2.component("live_mode", html=_HTML, css=_CSS, js=_JS, isolate_styles=False)


@st.cache_data(show_spinner=False)
def _frames() -> list[dict]:
    return replay_frames()


def _for_browser(frame: dict) -> dict:
    return {
        "week": f"{frame['week']:%d %b %Y}".lstrip("0"),
        "alert": frame["alert"] is not None,
        "rows": [{"id": r["Supplier"], "name": r["SupplierName"], "delay": r["RecentAvgDelayWeeks"],
                  "normal": r["NormalAvgDelayWeeks"], "level": r["RiskLevel"],
                  "status": STATUS[r["RiskLevel"]][0], "tone": STATUS[r["RiskLevel"]][1]} for r in frame["rows"]],
    }


def live_mode(tick_ms: int = 900) -> dict | None:
    """Draw the replay. Returns the alert of the week on screen: {"alert": Alert, "supplier": row}, or None."""
    frames = _frames()
    today = len(frames) - 1
    biggest = max([r["RecentAvgDelayWeeks"] for f in frames for r in f["rows"]] +
                  [r["NormalAvgDelayWeeks"] for f in frames for r in f["rows"]] + [1.0])
    result = _component(
        data={"frames": [_for_browser(f) for f in frames], "start": today, "tick_ms": tick_ms,
              "scale": round(biggest * 1.15, 2)},
        default={"position": today}, on_position_change=lambda: None, key="live_mode",
    )
    position = min(int(result.position), today)
    frame = frames[position]
    st.session_state["replay_week"] = frame["week"] if position < today else None  # for the top of Home
    if frame["alert"] is None:
        return None
    supplier = frame["alert"].scenario.delayed_supplier
    row = next(r for r in frame["rows"] if r["Supplier"] == supplier)
    return {"alert": frame["alert"], "supplier": row}