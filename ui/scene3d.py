"""The 3D hero on Home (Person 4): the supply chain as a small clay-white 3D world.

Suppliers -> our plant -> warehouse -> customers, with trucks on the roads. Next to each stage a blue
stack of pallets bounces with the orders placed there: it bounces harder up the chain, which is the
bullwhip. The switch shows today's ordering against our agents (from the digital twin).
The only colour is the problem: when the live replay (ui/live_mode.py) reaches an alert, the late
supplier's plant and trucks turn red.

Pure CSS 3D (no library, works offline). Drag to turn the scene.

On Home, inside the live card, above live_mode():
    scene3d(swings, suppliers, f"{week:%d %b %Y}")
        swings     today's order swing per level, {"Customer": 1.0, "Distributor": .., "Manufacturer": ..}
        suppliers  supplier_risk() rows of today
"""

import streamlit as st

_CSS = """
.s3 { position: relative; height: 440px; perspective: 2400px; overflow: hidden; border-radius: 16px; cursor: grab;
      background: radial-gradient(120% 90% at 50% 10%, var(--card) 0%, var(--soft) 70%); touch-action: none; user-select: none; }
.s3:active { cursor: grabbing; }
.s3-world { position: absolute; left: 51%; top: 53%; width: 0; height: 0; transform-style: preserve-3d;
            transform: rotateX(var(--rx)) rotateZ(var(--rz)) scale3d(var(--k), var(--k), var(--k)); }
.s3-world div { position: absolute; left: 0; top: 0; transform-style: preserve-3d; }
.s3-world .s3-f { transform-origin: 0 0; transform-style: flat; box-shadow: inset 0 0 0 1px rgba(13,42,82,.05); }
.s3-ground { background: var(--card); border-radius: 36px; box-shadow: 0 0 0 1px var(--line); }
.s3-road { background: var(--raise); box-shadow: inset 0 0 0 1px var(--line); border-radius: 6px; }
.s3-road.main::after { content: ""; position: absolute; left: 12px; right: 12px; top: 50%; height: 2px; margin-top: -1px;
                       background: repeating-linear-gradient(90deg, var(--line2) 0 14px, transparent 14px 28px); }
.s3-shadow { background: rgba(13,42,82,.10); filter: blur(7px); border-radius: 10px; }

/* Clay: the light comes from the top left */
.s3-top { background: var(--card); }
.s3-n, .s3-w { background: color-mix(in srgb, var(--card) 90%, var(--navy)); }
.s3-s { background: color-mix(in srgb, var(--card) 84%, var(--navy)); }
.s3-e { background: color-mix(in srgb, var(--card) 76%, var(--navy)); }
.bad .s3-top { background: var(--bad); }
.bad .s3-n, .bad .s3-w, .bad .s3-s { background: color-mix(in srgb, var(--bad) 82%, var(--navy)); }
.bad .s3-e { background: color-mix(in srgb, var(--bad) 68%, var(--navy)); }
.warn .s3-top { background: var(--warn); }
.warn .s3-n, .warn .s3-w, .warn .s3-s { background: color-mix(in srgb, var(--warn) 82%, var(--navy)); }
.warn .s3-e { background: color-mix(in srgb, var(--warn) 68%, var(--navy)); }
.pallet .s3-top { background: color-mix(in srgb, var(--blue) 70%, var(--card)); }
.pallet .s3-n, .pallet .s3-w, .pallet .s3-s, .pallet .s3-e {
    background: repeating-linear-gradient(0deg, color-mix(in srgb, var(--blue) 82%, var(--navy)) 0 9px,
                                          color-mix(in srgb, var(--blue) 60%, var(--card)) 9px 11px); }
.glass .s3-s, .glass .s3-e { background: color-mix(in srgb, var(--teal) 12%, var(--card)); }
.doors .s3-s { background: repeating-linear-gradient(90deg, color-mix(in srgb, var(--card) 84%, var(--navy)) 0 26px,
                                                        color-mix(in srgb, var(--card) 70%, var(--navy)) 26px 30px); }

.s3-rise { animation: s3-rise .8s cubic-bezier(.2,.8,.2,1) both; }
@keyframes s3-rise { from { transform: translateZ(-170px); } }
@property --sh { syntax: "<length>"; inherits: true; initial-value: 40px; }
.s3-bounce { animation: s3-bounce 1.3s ease-in-out infinite alternate; }
@keyframes s3-bounce { from { --sh: var(--lo); } to { --sh: var(--hi); } }
.s3-truck { animation: s3-drive var(--t) linear infinite; animation-delay: var(--d); }
.s3-truck.late { animation-duration: calc(var(--t) * 3.2); }
@keyframes s3-drive { from { transform: translate3d(var(--x0), var(--y), 0); } to { transform: translate3d(var(--x1), var(--y), 0); } }

/* Title and switch above the scene; cards that follow the 3D points */
.s3-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px 28px; flex-wrap: wrap; margin-bottom: 12px; }
.s3-head h3 { font-family: var(--display); font-size: 22px !important; font-weight: 800; letter-spacing: -.02em; margin: 4px 0 4px !important;
              padding: 0 !important; color: var(--fg); }
.s3-head p { font-size: 14px; line-height: 1.45; color: var(--fg2); margin: 0; }
.s3-switch { display: inline-flex; gap: 4px; padding: 4px; border-radius: 999px; background: var(--card); border: 1px solid var(--line2);
             box-shadow: var(--shadow); pointer-events: auto; }
.s3-switch button { border: 0; background: none; border-radius: 999px; padding: 7px 14px; font: 600 13px var(--body); color: var(--fg2); cursor: pointer; }
.s3-switch button[aria-pressed="true"] { background: var(--navy); color: var(--on-acc); }
.s3-week { position: absolute; right: 22px; top: 20px; font-size: 12px; font-weight: 600; color: var(--mute); }
.s3-hint { position: absolute; right: 22px; bottom: 16px; font-size: 12px; color: var(--mute); }
.s3-card { position: absolute; transform: translate(-50%, calc(-100% - 10px)); pointer-events: none; white-space: nowrap;
           background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 8px 12px; box-shadow: var(--shadow);
           transition: border-color .3s ease, background .3s ease; }
.s3-card::after { content: ""; position: absolute; left: 50%; bottom: -6px; width: 10px; height: 10px; margin-left: -5px;
                  background: inherit; border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); transform: rotate(45deg); }
.s3-card b { display: block; font-size: 12px; font-weight: 600; color: var(--mute); }
.s3-card span { font-family: var(--display); font-size: 18px; font-weight: 800; color: var(--fg); font-variant-numeric: tabular-nums; }
.s3-card small { font-size: 12px; color: var(--mute); margin-left: 4px; }
.s3-card.small { padding: 5px 10px; }
.s3-card.small span { font-family: var(--body); font-size: 12px; font-weight: 600; }
.s3-card.bad { background: var(--bad); border-color: var(--bad); }
.s3-card.bad b, .s3-card.bad span, .s3-card.bad small { color: var(--ink); }
.s3-card.warn { background: var(--warn); border-color: var(--warn); }
.s3-card.warn b, .s3-card.warn span, .s3-card.warn small { color: var(--ink); }
@media (max-width: 900px) { .s3 { height: 400px; } }
"""

_HTML = """
<div class="s3-wrap">
  <div class="s3-head">
    <div><div class="eyebrow">The bullwhip, made visible</div>
      <h3>Small swings at the customer, big swings at the plant</h3>
      <p>The blue stacks are the orders placed each week. Watch them grow up the chain, then switch on our agents.</p></div>
    <div class="s3-switch"><button type="button" data-mode="today" aria-pressed="true">Today's ordering</button><button type="button" data-mode="ours" aria-pressed="false">With our agents</button></div>
  </div>
  <div class="s3" role="img" aria-label="The supply chain in 3D: suppliers, our plant, the warehouse and the customers.">
    <div class="s3-world"></div>
    <div class="s3-cards"></div>
    <div class="s3-week"></div>
    <div class="s3-hint">Drag to turn · our agents: simulated in the digital twin</div>
  </div>
</div>
"""

_JS = """
export default function ({ parentElement, data }) {
  const box = parentElement.querySelector(".s3-wrap"), root = box.querySelector(".s3");
  if (root.dataset.ready) return;          // built once; reruns keep the scene as it is
  root.dataset.ready = "1";
  const world = root.querySelector(".s3-world"), layer = root.querySelector(".s3-cards");
  const div = (cls, parent, style = {}) => {
    const e = document.createElement("div"); e.className = cls;
    Object.entries(style).forEach(([k, v]) => k.startsWith("--") ? e.style.setProperty(k, v) : (e.style[k] = v));  // custom properties need setProperty
    parent.appendChild(e); return e;
  };
  const px = v => v + "px";

  // A box: (x, y) is its back-left corner on the ground, w along x, d along y, h up
  const cube = (parent, x, y, w, d, h, cls = "", z = 0) => {
    const c = div("s3-cube " + cls, parent, { transform: `translate3d(${px(x)}, ${px(y)}, ${px(z)})` });
    div("s3-f s3-top", c, { width: px(w), height: px(d), transform: `translateZ(${px(h)})` });
    div("s3-f s3-n", c, { width: px(w), height: px(h), transform: "rotateX(90deg)" });
    div("s3-f s3-s", c, { width: px(w), height: px(h), transform: `translateY(${px(d)}) rotateX(90deg)` });
    div("s3-f s3-w", c, { width: px(h), height: px(d), transform: "rotateY(-90deg)" });
    div("s3-f s3-e", c, { width: px(h), height: px(d), transform: `translateX(${px(w)}) rotateY(-90deg)` });
    return c;
  };
  const flat = (cls, x, y, w, d, z = 1) => div(cls, world, { width: px(w), height: px(d), transform: `translate3d(${px(x)}, ${px(y)}, ${px(z)})` });
  const group = (x, y, delay) => {
    const g = div("s3-group", world, { transform: `translate3d(${px(x)}, ${px(y)}, 0)` });
    return div("s3-rise", g, { animationDelay: delay + "s" });
  };
  const anchors = [];
  const card = (x, y, z, cls) => {
    const a = div("s3-anchor", world, { transform: `translate3d(${px(x)}, ${px(y)}, ${px(z)})` });
    const c = document.createElement("div"); c.className = "s3-card " + cls; layer.appendChild(c);
    anchors.push([a, c]);
    return c;
  };

  // --- The world ------------------------------------------------------------------------------
  flat("s3-ground", -640, -290, 1280, 580, 0);
  flat("s3-road main", -330, 150, 960, 46);                       // plant -> warehouse -> customers
  const supY = [-215, -85, 45];
  supY.forEach(y => flat("s3-road", -440, y + 26, 250, 30));      // supplier -> plant

  // Suppliers: three small plants on the left
  const sup = supY.map((y, i) => {
    flat("s3-shadow", -572, y + 8, 120, 80);
    const g = group(-580, y, .05 * i);
    const body = cube(g, 0, 0, 120, 80, 48);
    cube(g, 84, 14, 18, 18, 86, "", 0);                            // chimney
    return { g, body, chimney: g.lastChild, y };
  });

  // Our plant: big hall with roof blocks and chimneys
  flat("s3-shadow", -182, -192, 300, 300);
  const plant = group(-190, -200, .2);
  cube(plant, 0, 0, 300, 300, 92);
  [30, 120, 210].forEach(x => cube(plant, x, 30, 60, 240, 26, "", 92));
  cube(plant, 250, 20, 26, 26, 150); cube(plant, 250, 250, 26, 26, 128);
  cube(plant, 0, 300, 120, 36, 40, "glass");                      // office in front

  // Warehouse: long, low, with loading doors
  flat("s3-shadow", 232, -152, 220, 250);
  const ware = group(225, -160, .3);
  cube(ware, 0, 0, 220, 250, 62, "doors");

  // Customers: a few shops and houses on the right
  [[520, -230, 70, 70, 46], [530, -110, 80, 60, 60], [520, 0, 70, 80, 40], [530, 230, 70, 50, 36]].forEach(([x, y, w, d, h], i) => {
    flat("s3-shadow", x + 6, y + 6, w, d);
    const g = group(x, y, .4 + .05 * i);
    cube(g, 0, 0, w, d, h); cube(g, 8, 8, w - 16, d - 16, 14, "", h);
  });

  // Trees, white like the rest
  [[-610, -275], [-430, -270], [-250, -280], [130, -270], [330, -280], [610, -270], [-610, 250], [-420, 240],
   [-80, 255], [160, 240], [420, 250], [-300, 110], [80, 60], [460, 60]].forEach(([x, y], i) => {
    const g = group(x, y, .5 + .02 * i);
    cube(g, 9, 9, 8, 8, 16); cube(g, 0, 0, 26, 26, 26, "", 16); cube(g, 5, 5, 16, 16, 14, "", 42);
  });

  // Pallet stacks: they bounce with the weekly orders of each stage
  const stack = (x, y, delay) => {
    flat("s3-shadow", x + 4, y + 4, 54, 54);
    const g = div("s3-group", world, { transform: `translate3d(${px(x)}, ${px(y)}, 0)` });
    const c = div("s3-cube pallet s3-bounce", g, { animationDelay: delay + "s" });   // its height --sh bounces
    div("s3-f s3-top", c, { width: "54px", height: "54px", transform: "translateZ(var(--sh))" });
    div("s3-f s3-n", c, { width: "54px", height: "var(--sh)", transform: "rotateX(90deg)" });
    div("s3-f s3-s", c, { width: "54px", height: "var(--sh)", transform: "translateY(54px) rotateX(90deg)" });
    div("s3-f s3-w", c, { width: "var(--sh)", height: "54px", transform: "rotateY(-90deg)" });
    div("s3-f s3-e", c, { width: "var(--sh)", height: "54px", transform: "translateX(54px) rotateY(-90deg)" });
    return c;
  };
  const stacks = { manufacturer: stack(140, 60, .5), distributor: stack(470, 60, .25), customer: stack(610, 120, 0) };

  // Trucks: a box and a cab, driving along their lane
  const truck = (x0, x1, y, t, d) => {
    const g = div("s3-truck", world, { "--x0": px(x0), "--x1": px(x1), "--y": px(y), "--t": t + "s", "--d": d + "s" });
    cube(g, 0, 0, 46, 22, 24); cube(g, 48, 2, 16, 18, 18);
    return g;
  };
  const supTrucks = supY.map(y => [truck(-470, -250, y + 30, 4.2, -1), truck(-470, -250, y + 30, 4.2, -3.1)]);
  truck(-150, 330, 154, 6.5, -1); truck(-150, 330, 154, 6.5, -4.2);
  truck(330, 610, 172, 5, -2.5);

  // Cards on the 3D points
  const cards = {
    customer: card(560, -40, 80, ""), distributor: card(335, -35, 100, ""), manufacturer: card(-40, -50, 190, ""),
  };
  const supTitle = card(-520, -150, 110, "");
  const supCards = supY.map(y => card(-520, y + 40, 100, ""));

  // --- Camera: drag to turn -----------------------------------------------------------------
  let rz = -22, rx = 57;
  const place = () => {
    const rect = root.getBoundingClientRect();
    anchors.forEach(([a, c]) => { const r = a.getBoundingClientRect(); c.style.left = px(r.left - rect.left); c.style.top = px(r.top - rect.top); });
  };
  const camera = () => {
    const k = Math.min(.9, root.clientWidth / 1640);
    world.style.setProperty("--rx", rx + "deg"); world.style.setProperty("--rz", rz + "deg"); world.style.setProperty("--k", k);
    place();
  };
  let drag = null;
  root.addEventListener("pointerdown", e => { if (e.target.closest("button")) return; drag = [e.clientX, e.clientY, rz, rx]; root.setPointerCapture(e.pointerId); });
  root.addEventListener("pointermove", e => {
    if (!drag) return;
    rz = Math.max(-75, Math.min(10, drag[2] + (e.clientX - drag[0]) * .25));
    rx = Math.max(38, Math.min(70, drag[3] - (e.clientY - drag[1]) * .15));
    camera();
  });
  root.addEventListener("pointerup", () => { drag = null; });
  new ResizeObserver(camera).observe(root);
  camera();
  setTimeout(place, 900);

  // --- Today's ordering vs our agents ---------------------------------------------------------
  const NAMES = { customer: ["Customers", "real demand"], distributor: ["Warehouse", "orders swing"], manufacturer: ["Our plant", "orders swing"] };
  const amp = r => Math.max(.06, Math.min(1, Math.log2(Math.max(r, 1)) / 4));   // 16x swing = full height
  const setMode = mode => {
    box.querySelectorAll(".s3-switch button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
    Object.entries(stacks).forEach(([level, s]) => {
      const r = data.levels[level][mode === "today" ? 0 : 1], a = amp(r);
      s.style.setProperty("--lo", px(40 * (1 - .45 * a))); s.style.setProperty("--hi", px(40 * (1 + 3.6 * a)));
      cards[level].innerHTML = `<b>${NAMES[level][0]}</b><span>${r.toFixed(1)}×</span><small>${NAMES[level][1]}</small>`;
    });
  };
  box.querySelectorAll(".s3-switch button").forEach(b => b.onclick = () => setMode(b.dataset.mode));
  setMode("today");

  // --- Live replay: the late supplier turns red ---------------------------------------------
  const live = frame => {
    if (frame.week) root.querySelector(".s3-week").textContent = "Week of " + frame.week;
    frame.rows.slice(0, sup.length).forEach((r, i) => {
      const tone = r.level === "HIGH" ? "bad" : r.level === "MEDIUM" ? "warn" : "";
      sup[i].body.className = "s3-cube " + tone;
      supTrucks[i].forEach(t => { t.classList.toggle("late", r.level === "HIGH"); t.querySelectorAll(".s3-cube").forEach(c => c.className = "s3-cube " + (r.level === "HIGH" ? "bad" : "")); });
      supCards[i].className = "s3-card " + tone;
      supCards[i].style.display = tone ? "" : "none";
      const text = r.level === "HIGH" ? `${r.delay.toFixed(1)} wk late` : "getting slower";
      supCards[i].innerHTML = `<b>${r.name.split(" ")[0]} (${r.id})</b><span>${text}</span>`;
    });
    const calm = frame.rows.every(r => r.level === "LOW");      // one quiet label, or the supplier that slows down
    supTitle.style.display = calm ? "" : "none";
    supTitle.innerHTML = `<b>Suppliers</b><span>on time</span><small>${frame.rows.length} suppliers</small>`;
  };
  live({ week: data.week, rows: data.suppliers });
  window.addEventListener("live-week", e => live(e.detail));
}
"""

_component = st.components.v2.component("scene3d", html=_HTML, css=_CSS, js=_JS, isolate_styles=False)


@st.cache_data(show_spinner=False)
def swings_with_agents() -> dict:
    """The same order swings with our agents: the digital twin, a normal half year."""
    from contracts.models import Scenario
    from tools.compare import level_swings
    return level_swings(Scenario(name="Normal half year"), policy="coordinated")


def scene3d(swings: dict, suppliers: list[dict], week: str = "") -> None:
    """swings: today's order swing per level (Home's order_swings()). suppliers: supplier_risk() rows."""
    ours = swings_with_agents()
    levels = {"customer": [1.0, 1.0],
              "distributor": [round(float(swings["Distributor"]), 2), ours["distributor"]],
              "manufacturer": [round(float(swings["Manufacturer"]), 2), ours["manufacturer"]]}
    rows = [{"id": r["Supplier"], "name": r["SupplierName"], "delay": r["RecentAvgDelayWeeks"], "level": r["RiskLevel"]}
            for r in sorted(suppliers, key=lambda r: r["Supplier"])]
    _component(data={"levels": levels, "suppliers": rows, "week": week}, key="scene3d")