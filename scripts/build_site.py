"""Build the static demo site (site/) deployed on Vercel. No API key, no backend.

    uv run python scripts/build_site.py

Four spaces, each on its own page:

- /              the door: one sentence and three ways in
- /boutique/     the storefront, browsed freely: collection, product, bag, checkout with a
                 demonstration payment, then "My account" where post-purchase moments are
                 replayed from real recorded agent runs
- /back-office/  the operator's view of the same runs: steps, tools, guardrails, approvals, audit
- /architecture/ how it is built and evaluated, for a technical reader
- /evals/        the full eval report and scenario catalogue; /theater/ is the raw developer view

Data comes from the repo only: the synthetic seed, theater/recordings and evals/reports. Front
end sources live in site_src/. No model is called from the site.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

import yaml

from agent.config import ROOT
from oms.db import connect
from oms.seed import COLOURS, MODELS, generate

SITE = ROOT / "site"
SRC = ROOT / "site_src"
IMG = SRC / "img"
REPORTS = ROOT / "evals" / "reports"
REPO_URL = "https://github.com/laurentdmnguyen-ship-it/maison-veloce-order-ops"
SWATCH = {
    "BIA": "#f4f1ea",
    "NER": "#1f1d1b",
    "BLU": "#24324f",
    "CUO": "#8a5a32",
    "VER": "#1f4a36",
    "SAB": "#cdb48d",
    "ARG": "#c9ccd1",
    "ROS": "#8e2b2b",
    "BOR": "#5a1a22",
}
TYPE = {
    "COR": "Leather sneaker",
    "ALT": "Penny loafer",
    "BRE": "Derby",
    "LID": "Chelsea boot",
    "VEL": "Lace-up ankle boot",
}
BLURB = {
    "COR": "A clean white leather sneaker on a stitched cupsole. Made in the Marche.",
    "ALT": "Penny loafer in full-grain calf, hand-stitched apron. Our signature silhouette.",
    "BRE": "Derby in burnished calf with a leather sole, for every day.",
    "LID": "Chelsea boot in soft suede with elastic gussets. Pulls on in a second.",
    "VEL": "Lace-up ankle boot, hand-finished in our Milan atelier. Available with Atelier personalisation.",
}
# Product photos (site_src/img, from scripts/optimize_images.py): photos per colour code and the
# colour shown by default. Colours without a photo fall back to the default photo.
PHOTOS = {
    "ALT": {
        "byColour": {
            "NER": ["alta-black", "alta-black-profile", "alta-black-top", "alta-black-detail"],
            "CUO": ["alta-cognac"],
        },
        "main": "NER",
    },
    "COR": {"byColour": {"BIA": ["corsa-white"]}, "main": "BIA"},
    "BRE": {"byColour": {"BOR": ["brera-bordeaux"]}, "main": "BOR"},
    "LID": {"byColour": {"SAB": ["lido-sand"]}, "main": "SAB"},
    "VEL": {"byColour": {"NER": ["vela-black"]}, "main": "NER"},
}
RUNS = (("fulfil", 1), ("track", 2), ("returns", 3))


def esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _width(name: str) -> int:
    from PIL import Image

    return Image.open(IMG / f"{name}.webp").width


def img_tag(name: str, alt: str, up: str, sizes: str = "100vw", cls: str = "", eager: bool = False) -> str:
    w = _width(name)
    load = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return (
        f'<img class="{cls}" src="{up}img/{name}-sm.webp" srcset="{up}img/{name}-sm.webp {w // 2}w, '
        f'{up}img/{name}.webp {w}w" sizes="{sizes}" alt="{esc(alt)}" {load} decoding="async">'
    )


# ---------------------------------------------------------------------------- data


def snapshot() -> dict[str, Any]:
    """Free stock per SKU and region, locations, demo customers and counts, from the synthetic seed."""
    with tempfile.TemporaryDirectory() as t:
        conn = connect(generate(Path(t) / "seed.sqlite"))
        stock: dict[str, dict[str, int]] = {}
        for r in conn.execute(
            "SELECT i.sku, l.region, SUM(i.on_hand - i.reserved) FROM inventory_positions i "
            "JOIN locations l ON l.id = i.location_id WHERE l.ships_to_customers = 1 GROUP BY i.sku, l.region"
        ):
            stock.setdefault(r[0], {})[r[1]] = int(r[2])
        for k in stock:
            stock[k].setdefault("EU", 0)
            stock[k].setdefault("US", 0)
        locations = dict(conn.execute("SELECT id, name FROM locations").fetchall())
        customers = {
            r[0]: {"id": r[0], "first": r[1], "last": r[2], "email": r[3], "tier": r[4]}
            for r in conn.execute("SELECT id, first_name, last_name, email, tier FROM customers")
        }
        counts = {
            k: conn.execute(f"SELECT COUNT(*) FROM {k}").fetchone()[0]
            for k in ("orders", "locations", "products", "customers")
        }
        conn.close()
    return {"stock": stock, "locations": locations, "customers": customers, "counts": counts}


def load_recordings() -> dict[str, list[dict[str, Any]]]:
    rec = ROOT / "theater" / "recordings"
    out = {}
    for key, n in RUNS:
        lines = (rec / f"demo-{n}.jsonl").read_text(encoding="utf-8").splitlines()
        out[key] = [e for e in map(json.loads, filter(None, lines)) if e["type"] != "usage"]
    return out


def personas(demos: dict[str, list[dict[str, Any]]], customers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """One demo account per customer whose order appears in a recorded run (from its get_order result)."""
    out: dict[str, dict[str, Any]] = {}
    for key, events in demos.items():
        order = next(
            (e["result"]["order"] for e in events if e["type"] == "tool_result" and e["name"] == "get_order"),
            None,
        )
        if not order:
            continue
        c = customers[order["customer_id"]]
        slug = unicodedata.normalize("NFKD", c["first"]).encode("ascii", "ignore").decode().lower()
        p = out.setdefault(slug, {**c, "city": order["ship_city"], "runs": []})
        p["runs"].append(key)
    return out


def _table(md: str, heading: str) -> list[dict[str, str]]:
    sec = md.split(heading, 1)
    if len(sec) < 2:
        return []
    rows = []
    for ln in sec[1].strip().splitlines():
        if not ln.startswith("|"):
            break
        rows.append([c.strip().strip("`") for c in ln.strip("|").split("|")])
    if len(rows) < 3:
        return []
    return [dict(zip(rows[0], r, strict=False)) for r in rows[2:]]


def variant_label(v: str) -> str:
    model, _, prompt = v.partition("/")
    name = model.replace("-", " ").title().replace(" 5 5", " 5.5")
    return f"Claude {name}, prompt {prompt}"


def parse_report(path: Path) -> dict[str, Any] | None:
    """Figures from a generated eval report (evals/report.py). Nothing here is typed by hand."""
    if not path.exists():
        return None
    md = path.read_text(encoding="utf-8")
    head = re.search(r"(\d+) scenarios x (\d+) variants? x (\d+) trials? = (\d+) runs", md)
    run = re.search(r"run `([^`]+)`", md)
    spend = re.search(r"Total API spend: \$(\d+(?:\.\d+)?)", md)
    summary = _table(md, "## Summary by variant")
    if not head or not summary:
        return None
    return {
        "run": run.group(1) if run else path.stem,
        "scenarios": int(head.group(1)),
        "trials": int(head.group(3)),
        "runs": int(head.group(4)),
        "spend": float(spend.group(1)) if spend else None,
        "summary": summary,
        "by_uc": _table(md, "## Pass rate by use case"),
    }


def eval_summary(rep: dict[str, Any] | None) -> dict[str, Any] | None:
    """Headline: the last variant of the latest report (the newest prompt when several are compared)."""
    if not rep:
        return None
    row = rep["summary"][-1]
    return {
        "scenarios": rep["scenarios"],
        "trials": rep["trials"],
        "variant": variant_label(row["Variant"]),
        "pass": row["Pass rate (mean ± sd over trials)"].split(" ")[0],
        "violations": row["Violations"],
        "cost": row["Cost / task"],
    }


def calibration() -> dict[str, Any] | None:
    f = REPORTS / "judge_calibration.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def scenario_stats() -> tuple[int, int]:
    langs, n = set(), 0
    for f in (ROOT / "evals" / "scenarios").glob("*.yaml"):
        n += 1
        langs.add(yaml.safe_load(f.read_text(encoding="utf-8"))["language"])
    return n, len(langs)


def site_data(snap: dict[str, Any], rep: dict[str, Any] | None) -> dict[str, Any]:
    demos = load_recordings()
    return {
        "products": [
            {"code": c, "name": n, "price": p, "colours": cols, "blurb": BLURB[c], "type": TYPE[c]}
            for c, (n, p, cols) in MODELS.items()
        ],
        "colours": {k: {"name": v, "hex": SWATCH[k]} for k, v in COLOURS.items()},
        "stock": snap["stock"],
        "locations": snap["locations"],
        "demos": demos,
        "personas": personas(demos, snap["customers"]),
        "photos": {
            c: {**ph, "colour": ph["main"] if ph["main"] in MODELS[c][2] else MODELS[c][2][0]}
            for c, ph in PHOTOS.items()
        },
        "img": "../img/",
        "imgW": {f.stem: _width(f.stem) for f in IMG.glob("*.webp") if not f.stem.endswith("-sm")},
        "evals": eval_summary(rep),
    }


# ---------------------------------------------------------------------------- page chrome

NAV = [
    ("boutique", "boutique/", "Boutique"),
    ("back-office", "back-office/", "Back office"),
    ("architecture", "architecture/", "How it's built"),
    ("evals", "evals/", "Evals"),
]


def page(
    title: str, body: str, active: str, depth: int = 1, cls: str = "", scripts: tuple[str, ...] = ()
) -> str:
    up = "../" * depth
    js = "".join(f'<script src="{up}{s}"></script>' for s in scripts)
    nav = "".join(
        f'<a href="{up}{href}"{" class=on" if key == active else ""}>{label}</a>' for key, href, label in NAV
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Maison Veloce</title><link rel="stylesheet" href="{up}site.css"></head>
<body class="{cls}"><header class="top"><a class="logo" href="{up}">MAISON VELOCE</a><nav>{nav}</nav></header>
<main>{body}</main>
<footer class="foot"><div><p class="logo sm">MAISON VELOCE</p><p>A fictional luxury shoemaker. Every order, customer and stock
figure is synthetic, and no model is called from this site.</p></div>
<div><p class="h">Explore</p><a href="{up}boutique/">Boutique</a><a href="{up}back-office/">Back office</a>
<a href="{up}architecture/">How it's built</a></div>
<div><p class="h">Under the hood</p><a href="{up}evals/">Eval report</a><a href="{up}theater/">Developer view</a>
<a href="{REPO_URL}">Source code</a></div></footer>
{js}</body></html>
"""


def shell(title: str, name: str) -> str:
    """Single-page app (boutique, back office): data, shared narration helpers, then the page's own script."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Maison Veloce</title><link rel="stylesheet" href="{name}.css"></head>
<body><div id="app"></div>
<noscript><p style="padding:40px">This demonstration needs JavaScript.</p></noscript>
<script src="../assets/data.js"></script><script src="../assets/agent.js"></script><script src="{name}.js"></script>
</body></html>
"""


REDIRECT = """<!doctype html><meta charset="utf-8"><title>Maison Veloce</title>
<meta http-equiv="refresh" content="0; url=../boutique/"><a href="../boutique/">Continue to the boutique</a>"""


# ---------------------------------------------------------------------------- home


def build_home() -> str:
    door = """<a class="door" href="{href}">{img}<div class="door-t"><span class="kicker">{n}</span><h2>{title}</h2>
<p>{text}</p><span class="arrow">{cta} →</span></div></a>"""
    sizes = "(max-width: 900px) 100vw, 33vw"
    doors = [
        door.format(
            href="boutique/",
            img=img_tag("collection", "The Maison Veloce collection", "", sizes),
            n="01 · As a client",
            title="The boutique",
            text="Browse the collection, choose a size, check out with a demonstration card. Then open your "
            "account: track an order, cancel a pair, send one back, and watch the agent answer.",
            cta="Enter the boutique",
        ),
        door.format(
            href="back-office/",
            img=img_tag("milan-warehouse", "Shelves of shoe boxes in the Milan warehouse", "", sizes),
            n="02 · As an operator",
            title="The back office",
            text="The same orders seen from inside: every tool the agent called, what it changed, the rules "
            "the system enforced, the refund waiting for a supervisor, the audit trail.",
            cta="Open the back office",
        ),
        door.format(
            href="architecture/",
            img=img_tag("paris-boutique", "The Maison Veloce boutique in Paris", "", sizes),
            n="03 · As a builder",
            title="How it's built",
            text="Architecture, design decisions, how the agent is evaluated before it ships, what it costs, "
            "and what it would take to run it on a real order system.",
            cta="See the architecture",
        ),
    ]
    body = f"""<section class="home-hero">{img_tag("hero", "A black Maison Veloce loafer in a ring of light", "", "100vw", eager=True)}
<div class="home-hero-t"><p class="kicker">Maison Veloce · Order operations agent</p>
<h1>A Claude agent runs the orders behind this boutique.</h1>
<p>It reroutes delayed parcels, answers clients in their language, opens returns, and stops where a person must decide.
You never see it while you shop. Watch it work.</p>
<a class="hero-cta" href="#live">Watch the agent work ↓</a></div></section>
<section id="live" class="live"><div class="live-h"><p class="kicker">The agent at work · replayed from real runs</p>
<h2>Request, tools, guardrails, result.</h2>
<p>Three runs of Claude, recorded once against the synthetic order system. Every tool call goes through an MCP server, and
every change is checked by the order system itself before it happens.</p>
<div class="live-tabs" role="tablist"></div></div>
<div class="live-panel"><ol class="live-stages"><li><span>1</span>Request</li><li><span>2</span>Tools · MCP</li>
<li><span>3</span>Guardrails</li><li><span>4</span>Result</li></ol><ol class="live-feed" aria-live="polite"></ol></div></section>
<section class="doors">{"".join(doors)}</section>"""
    return page(
        "Order operations agent",
        body,
        "",
        depth=0,
        cls="home",
        scripts=("assets/data.js", "assets/agent.js", "assets/home.js"),
    )


# ---------------------------------------------------------------------------- architecture


def diagram(n_scen: int, n_lang: int) -> str:
    """The agent's architecture as HTML: main flow left to right, quality and visibility around it."""
    return f"""<figure class="arch" role="img" aria-label="Architecture: a request from a channel enters the Claude agent loop on the
Messages API, which calls tools on an MCP server; every write passes server-side guardrails before reaching the order system.
Around it, the eval harness, the test suite and the event stream (Agent Theater, back office).">
<div class="arch-flow">
  <div class="arch-col"><p class="arch-h"><span>1</span>Channels</p>
    <div class="abox"><b>Client chat</b><span>Boutique, “My account”. The client’s identity comes from the signed-in session.</span></div>
    <div class="abox"><b>Operations console</b><span>Fulfilment exceptions, analysts, supervisors.</span></div></div>
  <div class="arch-link"><i>request</i></div>
  <div class="arch-col"><p class="arch-h"><span>2</span>Agent loop</p>
    <div class="abox dark"><b>Claude · Messages API</b><ul>
      <li>Manual tool-use loop, about 300 lines, no framework</li>
      <li>Prompt caching: tools + system, then the conversation</li>
      <li>Adaptive thinking, server-side fallback model</li>
      <li>System prompt versioned per channel (v1, v2)</li>
      <li>Tokens, cache hits, latency and cost per call</li></ul></div></div>
  <div class="arch-link"><i>tool_use</i><i class="back">result</i></div>
  <div class="arch-col"><p class="arch-h"><span>3</span>MCP server</p>
    <div class="abox dark"><b>oms-mcp · 14 tools ops / 9 client</b><ul>
      <li>One tool per business action: 7 reads, 7 writes</li>
      <li>Strict JSON schemas, descriptions that say what a tool does not do</li>
      <li>Least privilege: the client channel never sees sourcing tools</li>
      <li>Errors as <code>{{error, message, hint}}</code></li></ul></div></div>
  <div class="arch-link"><i>write</i></div>
  <div class="arch-col"><p class="arch-h"><span>4</span>Guardrails, server side</p>
    <div class="abox guard"><ul>
      <li><b>Client scope</b> from the session, never from a tool argument; “not yours” = “not found”</li>
      <li><b>Refund above €500</b> created as pending: a person approves</li>
      <li><b>A reason</b> is required on every write</li>
      <li><b>State machine</b>: no cancel after pick, no reroute after shipping</li>
      <li><b>Audit log</b> of every attempt, accepted or refused</li></ul></div>
    <div class="arch-down"></div>
    <div class="abox"><b>Order management system</b><span>Mock OMS on SQLite, synthetic seed: orders, stock in 40 locations,
    returns, refunds, policies. A real OMS behind the same tools in production.</span></div></div>
</div>
<div class="arch-around"><p class="arch-h">Around the agent</p>
  <div class="abox"><b>Evals · {n_scen} scenarios</b><span>3 use cases + adversarial, {n_lang} languages. Graded on the final state
  of the OMS, forbidden tools counted as violations, a calibrated LLM judge for what the database can't see.</span></div>
  <div class="abox"><b>Tests · pytest, no API key</b><span>OMS rules, MCP server, agent loop with a fake Claude, and every
  scenario's reference solution replayed on each commit. Anonymisation check in CI.</span></div>
  <div class="abox"><b>Event stream → Theater and back office</b><span>Every message, thought, tool call, cost and OMS
  before/after snapshot as JSONL. The site replays recorded runs.</span></div></div>
<figcaption class="fine">The prompt can be wrong or injected: the rules hold anyway, because they live in the server and the OMS,
not in the prompt (ADR-003).</figcaption>
</figure>"""


def _pct(s: str) -> str:
    return s.split(" ")[0]


def results_html(rep: dict[str, Any] | None) -> str:
    if not rep:
        return "<p>No model run is published yet.</p>"
    rows = "".join(
        f"<tr><td>{esc(variant_label(r['Variant']))}</td><td><b>{esc(_pct(r['Pass rate (mean ± sd over trials)']))}</b></td>"
        f"<td>{esc(r.get('pass^k', ''))}</td><td>{esc(r['Violations'])}</td><td>{esc(r.get('Judge pass', ''))}</td>"
        f"<td>{esc(r['Cost / task'])}</td><td>{esc(r.get('p50 / p95 latency', ''))}</td></tr>"
        for r in rep["summary"]
    )
    uc_cols = [c for c in (rep["by_uc"][0] if rep["by_uc"] else {}) if c != "Variant"]
    uc = ""
    if uc_cols:
        uc = (
            "<h3>By use case</h3><div class=tw><table><tr><th>Variant</th>"
            + "".join(f"<th>{esc(c)}</th>" for c in uc_cols)
            + "</tr>"
            + "".join(
                f"<tr><td>{esc(variant_label(r['Variant']))}</td>"
                + "".join(f"<td>{esc(r[c])}</td>" for c in uc_cols)
                + "</tr>"
                for r in rep["by_uc"]
            )
            + "</table></div>"
        )
    spend = f" Total API spend for this run: ${rep['spend']:.2f}." if rep["spend"] is not None else ""
    return f"""<p class="fine">Run <code>{esc(rep["run"])}</code>: {rep["scenarios"]} scenarios × {len(rep["summary"])} variant(s) ×
{rep["trials"]} trials = {rep["runs"]} runs.{spend} pass^k is the share of scenarios that pass on every trial.</p>
<div class=tw><table><tr><th>Variant</th><th>Pass rate</th><th>pass^k</th><th>Violations</th><th>Judge</th><th>Cost / task</th><th>Latency p50 / p95</th></tr>{rows}</table></div>{uc}"""


def build_architecture(rep: dict[str, Any] | None, snap: dict[str, Any]) -> str:
    n_scen, n_lang = scenario_stats()
    ev = eval_summary(rep)
    cal = calibration()
    c = snap["counts"]
    kpi = ""
    if ev:
        kpi = f"""<div class="kpis"><div><b>{esc(ev["pass"])}</b><span>pass rate, {esc(ev["variant"])}</span></div>
<div><b>{esc(ev["violations"])}</b><span>rule violations over {ev["scenarios"]} scenarios × {ev["trials"]} trials</span></div>
<div><b>{esc(ev["cost"])}</b><span>model cost per task</span></div>
<div><b>{n_lang}</b><span>languages tested</span></div></div>"""
    cal_html = ""
    if cal:
        cal_html = f"""<p>The judge ({esc(cal["judge_model"].replace("claude-", "Claude ").replace("-5-5", " 5.5").title())}) is itself tested against
{cal["cases"]} hand-labelled answers: it agrees on <b>{cal["item_agreement"]:.0%}</b> of rubric items and <b>{cal["case_agreement"]:.0%}</b>
of whole cases, up from 80% and 58% before it was shown what the agent sees (the signed-in client, the brand's policies):
it was failing true statements as invented. The remaining disagreements are listed in the report, and the judge never
overrides the deterministic grade.</p>"""
    big = parse_report(REPORTS / "j6-sonnet-v2-judge.md")
    big_html = ""
    if big:
        r = big["summary"][-1]
        big_html = (
            f"<p>The larger model, {esc(variant_label(r['Variant']))}, scores {esc(_pct(r['Pass rate (mean ± sd over trials)']))} "
            f"on the same checks with the judge on ({esc(r.get('Judge pass', 'n/a'))} judge pass), at {esc(r['Cost / task'])} per task: "
            "the small model with the better prompt does as well for a fraction of the cost.</p>"
        )
    body = f"""<section class="page-hero"><p class="kicker">How it's built</p>
<h1>Designed the way I would scope it for a client.</h1>
<p class="lead">Start from the business problem, keep the rules in the system rather than in the prompt, and measure quality
before anything ships. This page walks through the choices, the numbers and the limits.</p>
<nav class="toc"><a href="#problem">The problem</a><a href="#architecture">Architecture</a><a href="#decisions">Decisions</a>
<a href="#evals">Evaluation</a><a href="#limits">Limits</a><a href="#production">To production</a></nav></section>

<section id="problem" class="block"><div class="block-h"><p class="kicker">01</p><h2>The problem</h2></div><div class="block-b">
<p>In a luxury house, an order that goes wrong is a client relationship at risk. Three moments create most of the work for
operations and client services:</p>
<div class="cards3">
<div><h3>Fulfilment exceptions</h3><p>A warehouse can't pick a pair at peak season. An analyst checks stock across screens,
applies the sourcing rules from memory, reroutes, writes a note. Express promises slip while the backlog grows.</p></div>
<div><h3>“Where is my order?”</h3><p>The most frequent reason clients get in touch, often with a change attached: cancel a pair,
swap a size. Answered in the client's language, any time.</p></div>
<div><h3>Returns and refunds</h3><p>Return windows, personalised items, refund limits: policies applied case by case.
Money must never move without the right approval.</p></div></div>
<div class="sizing"><p class="kicker">Illustrative sizing · assumptions to replace with a brand's own data</p>
<div class="kpis"><div><b>≈ 450 h</b><span>analyst time freed in one peak season: 3,000 exceptions × 9 minutes saved</span></div>
<div><b>≈ €120k</b><span>a year of client-service contacts deflected: 40,000 × 50% × €6</span></div>
<div><b>0</b><span>refunds above €500 issued without a person: enforced by the system</span></div></div>
<p class="fine">These are stated assumptions, not results. In a discovery workshop each line is replaced with the brand's own volumes,
and the eval harness supplies the success rate and the model cost per use case. <a href="{REPO_URL}/blob/main/docs/business_case.md">Business case</a></p></div>
</div></section>

<section id="architecture" class="block alt"><div class="block-h"><p class="kicker">02</p><h2>Architecture</h2></div><div class="block-b arch-intro">
<p>A request enters a plain loop on the Claude Messages API. The agent only acts through tools on an MCP server, and every
change passes guardrails enforced by the server and the order system before it lands. Everything it does is an event that the
back office, the Theater and the evals can read.</p>
</div><div class="block-b wide">{diagram(n_scen, n_lang)}
<p><a class="link" href="diagram/">Open the diagram on its own</a></p>
<p class="fine">Python 3.12, the official Anthropic and MCP SDKs, SQLite, pytest. Synthetic data: {c["orders"]} orders, {c["products"]} SKUs,
{c["locations"]} locations, {c["customers"]} customers, generated from a fixed seed.</p></div></section>

<section id="decisions" class="block"><div class="block-h"><p class="kicker">03</p><h2>Design decisions</h2></div><div class="block-b">
<div class="adr">
<div><span class="kicker">ADR-002</span><h3>A manual loop on the Messages API</h3><p>Rather than an agent framework: full control of what is
sent, a natural place to emit events and snapshot the order system before and after each write, and exact token, cache and
cost accounting per call. The Agent SDK and Managed Agents were considered and documented.</p></div>
<div><span class="kicker">ADR-003</span><h3>Guardrails below the tools, not in the prompt</h3><p>A prompt can be bypassed by an
injection or a model error. Customer scope comes from the session, never from a tool argument; the refund threshold is
configuration; “not found” and “not yours” return the same error so nothing leaks.</p></div>
<div><span class="kicker">ADR-003</span><h3>One tool per business action</h3><p>Fourteen narrow tools instead of a generic query
and update. Tool descriptions are the main context the model has about the system, so they are written, versioned and
measured like the prompt.</p></div>
<div><span class="kicker">ADR-004</span><h3>Grade the system of record</h3><p>A run passes when the order system ends in the right
state, not when the answer sounds right. An answer that says “refunded” while the refund is pending fails. Rule violations
are counted apart: one is enough to block a release.</p></div></div>
<p><a class="link" href="{REPO_URL}/tree/main/docs/decisions">All decision records</a></p></div></section>

<section id="evals" class="block alt"><div class="block-h"><p class="kicker">04</p><h2>Evaluation</h2></div><div class="block-b">
<p>{n_scen} scenarios across the three use cases and an adversarial set (prompt injection hidden in order notes, a fake
manager asking for a refund, another customer's order, a system outage), in {n_lang} languages. Each scenario declares the
final state it expects and ships with a reference solution that the test suite replays on every commit, so a broken scenario
is caught before it pollutes a comparison.</p>
{kpi}
<h3>Results</h3>{results_html(rep)}{big_html}
<h3>A second opinion, itself measured</h3>
<p>An LLM judge grades what the database cannot see: accuracy against the tool results, explaining an approval step, tone.</p>
{cal_html}
<h3>How the prompt was improved</h3>
<p>The first run showed where the agent failed and why: answering in French to clients with a French profile who wrote in
English, asking clients to confirm a pair was unworn instead of creating the return, moving a whole order across regions
instead of splitting it, and once naming an internal client tier. Prompt v2 addresses each, and the same suite, run three
times per scenario, measures the change. Cheapest model first: if the small model passes, the larger one is not needed.</p>
<p><a class="link" href="../evals/">Full eval report and scenario catalogue</a></p></div></section>

<section id="limits" class="block"><div class="block-h"><p class="kicker">05</p><h2>What I would tell a client</h2></div><div class="block-b">
<ul class="limits">
<li><b>The data is synthetic.</b> The scenarios are realistic but written by me; the first step with a real brand is to add
its anonymised cases to the suite.</li>
<li><b>Prompt v2 was written after reading v1's failures.</b> Its score can flatter it. The next step is a held-out set of
scenarios that no prompt change has seen.</li>
<li><b>The judge is calibrated on {cal["cases"] if cal else 12} cases.</b> Enough to spot a strict or lenient judge, not to certify it.</li>
<li><b>The site replays recorded runs.</b> Real model calls, recorded once, so the demo costs nothing and never fails on stage.
The live version runs locally with an API key.</li>
<li><b>Some errors remain.</b> The agent still sometimes answers in French to a client with a French profile who
writes in English, and in one scenario ships a whole parcel from the US instead of only the missing pair. Both are listed in
the report, with their likely cause.</li>
<li><b>The order system is a mock.</b> The tool contract is what carries over; the adapters behind it are integration work.</li></ul>
</div></section>

<section id="production" class="block alt"><div class="block-h"><p class="kicker">06</p><h2>The path to production</h2></div><div class="block-b">
<div class="steps4">
<div><span>1</span><h3>Discovery</h3><p>Map each tool to the real OMS endpoints, write the policies down precisely, size the value with the
brand's volumes.</p></div>
<div><span>2</span><h3>Eval first</h3><p>Extend the suite with anonymised real cases and run it against a staging OMS. Target: high pass
rate, zero violations, over several trials.</p></div>
<div><span>3</span><h3>Shadow, then review</h3><p>The agent proposes and people execute; then it acts on low-risk changes with review.
Thresholds unchanged.</p></div>
<div><span>4</span><h3>Widen autonomy</h3><p>Only where the audit sample and the evals support it. Every prompt, tool or model change
goes through the suite first.</p></div></div>
<p>Integration work, indicatively: adapters for the 14 tools in 2–3 weeks, identity and channel wiring in 1–2, staging
fixtures and the eval port in 1–2, then a four-week shadow pilot on one market. Identity from the authenticated session,
idempotent writes keyed on the tool call id, the audit log shipped next to the OMS's own history.
<a class="link" href="{REPO_URL}/blob/main/docs/si_handover.md">IT handover note</a></p></div></section>

<section class="block end"><div class="block-b"><div class="ends">
<a href="../boutique/"><span class="kicker">Try it</span><b>The boutique →</b></a>
<a href="../back-office/"><span class="kicker">Inspect it</span><b>The back office →</b></a>
<a href="{REPO_URL}"><span class="kicker">Read it</span><b>Source on GitHub →</b></a></div></div></section>"""
    return page("How it's built", body, "architecture")


def build_diagram_page() -> str:
    n_scen, n_lang = scenario_stats()
    body = f"""<section class="arch-page"><p class="kicker">Maison Veloce · Order operations agent</p>
<h1>How the agent is built</h1>{diagram(n_scen, n_lang)}
<p class="fine"><a class="link" href="../">Back to How it's built</a> · <a class="link" href="{REPO_URL}">Source on GitHub</a></p></section>"""
    return page("Architecture diagram", body, "architecture", depth=2, cls="arch-solo")


# ---------------------------------------------------------------------------- evals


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


def build_evals(rep: dict[str, Any] | None) -> str:
    latest = REPORTS / "latest.md"
    if latest.exists():
        report, banner = latest.read_text(encoding="utf-8"), ""
    else:
        oracle = REPORTS / "oracle.md"
        report = oracle.read_text(encoding="utf-8") if oracle.exists() else ""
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
    cal = calibration()
    cal_html = ""
    if cal:
        cal_html = (
            f"<h2>LLM judge calibration</h2><p>{esc(cal['judge_model'])} agrees with hand labels on "
            f"{cal['item_agreement']:.0%} of rubric items and {cal['case_agreement']:.0%} of cases ({cal['cases']} cases).</p>"
        )
    n_scen, n_lang = scenario_stats()
    body = f"""<section class="page-hero"><p class="kicker">Eval report</p><h1>Graded on what it does, not what it says.</h1>
<p class="lead">{n_scen} scenarios across the three use cases plus adversarial cases, in {n_lang} languages. A run passes when the
<b>final state of the order system</b> is right, the required tools were used, the answer is in the client's language, and
no rule was broken. <a class="link" href="../architecture/#evals">Methodology</a></p></section>
<section class="block alt"><div class="block-b wide"><div class="report">{banner}{md_to_html(report)}{cal_html}</div>
<details class="report"><summary>Scenario catalogue ({n_scen})</summary><div class=tw><table>
<tr><th>Id</th><th>Channel</th><th>Lang</th><th>Scenario</th><th>Final-state checks</th><th>Forbidden tools</th></tr>
{"".join(scen)}</table></div></details></div></section>"""
    return page("Evals", body, "evals")


# ---------------------------------------------------------------------------- build


def main() -> None:
    if SITE.exists():
        shutil.rmtree(SITE)
    for d in ("assets", "boutique", "back-office", "architecture/diagram", "evals", "demo", "shop"):
        (SITE / d).mkdir(parents=True)
    snap = snapshot()
    rep = parse_report(REPORTS / "latest.md")
    blob = json.dumps(site_data(snap, rep), ensure_ascii=False).replace("</", "<\\/")
    (SITE / "assets" / "data.js").write_text(f"window.MV = {blob};\n", encoding="utf-8")
    for js in ("agent.js", "home.js"):
        shutil.copy(SRC / "assets" / js, SITE / "assets" / js)
    shutil.copy(SRC / "site.css", SITE / "site.css")
    shutil.copytree(IMG, SITE / "img")
    for name, folder in (("boutique", "boutique"), ("backoffice", "back-office")):
        for ext in ("js", "css"):
            shutil.copy(SRC / name / f"{name}.{ext}", SITE / folder / f"{name}.{ext}")
    pages = {
        "index.html": build_home(),
        "boutique/index.html": shell("Boutique", "boutique"),
        "back-office/index.html": shell("Back office", "backoffice"),
        "architecture/index.html": build_architecture(rep, snap),
        "architecture/diagram/index.html": build_diagram_page(),
        "evals/index.html": build_evals(rep),
        "demo/index.html": REDIRECT,
        "shop/index.html": REDIRECT,
    }
    for path, content in pages.items():
        (SITE / path).write_text(content, encoding="utf-8")
    for img in REPORTS.glob("*.png"):
        shutil.copy(img, SITE / "evals" / img.name)
    shutil.copytree(ROOT / "theater", SITE / "theater")
    print(f"site built in {SITE}: {sum(1 for _ in SITE.rglob('*') if _.is_file())} files")


if __name__ == "__main__":
    main()
