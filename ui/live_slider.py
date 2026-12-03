"""The panic slider, the insight sentence and the chain, updated while the mouse is still dragging.

st.slider only tells Python the new value when the mouse is released. So Python calculates every
slider position once, and the browser switches between them. The browser also tells
  - the orders explorer (iframe), which holds the data of every position too, and
  - Python, so the rest of the page (bullwhip chart, table) follows.
"""

import streamlit as st

_CSS = """
.live-slider { background: #fff; border: 1px solid #e7e9ee; border-radius: 18px; padding: 20px 22px;
               box-shadow: 0 1px 3px rgba(16,24,40,.05); margin-bottom: 16px; }
.live-slider .top { display: flex; justify-content: space-between; align-items: baseline; gap: 16px; }
.live-slider label { font-size: 15px; font-weight: 600; color: #111827; }
.live-slider output { font-size: 22px; font-weight: 800; color: #14284b; font-variant-numeric: tabular-nums; }
.live-slider input { -webkit-appearance: none; appearance: none; width: 100%; height: 6px; margin: 16px 0 10px;
                     border-radius: 3px; cursor: pointer;
                     background: linear-gradient(to right, #14284b var(--fill), #e7e9ee var(--fill)); }
.live-slider input::-webkit-slider-thumb { -webkit-appearance: none; width: 20px; height: 20px; border-radius: 50%;
                     background: #14284b; border: 3px solid #fff; box-shadow: 0 1px 5px rgba(16,24,40,.4); }
.live-slider input::-moz-range-thumb { width: 14px; height: 14px; border-radius: 50%;
                     background: #14284b; border: 3px solid #fff; box-shadow: 0 1px 5px rgba(16,24,40,.4); }
.live-slider input:focus-visible { outline: 2px solid #257de0; outline-offset: 6px; }
.live-slider .ends { display: flex; justify-content: space-between; font-size: 12px; color: #6b7280; }
.live-insight { background: #e8edf6; border: 1px solid #d6e0f0; border-radius: 14px; padding: 16px 18px;
                margin-bottom: 16px; color: #14284b; font-size: 16px; line-height: 1.5; min-height: 82px; }
.live-chain .ratio, .live-chain .link small { font-variant-numeric: tabular-nums; }
.live-chain .bar b { transition: width .2s ease-out; }
"""

_HTML = """
<div class="live-slider">
  <div class="top"><label for="panic-range">How strongly does each level over-react to a surprise?</label><output></output></div>
  <input id="panic-range" type="range" min="0" step="1">
  <div class="ends"><span>0 = orders exactly what it receives</span><span class="max"></span></div>
</div>
<div class="live-insight"></div>
<div class="live-chain"></div>
"""

_JS = """
export default function ({ parentElement, data, setStateValue }) {
  const $ = s => parentElement.querySelector(s), $$ = s => parentElement.querySelectorAll(s);
  const input = $("input"), positions = data.positions;

  const show = i => {
    const p = positions[i];
    $("output").textContent = p.label;
    input.style.setProperty("--fill", (100 * i / (positions.length - 1)) + "%");
    input.setAttribute("aria-valuetext", p.label);
    $(".live-insight").innerHTML = p.insight;
    $$(".node .ratio").forEach((el, k) => { el.textContent = p.ratios[k]; });
    $$(".node .bar b").forEach((el, k) => { el.style.width = p.bars[k]; });
    $$(".link small").forEach((el, k) => { el.textContent = p.jumps[k]; });
    document.querySelectorAll("iframe").forEach(f => f.contentWindow.postMessage({ panicPosition: i }, "*"));
  };

  // When the page opens, the four big numbers count up from 0. Moving the slider stops it.
  const countUp = i => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const els = $$(".node .ratio"), targets = positions[i].ratios.map(parseFloat), began = performance.now();
    const frame = now => {
      if (Number(input.value) !== i) return;
      const t = Math.min(1, Math.max(0, (now - began) / 900)), eased = 1 - (1 - t) ** 3;
      els.forEach((el, k) => { el.textContent = (targets[k] * eased).toFixed(1) + "×"; });
      if (t < 1) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  };

  // Streamlit calls this function again after every rerun: build only once, never reset the slider
  if (!input.dataset.ready) {
    input.dataset.ready = "1";
    input.max = positions.length - 1;
    input.value = data.start;
    $(".max").textContent = positions[positions.length - 1].label + " = strong panic ordering";
    $(".live-chain").innerHTML = data.chain;
    show(data.start);
    countUp(data.start);
  }

  // The browser updates at once; Python gets at most one message every 150 ms
  let timer = null;
  input.oninput = () => {
    show(Number(input.value));
    if (!timer) timer = setTimeout(() => { timer = null; setStateValue("position", Number(input.value)); }, 150);
  };
}
"""

_component = st.components.v2.component("live_slider", html=_HTML, css=_CSS, js=_JS, isolate_styles=False)


def live_slider(positions: list[dict], chain: str, start: int) -> int:
    """Show the slider, sentence and chain. Returns the index of the current position.

    positions  one dict per slider position: label, insight (HTML), ratios, bars, jumps (ready-made texts)
    chain      HTML of the chain (ui.style.chain_markup), filled with the numbers of each position
    """
    result = _component(
        data={"positions": positions, "chain": chain, "start": start},
        default={"position": start}, on_position_change=lambda: None, key="live_slider",
    )
    return int(result.position)
