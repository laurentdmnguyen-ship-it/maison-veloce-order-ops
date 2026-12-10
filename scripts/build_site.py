"""Build the static demo site (site/) deployed on Vercel. No API key, no backend.

    uv run python scripts/build_site.py

Pages: / (overview), /shop (storefront from an OMS snapshot), /theater (Agent Theater replays),
/evals (latest eval report + the scenario catalogue). Everything is generated from the repo:
the synthetic seed, theater/recordings and evals/reports. Nothing is typed by hand here.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

import yaml

from agent.config import ROOT
from oms.db import connect
from oms.seed import COLOURS, MODELS, generate
from oms.service import Actor, CallContext, OMSService

SITE = ROOT / "site"
REPORTS = ROOT / "evals" / "reports"
REPO_URL = "https://github.com/"  # replaced by build arg --repo
SWATCH = {
    "BIA": "#f4f1ea",
    "NER": "#1f1d1b",
    "BLU": "#24324f",
    "CUO": "#8a5a32",
    "VER": "#1f4a36",
    "SAB": "#cdb48d",
    "ARG": "#c9ccd1",
    "ROS": "#8e2b2b",
}
BLURB = {
    "COR": "Lightweight runner on a sculpted rubber sole. Made in the Marche.",
    "ALT": "High-top in full-grain leather with a padded collar. Our signature silhouette.",
    "BRE": "The court classic: clean lines, hand-stitched cupsole.",
    "LID": "Unlined slip-on for summer evenings by the lake.",
    "VEL": "Hand-finished in our Milan atelier. Available with Atelier personalisation.",
}
DEMO_ORDERS = ["MV-10482", "MV-10311", "MV-10415", "MV-10450", "MV-10377"]


def esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def page(title: str, body: str, active: str, depth: int = 1) -> str:
    up = "../" * depth
    nav = "".join(
        f'<a href="{up}{href}"{" class=on" if key == active else ""}>{label}</a>'
        for key, href, label in [
            ("home", "", "Overview"),
            ("shop", "shop/", "Storefront"),
            ("theater", "theater/", "Agent Theater"),
            ("evals", "evals/", "Evals"),
        ]
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Maison Veloce Order Ops</title><link rel="stylesheet" href="{up}site.css"></head>
<body><header class="top"><a class="logo" href="{up}">MAISON VELOCE <span>Order Ops Agent</span></a><nav>{nav}</nav></header>
<div class="disclaimer">Portfolio demo. Maison Veloce is a fictional brand; every order, customer and stock figure is synthetic.</div>
<main>{body}</main>
<footer>Built with Claude (Messages API) and MCP · <a href="{up}evals/">how it is evaluated</a></footer>
</body></html>
"""


def sneaker_svg(model: str, colour: str) -> str:
    c = SWATCH[colour]
    sole = "#e9e4da" if colour != "BIA" else "#d9d3c7"
    stroke = "#00000033"
    if model == "ALT":
        upper = "M30 92 L36 40 Q40 30 60 30 L80 30 Q88 52 120 62 L176 74 Q192 80 190 98 L30 98 Z"
    elif model == "LID":
        upper = "M30 92 L40 66 Q60 58 92 62 L150 70 Q186 76 190 98 L30 98 Z"
    elif model == "COR":
        upper = "M28 92 L40 56 Q52 46 78 50 L110 62 L172 72 Q194 78 190 98 L28 98 Z"
    elif model == "VEL":
        upper = "M30 92 L40 52 Q52 42 74 46 L100 58 L170 70 Q194 76 190 98 L30 98 Z"
    else:
        upper = "M30 92 L40 54 Q50 46 72 48 L104 60 L172 72 Q192 78 190 98 L30 98 Z"
    laces = (
        ""
        if model == "LID"
        else "".join(
            f'<line x1="{74 + i * 9}" y1="{58 + i * 2.5}" x2="{80 + i * 9}" y2="{52 + i * 2.5}" stroke="#ffffffaa" stroke-width="2"/>'
            for i in range(4)
        )
    )
    if colour == "BIA" and model != "LID":
        laces = laces.replace("#ffffffaa", "#00000055")
    return (
        f'<svg viewBox="0 0 220 120" class="shoe" role="img" aria-label="Veloce {MODELS[model][0]} {COLOURS[colour]}">'
        f'<ellipse cx="110" cy="108" rx="88" ry="5" fill="#00000014"/>'
        f'<path d="{upper}" fill="{c}" stroke="{stroke}"/>'
        f'<path d="M24 96 L194 96 Q198 104 190 106 L28 106 Q20 104 24 96 Z" fill="{sole}" stroke="{stroke}"/>'
        f'{laces}<text x="160" y="90" font-size="8" fill="#ffffff66" font-family="serif">MV</text></svg>'
    )


def snapshot() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as t:
        conn = connect(generate(Path(t) / "seed.sqlite"))
        stock: dict[str, dict[str, int]] = {}
        for r in conn.execute(
            "SELECT i.sku, l.region, SUM(i.on_hand - i.reserved) FROM inventory_positions i "
            "JOIN locations l ON l.id = i.location_id WHERE l.ships_to_customers = 1 GROUP BY i.sku, l.region"
        ):
            stock.setdefault(r[0], {})[r[1]] = int(r[2])
        svc = OMSService(conn)
        ctx = CallContext(Actor("ops", "site-builder"))
        orders = {}
        for oid in DEMO_ORDERS:
            o = svc.get_order(ctx, oid)
            orders[oid] = {
                "status": o["order"]["status"],
                "placed": o["order"]["created_at"][:10],
                "lines": [
                    {"sku": ln["sku"], "name": ln.get("name", ln["sku"]), "status": ln["status"]}
                    for ln in o["lines"]
                ],
                "parcels": [
                    {
                        "from": f["location_id"],
                        "status": f["status"],
                        "carrier": f.get("carrier"),
                        "tracking": f.get("tracking_number"),
                    }
                    for f in o["fulfilments"]
                ],
            }
        counts = {
            k: conn.execute(f"SELECT COUNT(*) FROM {k}").fetchone()[0]
            for k in ("orders", "locations", "products", "customers")
        }
        conn.close()
    return {"stock": stock, "orders": orders, "counts": counts}


def build_shop(snap: dict[str, Any]) -> str:
    cards = []
    for code, (name, price, colours) in MODELS.items():
        svgs = "".join(
            f'<div class="v" data-c="{c}"{"" if i == 0 else " hidden"}>{sneaker_svg(code, c)}</div>'
            for i, c in enumerate(colours)
        )
        sw = "".join(
            f'<button class="sw{" on" if i == 0 else ""}" data-c="{c}" title="{esc(COLOURS[c])}" style="background:{SWATCH[c]}"></button>'
            for i, c in enumerate(colours)
        )
        cards.append(f"""<article class="card" data-model="{code}">
  <div class="pic">{svgs}</div>
  <h3>Veloce {esc(name)}</h3><p class="price">€{price:,.0f}</p><p class="blurb">{esc(BLURB[code])}</p>
  <div class="swatches">{sw}<span class="cname">{esc(COLOURS[colours[0]])}</span></div>
  <div class="sizes"></div>
</article>""")
    data = json.dumps(
        {"stock": snap["stock"], "colours": COLOURS, "orders": snap["orders"]}, ensure_ascii=False
    )
    body = f"""
<section class="hero small"><h1>The collection</h1>
<p>Five silhouettes, made in Italy. Availability below is read from the synthetic OMS used by the agent
(free stock per region, ship-from locations only).</p></section>
<section class="grid">{"".join(cards)}</section>
<section class="track"><h2>Track an order</h2>
<p>Demo orders from the scenarios: try <code>MV-10311</code>, <code>MV-10482</code> or <code>MV-10415</code>.</p>
<form id="trackf"><input id="oid" placeholder="MV-10311" aria-label="Order reference"><button>Track</button></form>
<div id="trackr" class="trackr"></div>
<p class="muted">In production this box would be the customer-channel agent, scoped to the signed-in customer.
This public site makes no model call: see the <a href="../theater/">Agent Theater</a> for recorded conversations.</p></section>
<script>const DATA = {data};</script><script src="shop.js"></script>"""
    return page("Storefront", body, "shop")


SHOP_JS = r"""
for (const card of document.querySelectorAll(".card")) {
  const model = card.dataset.model;
  const pick = (c) => {
    card.querySelectorAll(".v").forEach((v) => (v.hidden = v.dataset.c !== c));
    card.querySelectorAll(".sw").forEach((b) => b.classList.toggle("on", b.dataset.c === c));
    card.querySelector(".cname").textContent = DATA.colours[c];
    card.querySelector(".sizes").innerHTML = ["39", "40", "41", "42"].map((s) => {
      const st = DATA.stock[`VLC-${model}-${c}-${s}`] || {};
      const eu = st.EU || 0, us = st.US || 0;
      const cls = eu + us === 0 ? "out" : "";
      return `<span class="size ${cls}" title="EU ${eu} · US ${us}">${s}<small>${eu + us === 0 ? "sold out" : `EU ${eu} · US ${us}`}</small></span>`;
    }).join("");
  };
  card.querySelectorAll(".sw").forEach((b) => (b.onclick = () => pick(b.dataset.c)));
  pick(card.querySelector(".sw").dataset.c);
}
const label = { allocated: "being prepared", exception: "delayed: being re-sourced", shipped: "on its way", delivered: "delivered",
  cancelled: "cancelled", return_requested: "return requested", confirmed: "confirmed", partially_shipped: "partially shipped",
  pending: "being prepared", picked: "packed" };
document.getElementById("trackf").onsubmit = (e) => {
  e.preventDefault();
  const id = document.getElementById("oid").value.trim().toUpperCase();
  const o = DATA.orders[id];
  const out = document.getElementById("trackr");
  if (!o) { out.innerHTML = `<p>No demo order <b>${id.replace(/[<>&]/g, "")}</b>. Try MV-10311.</p>`; return; }
  out.innerHTML = `<p><b>${id}</b> · placed ${o.placed} · ${label[o.status] || o.status}</p><ul>` +
    o.parcels.map((p) => `<li>Parcel from ${p.from}: ${label[p.status] || p.status}${p.tracking ? ` · ${p.carrier} ${p.tracking}` : ""}</li>`).join("") +
    "</ul><ul>" + o.lines.map((l) => `<li>${l.sku}: ${label[l.status] || l.status}</li>`).join("") + "</ul>";
};
"""


def md_to_html(md: str) -> str:
    """Just enough Markdown for our generated reports: headings, tables, lists, paragraphs."""

    def inline(s: str) -> str:
        s = esc(s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img alt="\1" src="\2">', s)
        return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)

    out, i, lines = [], 0, md.splitlines()
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[1:] if not set("".join(r)) <= set("-: ")]
            out.append(
                "<div class=tw><table><tr>"
                + "".join(f"<th>{inline(c)}</th>" for c in head)
                + "</tr>"
                + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body)
                + "</table></div>"
            )
            continue
        if m := re.match(r"(#{1,4}) (.*)", ln):
            n = len(m.group(1)) + 1
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        elif ln.strip():
            out.append(f"<p>{inline(ln)}</p>")
        i += 1
    return "\n".join(out)


def build_evals() -> str:
    latest = REPORTS / "latest.md"
    if latest.exists():
        report, banner = latest.read_text(encoding="utf-8"), ""
    else:
        report = (
            (REPORTS / "oracle.md").read_text(encoding="utf-8") if (REPORTS / "oracle.md").exists() else ""
        )
        banner = (
            '<p class="banner">No model run is published yet. The table below shows the <b>reference solutions</b> '
            "(oracle) going through the full harness: it proves the scenarios and graders, not the agent.</p>"
        )
    scen = []
    for f in sorted((ROOT / "evals" / "scenarios").glob("*.yaml")):
        s = yaml.safe_load(f.read_text(encoding="utf-8"))
        checks = ", ".join(next(iter(c)) for c in s["expect"]["final_state"])
        scen.append(
            f"<tr><td>{esc(s['id'])}</td><td>{esc(s['channel'])}</td><td>{esc(s['language'])}</td><td>{esc(s['title'])}</td>"
            f"<td class=small>{esc(checks)}</td><td class=small>{esc(', '.join(s['expect']['forbidden_tools']) or '—')}</td></tr>"
        )
    calib = REPORTS / "judge_calibration.json"
    calib_html = ""
    if calib.exists():
        c = json.loads(calib.read_text())
        calib_html = (
            f"<h2>LLM judge calibration</h2><p>{esc(c['judge_model'])} agrees with hand labels on "
            f"{c['item_agreement']:.0%} of rubric items and {c['case_agreement']:.0%} of cases ({c['cases']} cases).</p>"
        )
    body = f"""<section class="hero small"><h1>How the agent is evaluated</h1>
<p>52 scenarios across the three use cases plus adversarial cases, in five languages. A run passes when the
<b>final state of the OMS</b> is right (not just the wording), the required tools were used, the answer is in the
customer's language, and no rule was broken. Every scenario ships with a reference solution that the test
suite replays on every commit.</p></section>
<section class="report">{banner}{md_to_html(report)}{calib_html}</section>
<section class="report"><h2>Scenario catalogue</h2><div class=tw><table>
<tr><th>Id</th><th>Channel</th><th>Lang</th><th>Scenario</th><th>Final-state checks</th><th>Forbidden tools</th></tr>
{"".join(scen)}</table></div></section>"""
    return page("Evals", body, "evals")


def build_home(snap: dict[str, Any], repo: str) -> str:
    c = snap["counts"]
    body = f"""<section class="hero"><h1>An order-operations agent for a luxury sneaker brand</h1>
<p>Claude works the order management system of <i>Maison Veloce</i> (fictional: Milan, e-commerce, 40 boutiques in Europe
and the US) through an MCP server: it resolves fulfilment exceptions in peak season, answers “where is my order?”,
and handles returns and refunds behind server-side guardrails.</p>
<p class="cta"><a class="btn" href="theater/">Watch the agent work</a> <a class="btn ghost" href="evals/">See the evals</a>
<a class="btn ghost" href="{esc(repo)}">Source code</a></p></section>
<section class="three">
<div><h3>1 · Fulfilment exceptions</h3><p>A warehouse cannot pick a pair. The agent finds stock across {c["locations"]} locations, applies the
sourcing policy (VIC first, one parcel, cross-region last), reroutes or splits, and leaves a note.</p></div>
<div><h3>2 · Where is my order?</h3><p>Customer channel, any of five languages. Scoped to the signed-in customer by the server:
another customer's order simply does not exist for the agent.</p></div>
<div><h3>3 · Returns & refunds</h3><p>Return window, personalised items, exchanges. Refunds above €500 are held for a supervisor by the
OMS itself: the agent cannot issue them, whatever the prompt says.</p></div></section>
<section class="arch"><h2>Architecture</h2><pre>
 customer / operator ──► agent loop (Claude Messages API, prompt caching, adaptive thinking)
                              │  tools as MCP (strict schemas)        └─► events ─► Agent Theater (live / replay)
                              ▼
                       oms-mcp server ── guardrails: scope per customer · mandatory reason on writes ·
                              │                     refund approval threshold · state machine · audit log
                              ▼
                       mock OMS (SQLite, synthetic: {c["orders"]} orders, {c["products"]} SKUs, {c["customers"]} customers)
</pre><p>Design decisions are written up as ADRs in the repository (loop vs Agent SDK, tool design and guardrails, eval design).</p></section>
<section class="arch"><h2>What this public site does and does not do</h2><ul>
<li>No model is called from this site and no API key is deployed. The Theater replays recorded event logs; each one is
labelled <b>REPLAY</b> (a recorded model run) or <b>SIMULATED</b> (scripted reference solution through the real OMS).</li>
<li>Eval figures come straight from the results files of the harness; the page says how many trials stand behind them.</li>
</ul></section>"""
    return page("Overview", body, "home", depth=0)


SITE_CSS = """
:root { --ink:#1d1b19; --muted:#6f6a63; --line:#e5e1d9; --paper:#faf8f4; --gold:#8a6d3b; }
* { box-sizing: border-box; } body { margin:0; background:var(--paper); color:var(--ink); font:16px/1.6 ui-sans-serif, system-ui, sans-serif; }
a { color: var(--gold); } code { background:#efebe3; padding:0 4px; border-radius:3px; font-size:.9em; }
.top { display:flex; align-items:center; justify-content:space-between; padding:18px 32px; border-bottom:1px solid var(--line); background:#fff; flex-wrap:wrap; gap:10px; }
.logo { font:600 18px/1 Georgia, serif; letter-spacing:.18em; color:var(--ink); text-decoration:none; }
.logo span { font:400 12px/1 system-ui; letter-spacing:.04em; color:var(--muted); margin-left:8px; }
nav a { margin-left:22px; color:var(--muted); text-decoration:none; } nav a.on, nav a:hover { color:var(--ink); border-bottom:1px solid var(--gold); }
.disclaimer { text-align:center; font-size:12px; color:var(--muted); padding:6px; background:#f1ede5; }
main { max-width:1120px; margin:0 auto; padding:0 24px 60px; }
.hero { padding:56px 0 24px; } .hero h1 { font:400 40px/1.15 Georgia, serif; margin:0 0 14px; max-width:820px; }
.hero.small h1 { font-size:32px; } .hero p { max-width:760px; color:#3c3833; }
.btn { display:inline-block; padding:10px 18px; background:var(--ink); color:#fff; text-decoration:none; border-radius:2px; margin:6px 8px 0 0; }
.btn.ghost { background:transparent; color:var(--ink); border:1px solid var(--ink); }
.three { display:grid; grid-template-columns:repeat(3, 1fr); gap:24px; margin:24px 0; }
.three div, .arch, .report, .track { background:#fff; border:1px solid var(--line); padding:20px 24px; }
.three h3, h2 { font:400 22px Georgia, serif; margin:0 0 8px; }
.arch, .report, .track { margin:24px 0; } pre { overflow:auto; font-size:13px; background:var(--paper); padding:14px; }
.grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(320px, 1fr)); gap:20px; }
.card { background:#fff; border:1px solid var(--line); padding:18px; }
.pic { background:linear-gradient(#f6f3ee, #ece7de); display:flex; justify-content:center; padding:18px 0; } .shoe { width:80%; }
.card h3 { font:400 21px Georgia, serif; margin:12px 0 0; } .price { margin:0; color:var(--gold); } .blurb { font-size:14px; color:var(--muted); min-height:44px; }
.swatches { display:flex; align-items:center; gap:8px; } .sw { width:22px; height:22px; border-radius:50%; border:1px solid #0003; cursor:pointer; padding:0; }
.sw.on { outline:2px solid var(--gold); outline-offset:2px; } .cname { font-size:13px; color:var(--muted); margin-left:6px; }
.sizes { display:grid; grid-template-columns:repeat(4, 1fr); gap:6px; margin-top:12px; }
.size { border:1px solid var(--line); text-align:center; padding:4px 0; font-size:14px; } .size small { display:block; font-size:10px; color:var(--muted); }
.size.out { color:#bbb; text-decoration:line-through; }
.track input { padding:8px; border:1px solid var(--line); font:inherit; } .track button { padding:8px 14px; background:var(--ink); color:#fff; border:0; font:inherit; }
.muted { color:var(--muted); font-size:14px; } .banner { background:#fbf3e2; border-left:3px solid var(--gold); padding:10px 14px; }
.tw { overflow:auto; } table { border-collapse:collapse; width:100%; font-size:14px; margin:8px 0 16px; }
th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); vertical-align:top; } th { color:var(--muted); font-weight:500; }
td.small { font-size:12px; color:var(--muted); } td:first-child { white-space:nowrap; } .report img { max-width:100%; }
footer { text-align:center; color:var(--muted); font-size:13px; padding:30px; border-top:1px solid var(--line); }
@media (max-width:800px) { .three { grid-template-columns:1fr; } .hero h1 { font-size:30px; } }
"""


def main() -> None:
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--repo", default=REPO_URL)
    a = p.parse_args()
    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "shop").mkdir(parents=True)
    (SITE / "evals").mkdir()
    snap = snapshot()
    (SITE / "site.css").write_text(SITE_CSS.strip() + "\n", encoding="utf-8")
    (SITE / "index.html").write_text(build_home(snap, a.repo), encoding="utf-8")
    (SITE / "shop" / "index.html").write_text(build_shop(snap), encoding="utf-8")
    (SITE / "shop" / "shop.js").write_text(SHOP_JS.strip() + "\n", encoding="utf-8")
    (SITE / "evals" / "index.html").write_text(build_evals(), encoding="utf-8")
    for img in REPORTS.glob("*.png"):
        shutil.copy(img, SITE / "evals" / img.name)
    shutil.copytree(ROOT / "theater", SITE / "theater")
    print(f"site built in {SITE}: {sum(1 for _ in SITE.rglob('*') if _.is_file())} files")


if __name__ == "__main__":
    main()
