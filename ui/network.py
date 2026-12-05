"""The supply chain as a network, drawn as SVG with the team's colour tokens (Person 4).

Suppliers -> products -> stock levels, from Yahya's graph_snapshot(). With a late supplier:
its main deliveries turn red, the products it puts at risk are filled red or amber,
and the backup supplier of each product at risk lights up as a moving blue line.

No Streamlit here, so it can be tested:
    network_svg(snapshot, impact, short_names, backups) -> str (an <svg>)
"""

from html import escape

RISK = {"HIGH": ("Runs out before delivery", "bad"), "MEDIUM": ("Tight", "warn"), "LOW": ("Enough stock", "ok")}

CSS = """
<style>
.sc-scroll { overflow-x: auto; }
.sc-net { width: 100%; min-width: 980px; height: auto; display: block; }
.sc-net text { font-family: var(--body); }
.sc-col { font-size: 11px; font-weight: 600; letter-spacing: .12em; text-transform: uppercase; fill: var(--mute); }
.sc-box { fill: var(--card); stroke: var(--line2); stroke-width: 1.5; }
.sc-box.delayed, .sc-box.HIGH { fill: var(--bad); stroke: var(--bad); }
.sc-box.MEDIUM { fill: var(--warn); stroke: var(--warn); }
.sc-box.LOW { stroke: var(--ok); stroke-width: 2; }
.sc-box.level { fill: var(--navy); stroke: var(--navy); }
.sc-name { font-size: 14px; font-weight: 700; fill: var(--fg); }
.sc-sub { font-size: 12px; fill: var(--mute); }
.sc-fill .sc-name, .sc-fill .sc-sub { fill: var(--ink); }
.sc-navy .sc-name { fill: var(--on-acc); }
.sc-navy .sc-sub { fill: var(--on-acc); opacity: .75; }
.sc-edge { fill: none; stroke: var(--line2); stroke-width: 2; }
.sc-edge.alt { stroke-dasharray: 6 6; stroke-width: 1.5; }
.sc-edge.stock { stroke: var(--line); stroke-width: 1.5; }
.sc-edge.late { stroke: var(--bad-t); stroke-width: 3; stroke-dasharray: 3 7; }
.sc-edge.backup { stroke: var(--cyan); stroke-width: 2.5; stroke-dasharray: 8 6; animation: sc-flow 1.2s linear infinite; }
.sc-pulse { fill: none; stroke: var(--bad-t); stroke-width: 2; transform-box: fill-box; transform-origin: center;
            animation: sc-pulse 1.6s ease-out infinite; }
.sc-node { animation: sc-in .4s ease-out both; }
@keyframes sc-flow { to { stroke-dashoffset: -28; } }
@keyframes sc-pulse { from { opacity: .8; transform: scale(1); } to { opacity: 0; transform: scale(1.06, 1.35); } }
@keyframes sc-in { from { opacity: 0; } }
.sc-legend { display: flex; flex-wrap: wrap; gap: 8px 18px; align-items: center; font-size: 12px; color: var(--fg2); margin-top: 6px; }
.sc-legend i { display: inline-block; width: 26px; height: 0; border-top: 2px solid var(--line2); vertical-align: middle; margin-right: 6px; }
.sc-legend i.alt { border-top-style: dashed; }
.sc-legend i.late { border-top: 3px dotted var(--bad-t); }
.sc-legend i.backup { border-top: 2.5px dashed var(--cyan); }
</style>
"""

W = 1180
X_SUP, W_SUP = 0, 280
X_MAT, W_MAT = 470, 300
X_LVL, W_LVL = 960, 220
TOP, ROW, BOX = 40, 62, 48


def _box(x, y, w, cls, name, sub, tip, group="") -> str:
    return (f'<g class="sc-node {group}"><title>{escape(tip)}</title>'
            f'<rect class="sc-box {cls}" x="{x}" y="{y}" width="{w}" height="{BOX}" rx="12"/>'
            f'<text class="sc-name" x="{x + 14}" y="{y + 21}">{escape(name)}</text>'
            f'<text class="sc-sub" x="{x + 14}" y="{y + 38}">{escape(sub)}</text></g>')


def _edge(x1, y1, x2, y2, cls, tip) -> str:
    dx = (x2 - x1) / 2
    return (f'<path class="sc-edge {cls}" d="M{x1},{y1} C{x1 + dx},{y1} {x2 - dx},{y2} {x2},{y2}">'
            f'<title>{escape(tip)}</title></path>')


def short_date(iso: str | None) -> str:
    if not iso:
        return ""
    y, m, d = iso.split("-")
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return f"{int(d)} {months[int(m) - 1]}"


def network_svg(snapshot: dict, impact: dict | None, short_names: dict, backups: dict) -> str:
    """snapshot: graph_snapshot(). impact: impact_of_delay() or None. backups: product -> backup supplier id."""
    nodes = {n["id"]: n for n in snapshot["nodes"]}
    supplies = [e for e in snapshot["edges"] if e["type"] == "SUPPLIES"]
    stocked = [e for e in snapshot["edges"] if e["type"] == "STOCKED_AT"]
    main_of = {e["target"]: e["source"] for e in supplies if e["is_main"]}
    affected = {a["Product"]: a for a in (impact or {}).get("affected", [])}
    late = (impact or {}).get("supplier")

    suppliers = sorted(i for i, n in nodes.items() if n["type"] == "Supplier")
    products = sorted((i for i, n in nodes.items() if n["type"] == "Material"), key=lambda p: (main_of.get(p, ""), p))
    levels = [i for i in ("MANUFACTURER", "DISTRIBUTOR") if i in nodes]

    y_mat = {p: TOP + k * ROW for k, p in enumerate(products)}
    height = TOP + len(products) * ROW
    y_sup = {}
    for s in suppliers:
        mine = [y_mat[p] for p in products if main_of.get(p) == s] or [TOP]
        y_sup[s] = sum(mine) / len(mine)
    span = height - TOP - BOX
    y_lvl = {lvl: TOP + span * (k + 1) / (len(levels) + 1) for k, lvl in enumerate(levels)}
    manu_stock = {e["source"]: e["stock"] for e in stocked if e["target"] == "MANUFACTURER"}

    parts = [f'<text class="sc-col" x="{X_SUP}" y="16">Suppliers</text>',
             f'<text class="sc-col" x="{X_MAT}" y="16">Products</text>',
             f'<text class="sc-col" x="{X_LVL}" y="16">Stock at</text>']

    # Lines first, boxes on top
    for e in stocked:
        if e["source"] in y_mat and e["target"] in y_lvl:
            parts.append(_edge(X_MAT + W_MAT, y_mat[e["source"]] + BOX / 2, X_LVL, y_lvl[e["target"]] + BOX / 2, "stock",
                               f"{short_names.get(e['source'], e['source'])}: {e['stock']:,} in stock at the {e['target'].lower()}"))
    for e in sorted(supplies, key=lambda e: e["source"] == late):  # late lines drawn last, on top
        s, p = e["source"], e["target"]
        if e["is_main"]:
            cls = "late" if s == late else ""
            tip = f"{nodes[s]['label']} is the main supplier of {short_names.get(p, p)}: {e['lead_time_weeks']} weeks lead time"
        else:
            cls = "alt backup" if backups.get(p) == s else "alt"
            tip = f"Backup: {nodes[s]['label']} can deliver {short_names.get(p, p)} in {e['lead_time_weeks']} weeks"
        parts.append(_edge(X_SUP + W_SUP, y_sup[s] + BOX / 2, X_MAT, y_mat[p] + BOX / 2, cls, tip))

    for s in suppliers:
        n = nodes[s]
        count = sum(1 for p in products if main_of.get(p) == s)
        if s == late:
            parts.append(f'<rect class="sc-pulse" x="{X_SUP}" y="{y_sup[s]}" width="{W_SUP}" height="{BOX}" rx="12"/>')
            sub = f"{s} · {impact['delay_weeks']} weeks late"
            parts.append(_box(X_SUP, y_sup[s], W_SUP, "delayed", n["label"], sub, f"{n['label']} is late", "sc-fill"))
        else:
            sub = f"{s} · main supplier of {count}"
            parts.append(_box(X_SUP, y_sup[s], W_SUP, "", n["label"], sub, f"{n['label']}: delivering as planned"))

    for p in products:
        a = affected.get(p)
        name = short_names.get(p, p)
        if a:
            risk = a["ShortageRisk"]
            need = a["LeadTimeWeeks"] + impact["delay_weeks"]
            if risk == "HIGH":
                sub = f"runs out {short_date(a['ShortageStartWeek'])} · {a['ExpectedShortageQuantity']:,} short"
            else:
                sub = f"{a['WeeksOfCover']:.1f} weeks of stock · needs {need}"
            tip = f"{nodes[p]['label']}: {a['WeeksOfCover']:.1f} weeks of stock, the delayed delivery takes {need} weeks"
            parts.append(_box(X_MAT, y_mat[p], W_MAT, risk, name, sub, tip, "sc-fill" if risk in ("HIGH", "MEDIUM") else ""))
        else:
            stock = manu_stock.get(p)
            sub = f"{stock:,} in stock" if stock is not None else ""
            parts.append(_box(X_MAT, y_mat[p], W_MAT, "", name, sub, nodes[p]["label"]))

    for lvl in levels:
        count = sum(1 for e in stocked if e["target"] == lvl)
        parts.append(_box(X_LVL, y_lvl[lvl], W_LVL, "level", nodes[lvl]["label"], f"stock of {count} products",
                          f"{nodes[lvl]['label']}", "sc-navy"))

    if late:
        n_high = sum(a["ShortageRisk"] == "HIGH" for a in affected.values())
        label = f"{nodes[late]['label']} {impact['delay_weeks']} weeks late: {n_high} of {len(affected)} products run out before the delivery"
    else:
        label = f"{len(suppliers)} suppliers deliver {len(products)} products, stocked at the {' and '.join(l.lower() for l in levels)}"
    return (f'<svg class="sc-net" viewBox="0 0 {W} {height}" role="img" aria-label="{escape(label)}" '
            f'xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg>')


def legend(late: bool) -> str:
    items = ['<span><i></i>Main supplier</span>', '<span><i class="alt"></i>Other supplier</span>']
    if late:
        items += ['<span><i class="late"></i>Late delivery</span>', '<span><i class="backup"></i>Backup for a product at risk</span>',
                  '<span class="pill p-bad dot">Runs out before delivery</span>', '<span class="pill p-warn dot">Tight</span>',
                  '<span class="pill p-ok dot">Enough stock</span>']
    return '<div class="sc-legend">' + "".join(items) + "</div>"