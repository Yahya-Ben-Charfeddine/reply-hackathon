"""Interactive "orders explorer" chart (stock-app style), as one self-contained HTML widget.

Usage in a page:
    import streamlit.components.v1 as components
    from ui.explorer import explorer_html
    components.html(explorer_html([df], product_names), height=EXPLORER_HEIGHT)

All interaction (level, product, range, hover) runs in the browser: no Streamlit reruns.
"""

import json

from ui.style import DARK_CSS, TOKENS_CSS

EXPLORER_HEIGHT = 780
LEVELS = ["Customer", "Distributor", "Wholesaler", "Manufacturer"]
START_DATE = "2025-01-06"  # first Monday of the synthetic history (labels only)


def _series(df) -> dict:
    """product -> level -> weekly quantities"""
    return {
        product: {
            level: part[part["level"] == level].sort_values("week")["quantity"].astype(int).tolist()
            for level in LEVELS
        }
        for product, part in df.groupby("product")
    }


def explorer_html(dfs: list, product_names: dict, start=0, default_product=None, default_level="Manufacturer") -> str:
    """dfs: one DataFrame (week, product, level, quantity) per position of the live slider.
    `start` is shown first; ui/live_slider.py sends a message when the slider moves."""
    data = [_series(df) for df in dfs]
    products = sorted(data[start])
    payload = {
        "data": data,
        "position": start,
        "products": products,
        "names": {p: product_names.get(p, p) for p in products},
        "product": default_product or products[0],
        "level": default_level,
        "start": START_DATE,
    }
    return TEMPLATE.replace("__TOKENS__", TOKENS_CSS + DARK_CSS).replace("__PAYLOAD__", json.dumps(payload))


TEMPLATE = r"""<!doctype html>
<html><head><meta charset="utf-8">
<style>
@font-face { font-family:'Inter Variable'; font-weight:100 900; src:url(/app/static/fonts/inter-latin-wght-normal.woff2) format('woff2-variations'); }
@font-face { font-family:'Outfit Variable'; font-weight:100 900; src:url(/app/static/fonts/outfit-latin-wght-normal.woff2) format('woff2-variations'); }
__TOKENS__
* { box-sizing:border-box; }
html { color-scheme:light !important; }  /* must match the iframe, otherwise its background is not transparent */
html,body { margin:0; background:transparent; font-family:var(--body); color:var(--fg); }
.card { background:var(--card); border:1px solid var(--line); border-radius:16px; padding:22px 24px 18px; box-shadow:var(--shadow); margin:0 1px; }
:focus-visible { outline:2px solid var(--cyan); outline-offset:2px; }
.head { display:flex; justify-content:space-between; align-items:flex-start; gap:16px; flex-wrap:wrap; }
.title { font-family:var(--display); font-size:26px; font-weight:800; letter-spacing:-.02em; }
.title small { font-family:var(--body); font-size:14px; font-weight:500; color:var(--fg2); margin-left:10px; letter-spacing:0; }
.value { display:flex; align-items:baseline; gap:12px; margin-top:12px; }
.value .num { font-family:var(--display); font-size:30px; font-weight:700; letter-spacing:-.02em; }
.value .chg { font-size:17px; font-weight:600; }
.value .when { font-size:14px; color:var(--fg2); }
.chip { display:inline-flex; align-items:center; gap:6px; font-size:12px; font-weight:600; padding:5px 11px;
        border-radius:999px; border:1px solid rgba(10,133,212,.3); background:rgba(10,133,212,.07); color:var(--cyan); margin-top:10px; }
.pills { display:flex; gap:4px; background:var(--soft); border:1px solid var(--line); padding:3px; border-radius:999px; }
.pills button { font:inherit; font-size:13px; font-weight:600; color:var(--fg2); background:transparent; border:0;
                padding:7px 14px; border-radius:999px; cursor:pointer; transition:background .15s,color .15s; }
.pills button:hover { color:var(--fg); }
.pills button.on { background:var(--navy); color:var(--on-acc); }
.bar2 { display:flex; justify-content:space-between; align-items:center; gap:12px; margin:20px 0 8px; flex-wrap:wrap; }
svg { display:block; width:100%; overflow:visible; }
.axis { font-size:12px; fill:var(--mute); }
.legend { display:flex; gap:18px; font-size:12px; color:var(--fg2); margin:4px 0 0; }
.legend i { display:inline-block; width:16px; height:0; border-top:2.5px solid; vertical-align:middle; margin-right:6px; }
.tip { position:absolute; pointer-events:none; background:var(--card); color:var(--fg); border:1px solid var(--line); border-radius:12px; padding:10px 12px;
       font-size:12px; box-shadow:var(--shadow-lg); min-width:150px; opacity:0; transition:opacity .1s; }
.tip b { font-size:13px; } .tip .row { display:flex; justify-content:space-between; gap:14px; margin-top:4px; }
.tip .dot { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; }
.stats { display:grid; grid-template-columns:repeat(3,1fr); margin-top:18px; border-top:1px solid var(--line); }
.stat { display:flex; justify-content:space-between; padding:11px 4px; border-bottom:1px solid var(--line); font-size:14px; }
.stats .col + .col .stat { padding-left:22px; } .stats .col:not(:last-child) { border-right:1px solid var(--line); }
.stats .col:not(:last-child) .stat { padding-right:22px; }
.stat span:first-child { color:var(--fg2); } .stat span:last-child { font-weight:600; }
.wrap { position:relative; }
</style></head>
<body><div class="card">
  <div class="head">
    <div>
      <div class="title" id="title"></div>
      <div class="value"><span class="num" id="num"></span><span class="chg" id="chg"></span><span class="when">vs. last week</span></div>
      <div class="chip" id="chip"></div>
    </div>
    <div class="pills" id="products"></div>
  </div>
  <div class="bar2">
    <div class="pills" id="levels"></div>
    <div class="pills" id="ranges"></div>
  </div>
  <div class="legend"><span><i style="border-color:var(--blue)"></i><span id="lgOrders">Orders</span></span>
    <span><i style="border-color:var(--mute);border-top-style:dashed"></i>Customer demand</span>
    <span style="margin-left:auto;color:var(--mute)">Bars = customer demand per week</span></div>
  <div class="wrap" id="wrap"><svg id="chart"></svg><div class="tip" id="tip"></div></div>
  <div class="stats" id="stats"></div>
</div>
<script>
// Follow the moon button of the page
const page = parent.document.documentElement, follow = () => { document.documentElement.dataset.theme = page.dataset.theme || "light"; };
follow(); new MutationObserver(follow).observe(page, { attributeFilter: ["data-theme"] });
const P = __PAYLOAD__;
const RANGES = [["3M",13],["6M",26],["1Y",52],["2Y",104]];
let state = { product:P.product, level:P.level, range:104, position:P.position };
const $ = id => document.getElementById(id);
const fmt = v => Math.round(v).toLocaleString("en-US");
const start = new Date(P.start + "T00:00:00");
const dateOf = i => { const d = new Date(start); d.setDate(d.getDate() + 7*i); return d; };
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const label = d => MONTHS[d.getMonth()] + " " + String(d.getFullYear()).slice(2);
const variance = a => { const m = a.reduce((s,v)=>s+v,0)/a.length; return a.reduce((s,v)=>s+(v-m)**2,0)/(a.length-1); };

function pills(el, items, current, onPick) {
  el.innerHTML = "";
  items.forEach(([key, text]) => {
    const b = document.createElement("button"); b.textContent = text; if (key === current) b.className = "on";
    b.onclick = () => onPick(key); el.appendChild(b);
  });
}

function render() {
  pills($("products"), P.products.map(p => [p, P.names[p]]), state.product, k => { state.product = k; render(); });
  pills($("levels"), [["Customer","Customer"],["Distributor","Distributor"],["Wholesaler","Wholesaler"],["Manufacturer","Manufacturer"]],
        state.level, k => { state.level = k; render(); });
  pills($("ranges"), RANGES.map(([t,n]) => [n, t]), state.range, k => { state.range = k; render(); });

  const all = P.data[state.position][state.product];
  const n = all.Customer.length, from = Math.max(0, n - state.range);
  const orders = all[state.level].slice(from), demand = all.Customer.slice(from);
  const isCust = state.level === "Customer";
  const name = P.names[state.product];

  $("title").innerHTML = name + `<small>${isCust ? "customer demand" : state.level.toLowerCase() + " orders"} · units per week</small>`;
  $("lgOrders").textContent = isCust ? "Customer demand" : state.level + " orders";
  const last = orders[orders.length-1], prev = orders[orders.length-2], d = last - prev, pct = prev ? d/prev*100 : 0;
  $("num").textContent = fmt(last);
  $("chg").textContent = (d >= 0 ? "+" : "") + fmt(d) + " (" + (d >= 0 ? "+" : "") + pct.toFixed(1) + "%)";
  $("chg").style.color = d >= 0 ? "var(--ok-t)" : "var(--bad-t)";
  const swing = variance(orders) / variance(demand);
  $("chip").textContent = isCust ? "Reference: what customers really buy"
                                 : `Swings ${swing.toFixed(1)}× more than customer demand`;

  draw(orders, demand, from, isCust);
  stats(orders, demand, from, swing, isCust);
}

function draw(orders, demand, from, isCust) {
  const svg = $("chart"), W = svg.clientWidth || 900, H = 380, top = 14, mainH = 270, gap = 18, volH = 56, right = 56;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("height", H);
  const n = orders.length, plotW = W - right;
  const lo = Math.min(...orders, ...demand), hi = Math.max(...orders, ...demand);
  const pad = (hi - lo) * 0.08 || 1, y0 = Math.max(0, lo - pad), y1 = hi + pad;
  const x = i => n === 1 ? plotW/2 : i * plotW / (n - 1);
  const y = v => top + mainH - (v - y0) / (y1 - y0) * mainH;
  const vmax = Math.max(...demand);
  const vy = v => top + mainH + gap + volH - v / vmax * volH;

  const line = arr => arr.map((v,i) => (i ? "L" : "M") + x(i).toFixed(1) + "," + y(v).toFixed(1)).join("");
  const color = isCust ? "var(--cyan)" : "var(--blue)";
  const stop = isCust ? "10,133,212" : "26,111,240";
  let s = `<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="rgb(${stop})" stop-opacity=".16"/><stop offset=".7" stop-color="rgb(${stop})" stop-opacity=".04"/><stop offset="1" stop-color="rgb(${stop})" stop-opacity="0"/></linearGradient></defs>`;

  // grid + right axis
  const ticks = 4;
  for (let t = 0; t <= ticks; t++) {
    const v = y0 + (y1 - y0) * t / ticks, yy = y(v);
    s += `<line x1="0" x2="${plotW}" y1="${yy}" y2="${yy}" stroke="var(--line)"/>`;
    s += `<text class="axis" x="${plotW + 10}" y="${yy + 4}">${fmt(v)}</text>`;
  }
  // x labels: at the first week of a month (every 3rd month on long ranges), never closer than 70px
  let lastX = -1e9;
  for (let i = 0; i < n; i++) {
    const dt = dateOf(from + i), pdt = dateOf(from + i - 1);
    if (i > 0 && dt.getMonth() === pdt.getMonth()) continue;
    if (n > 60 && dt.getMonth() % 3 !== 0) continue;
    if (x(i) - lastX < 70 || x(i) > plotW - 40) continue;
    lastX = x(i);
    s += `<line x1="${x(i)}" x2="${x(i)}" y1="${top}" y2="${top+mainH}" stroke="var(--line)"/>`;
    s += `<text class="axis" x="${x(i) + 4}" y="${top + mainH + gap - 4}">${label(dt)}</text>`;
  }
  // volume bars (customer demand)
  const bw = Math.max(1.5, Math.min(10, plotW / n * 0.45));
  demand.forEach((v,i) => { s += `<rect x="${Math.max(0, x(i) - bw/2)}" y="${vy(v)}" width="${bw}" height="${top + mainH + gap + volH - vy(v)}" rx="1" fill="var(--line2)"/>`; });
  // area + lines
  s += `<path d="${line(orders)} L${x(n-1)},${top+mainH} L${x(0)},${top+mainH} Z" fill="url(#fill)"/>`;
  if (!isCust) s += `<path d="${line(demand)}" fill="none" stroke="var(--mute)" stroke-width="1.6" stroke-dasharray="4 4"/>`;
  s += `<path d="${line(orders)}" fill="none" stroke="${color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>`;
  s += `<circle cx="${x(n-1)}" cy="${y(orders[n-1])}" r="4.5" fill="${color}" stroke="var(--card)" stroke-width="2"/>`;
  // hover layer
  s += `<g id="hover" style="display:none"><line id="hx" y1="${top}" y2="${top+mainH+gap+volH}" stroke="var(--mute)" stroke-dasharray="3 3"/>
        <circle id="hd" r="5" fill="${color}" stroke="var(--card)" stroke-width="2"/></g>
        <rect id="hit" x="0" y="0" width="${plotW}" height="${H}" fill="transparent"/>`;
  svg.innerHTML = s;

  const tip = $("tip"), hit = svg.querySelector("#hit"), g = svg.querySelector("#hover");
  hit.onmousemove = e => {
    const r = svg.getBoundingClientRect(), mx = (e.clientX - r.left) * W / r.width;
    const i = Math.max(0, Math.min(n - 1, Math.round(mx / plotW * (n - 1))));
    g.style.display = ""; svg.querySelector("#hx").setAttribute("x1", x(i)); svg.querySelector("#hx").setAttribute("x2", x(i));
    const hd = svg.querySelector("#hd"); hd.setAttribute("cx", x(i)); hd.setAttribute("cy", y(orders[i]));
    const dt = dateOf(from + i);
    tip.innerHTML = `<b>Week of ${dt.getDate()} ${MONTHS[dt.getMonth()]} ${dt.getFullYear()}</b>` +
      (isCust ? "" : `<div class="row"><span><span class="dot" style="background:var(--blue)"></span>${state.level}</span><b>${fmt(orders[i])}</b></div>`) +
      `<div class="row"><span><span class="dot" style="background:var(--mute)"></span>Customer demand</span><b>${fmt(demand[i])}</b></div>`;
    const px = x(i) * r.width / W, flip = px > r.width * 0.7;
    tip.style.left = (flip ? px - tip.offsetWidth - 14 : px + 14) + "px";
    tip.style.top = (y(orders[i]) * r.height / H - 30) + "px"; tip.style.opacity = 1;
  };
  hit.onmouseleave = () => { g.style.display = "none"; tip.style.opacity = 0; };
}

function stats(orders, demand, from, swing, isCust) {
  const max = Math.max(...orders), min = Math.min(...orders), avg = orders.reduce((a,b)=>a+b,0)/orders.length;
  const iMax = orders.indexOf(max), iMin = orders.indexOf(min);
  let jump = 0; for (let i = 1; i < orders.length; i++) jump = Math.max(jump, Math.abs(orders[i] - orders[i-1]));
  const over = orders.filter((v,i) => v > demand[i] * 1.1).length;
  const d = dt => `${dt.getDate()} ${MONTHS[dt.getMonth()]}`;
  const cols = [
    [["Peak", fmt(max)], ["Peak week", d(dateOf(from + iMax))]],
    [["Low", fmt(min)], ["Average", fmt(avg)]],
    [["Swing vs. demand", isCust ? "1.0×" : swing.toFixed(1) + "×"], ["Biggest weekly jump", fmt(jump)]],
  ];
  if (!isCust) cols[1].push(["Weeks >10% over demand", over + " of " + orders.length]);
  else cols[1].push(["Weeks shown", String(orders.length)]);
  cols[0].push(["Low week", d(dateOf(from + iMin))]);
  cols[2].push(["Range shown", RANGES.find(r => r[1] === state.range)[0]]);
  $("stats").innerHTML = cols.map(c => `<div class="col">${c.map(([k,v]) => `<div class="stat"><span>${k}</span><span>${v}</span></div>`).join("")}</div>`).join("");
}

render();
window.addEventListener("resize", render);
// The live slider moved: same view, other numbers
window.addEventListener("message", e => {
  const i = e.data && e.data.panicPosition;
  if (Number.isInteger(i) && P.data[i] && i !== state.position) { state.position = i; render(); }
});
</script></body></html>
"""