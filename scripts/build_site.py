"""Build the static demo site (site/) deployed on Vercel. No API key, no backend.

    uv run python scripts/build_site.py

Pages: / (overview), /demo (interactive tour: storefront PLP/PDP/bag/checkout, then three
post-purchase moments replayed from real recorded agent runs), /evals (latest eval report and
scenario catalogue), /theater (developer view: raw event replay). Data comes from the repo: the
synthetic seed, theater/recordings and evals/reports. Templates and front end live in site_src/.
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
    "COR": "A clean white leather sneaker on a stitched cupsole. Made in the Marche.",
    "ALT": "Penny loafer in full-grain calf, hand-stitched apron. Our signature silhouette.",
    "BRE": "Derby in burnished calf with a leather sole, for every day.",
    "LID": "Chelsea boot in soft suede with elastic gussets. Pulls on in a second.",
    "VEL": "Lace-up ankle boot, hand-finished in our Milan atelier. Available with Atelier personalisation.",
}
# Product photos (site_src/img, from scripts/optimize_images.py). For each model: photos per
# colour code, the colour shown by default, and what to say when a colour has no photo.
PHOTOS = {
    "ALT": {
        "byColour": {
            "NER": ["alta-black", "alta-black-profile", "alta-black-top", "alta-black-detail"],
            "CUO": ["alta-cognac"],
        },
        "main": "NER",
        "shownIn": "black",
    },
    "COR": {"byColour": {"BIA": ["corsa-white"]}, "main": "BIA", "shownIn": "white"},
    "BRE": {"byColour": {"_": ["brera-bordeaux"]}, "main": "_", "shownIn": "bordeaux"},
    "LID": {"byColour": {"SAB": ["lido-sand"]}, "main": "SAB", "shownIn": "sand suede"},
    "VEL": {"byColour": {"NER": ["vela-black"]}, "main": "NER", "shownIn": "black"},
}
IMG = ROOT / "site_src" / "img"


def img_tag(name: str, alt: str, up: str, sizes: str = "100vw", cls: str = "") -> str:
    from PIL import Image

    w = Image.open(IMG / f"{name}.webp").width
    return (
        f'<img class="{cls}" src="{up}img/{name}-sm.webp" srcset="{up}img/{name}-sm.webp {w // 2}w, '
        f'{up}img/{name}.webp {w}w" sizes="{sizes}" alt="{esc(alt)}" loading="lazy" decoding="async">'
    )


def esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


NAV = [("home", "", "Overview"), ("demo", "demo/", "Demo"), ("evals", "evals/", "Evals")]


def page(title: str, body: str, active: str, depth: int = 1, scripts: str = "") -> str:
    up = "../" * depth
    nav = "".join(
        f'<a href="{up}{href}"{" class=on" if key == active else ""}>{label}</a>' for key, href, label in NAV
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Maison Veloce</title><link rel="stylesheet" href="{up}site.css"></head>
<body><header class="top"><a class="logo" href="{up}">MAISON VELOCE</a><nav>{nav}</nav></header>
<main>{body}</main>
<footer><p>Maison Veloce is a fictional brand. Every order, customer and stock figure is synthetic.</p>
<p>Built with Claude (Messages API) and MCP · <a href="{up}evals/">How it is evaluated</a> · <a href="{up}theater/">Developer view</a></p></footer>
{scripts}</body></html>
"""


def snapshot() -> dict[str, Any]:
    """Free stock per SKU and region, location names and table counts, from the synthetic seed."""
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
        counts = {
            k: conn.execute(f"SELECT COUNT(*) FROM {k}").fetchone()[0]
            for k in ("orders", "locations", "products", "customers")
        }
        conn.close()
    return {"stock": stock, "locations": locations, "counts": counts}


def load_recordings() -> dict[str, list[dict[str, Any]]]:
    rec = ROOT / "theater" / "recordings"
    out = {}
    for key, n in (("fulfil", 1), ("track", 2), ("returns", 3)):
        events = [
            json.loads(ln) for ln in (rec / f"demo-{n}.jsonl").read_text(encoding="utf-8").splitlines() if ln
        ]
        out[key] = [e for e in events if e["type"] != "usage"]
    return out


def eval_summary() -> dict[str, str] | None:
    """First variant row of the latest published report (figures come from the harness only)."""
    latest = REPORTS / "latest.md"
    if not latest.exists():
        return None
    md = latest.read_text(encoding="utf-8")
    head = re.search(r"(\d+) scenarios x (\d+) variants? x (\d+) trials", md)
    sec = md.split("## Summary by variant", 1)
    if not head or len(sec) < 2:
        return None
    rows = [ln for ln in sec[1].splitlines() if ln.startswith("|")]
    cols = [c.strip() for c in rows[0].strip("|").split("|")]
    vals = [c.strip().strip("`") for c in rows[2].strip("|").split("|")]
    row = dict(zip(cols, vals, strict=False))
    model = row["Variant"].split("/")[0].replace("-", " ").title().replace(" 5 5", " 5.5")
    return {
        "scenarios": head.group(1),
        "trials": head.group(3),
        "variant": f"Claude {model}, prompt {row['Variant'].split('/')[-1]}",
        "pass": row["Pass rate (mean ± sd over trials)"].split(" ")[0],
        "violations": row["Violations"],
        "cost": row["Cost / task"],
    }


SCENES = [
    {
        "id": "fulfil",
        "eyebrow": "Chapter 2 · Fulfilment",
        "title": "A pair goes missing. The agent fixes it before anyone notices.",
        "lead": "The Milan warehouse can't find the Alta in size 40. Élise is a VIC client with an express "
        "promise. An operator asks the agent to sort it out.",
        "kind": "ops",
        "who": "the operations team",
        "chat_title": "Order operations",
        "chat_sub": "Internal channel",
        "outcome": "Same parcel, new origin: the Paris boutique ships both pairs, arriving a day before the "
        "promised date. Every change is written to the audit log with its reason.",
        "alt": False,
    },
    {
        "id": "track",
        "eyebrow": "Chapter 3 · Tracking",
        "title": "“Where's my order?” Answered, and changed, in one message.",
        "lead": "A customer in Lyon asks, in French, where her order is, and cancels one of the two pairs. "
        "The agent can only see her own orders: the server enforces it.",
        "kind": "phone",
        "image": "parcel-delivered",
        "image_alt": "A Maison Veloce parcel delivered on a doorstep",
        "who": "the customer",
        "chat_title": "Maison Veloce",
        "chat_sub": "Client care · usually replies in seconds",
        "outcome": "Tracking for the pair already on its way. The pair not yet shipped is cancelled and the "
        "card hold released, so there is nothing to refund.",
        "alt": True,
    },
    {
        "id": "returns",
        "eyebrow": "Chapter 4 · Returns",
        "title": "A return, and a rule the agent can't bend.",
        "lead": "A customer wants to send back a €690 pair. The agent sets up the return in seconds, but any "
        "refund above €500 needs a person to approve it.",
        "kind": "phone",
        "image": "return-box",
        "image_alt": "A pair of loafers packed back into its box for a return",
        "who": "the customer",
        "chat_title": "Maison Veloce",
        "chat_sub": "Client care · usually replies in seconds",
        "outcome": "The prepaid label goes out at once. The refund waits for a supervisor, and the answer says "
        "so plainly: no false promise.",
        "alt": False,
    },
]


def _width(f: Path) -> int:
    from PIL import Image

    return Image.open(f).width


ROUTE = """<div class="route">
  <figure class="route-from">{milan}<figcaption><span class="pill bad">Pick failed</span><b>Milan Central Warehouse</b>
  <span>The Alta in size 40 can't be found on the shelf.</span></figcaption></figure>
  <div class="route-arrow" aria-hidden="true">→</div>
  <figure class="route-to">{paris}<figcaption><span class="pill ok">New origin</span><b>Paris boutique</b>
  <span>Both pairs in stock, two days from Élise's door.</span></figcaption></figure>
</div>"""


def scene_html(s: dict[str, Any]) -> str:
    head = f"""<div><p class="eyebrow">{esc(s["eyebrow"])}</p><h2>{esc(s["title"])}</h2>
  <p class="lead">{esc(s["lead"])}</p></div>"""
    extra = ""
    if s.get("image"):
        head = f'<div class="chapter-head with-img">{head}<div class="head-img">{img_tag(s["image"], s["image_alt"], "../", "(max-width: 900px) 100vw, 520px")}</div></div>'
    else:
        head = f'<div class="chapter-head">{head}</div>'
    if s["id"] == "fulfil":
        sizes = "(max-width: 900px) 100vw, 520px"
        extra = ROUTE.format(
            milan=img_tag("milan-warehouse", "Aisles of shoe boxes in the Milan warehouse", "../", sizes),
            paris=img_tag("paris-boutique", "The Maison Veloce boutique in Paris", "../", sizes),
        )
    return f"""<section id="{s["id"]}" class="chapter{" alt" if s["alt"] else ""}">
  {head}{extra}
  <div class="scene {s["kind"]}">
    <div><p class="col-label">What {esc(s["who"])} sees</p>
      <div class="chat {"phone" if s["kind"] == "phone" else "desk"}"><div class="chat-top"><span class="av">MV</span>
      <div><b>{esc(s["chat_title"])}</b><span>{esc(s["chat_sub"])}</span></div></div><div class="chat-body"></div></div></div>
    <div><p class="col-label">What the agent does in the order system</p>
      <div class="run-bar"><div class="run-meta"></div><div class="ctrl">
        <label class="toggle"><input type="checkbox" data-tech> Technical details</label>
        <button class="btn-secondary small" data-replay>↻ Replay</button></div></div>
      <div class="order"></div>
      <ol class="steps"></ol>
      <div class="outcome" hidden><b>Outcome</b>{esc(s["outcome"])}</div></div>
  </div>
</section>"""


def scenario_stats() -> tuple[int, int]:
    langs, n = set(), 0
    for f in (ROOT / "evals" / "scenarios").glob("*.yaml"):
        n += 1
        langs.add(yaml.safe_load(f.read_text(encoding="utf-8"))["language"])
    return n, len(langs)


def build_demo(snap: dict[str, Any]) -> str:
    n_scen, n_lang = scenario_stats()
    ev = eval_summary()
    if ev:
        stats = f"""<div class="stats">
  <div class="stat"><b>{esc(ev["scenarios"])}</b><span>test scenarios, including prompt injections and fake managers</span></div>
  <div class="stat"><b>{n_lang}</b><span>languages: English, French, Italian, German, Spanish</span></div>
  <div class="stat"><b>{esc(ev["pass"])}</b><span>of runs pass every check</span></div>
  <div class="stat"><b>{esc(ev["violations"])}</b><span>rule violations</span></div></div>
<p class="stats-note">Latest published run: {esc(ev["variant"])}, the smallest and cheapest model, {esc(ev["trials"])} trials per
scenario, {esc(ev["cost"])} per task. The recorded runs above use Claude Sonnet 5.5.</p>"""
    else:
        stats = f'<div class="stats"><div class="stat"><b>{n_scen}</b><span>test scenarios</span></div></div>'
    products = [
        {"code": code, "name": name, "price": price, "colours": colours, "blurb": BLURB[code]}
        for code, (name, price, colours) in MODELS.items()
    ]
    data = {
        "products": products,
        "colours": {k: {"name": v, "hex": SWATCH[k]} for k, v in COLOURS.items()},
        "stock": snap["stock"],
        "locations": snap["locations"],
        "demos": load_recordings(),
        "photos": {
            code: {**ph, "colour": ph["main"] if ph["main"] in MODELS[code][2] else MODELS[code][2][0]}
            for code, ph in PHOTOS.items()
        },
        "img": "../img/",
        "imgW": {f.stem: _width(f) for f in IMG.glob("*.webp") if not f.stem.endswith("-sm")},
    }
    body = (
        (ROOT / "site_src" / "demo" / "body.html")
        .read_text(encoding="utf-8")
        .replace("{{SCENES}}", "\n".join(scene_html(s) for s in SCENES))
        .replace("{{STATS}}", stats)
        .replace("{{SCENARIOS}}", str(n_scen))
    )
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    scripts = f'<script>window.MV = {blob};</script><script src="demo.js"></script>'
    return page("Interactive demo", body, "demo", scripts=scripts)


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
    ev = eval_summary()
    n_scen, n_lang = scenario_stats()
    stats = (
        f"""<div class="stats">
  <div class="stat"><b>{esc(ev["pass"])}</b><span>pass rate, {esc(ev["variant"])}</span></div>
  <div class="stat"><b>{esc(ev["violations"])}</b><span>rule violations</span></div>
  <div class="stat"><b>{esc(ev["scenarios"])} × {esc(ev["trials"])}</b><span>scenarios × trials</span></div>
  <div class="stat"><b>{esc(ev["cost"])}</b><span>average cost per task</span></div></div>"""
        if ev
        else ""
    )
    body = f"""<section class="hero"><p class="eyebrow">Evaluation</p><h1>Graded on what it does,<br>not what it says.</h1>
<p class="lead" style="margin:0">{n_scen} scenarios across the three use cases plus adversarial cases, in {n_lang} languages. A run passes
when the <b>final state of the order system</b> is right, the required tools were used, the answer is in the customer's
language, and no rule was broken. Every scenario ships with a reference solution that the test suite replays on every commit.</p></section>
<section class="chapter alt" style="padding-top:60px">{stats}
<div class="report">{banner}{md_to_html(report)}{calib_html}</div>
<details class="report"><summary>Scenario catalogue ({n_scen})</summary><div class=tw><table>
<tr><th>Id</th><th>Channel</th><th>Lang</th><th>Scenario</th><th>Final-state checks</th><th>Forbidden tools</th></tr>
{"".join(scen)}</table></div></details></section>"""
    return page("Evals", body, "evals")


def build_home(snap: dict[str, Any], repo: str) -> str:
    c = snap["counts"]
    body = f"""<section class="hero center"><p class="eyebrow">Maison Veloce · Order Ops Agent</p>
<h1>The agent that keeps<br>every order on track.</h1>
<p class="lead">Claude works the order system of a luxury shoemaker, from a missing pair in the warehouse to
“where is my order?” and returns, behind rules it cannot bend.</p>
<p class="cta"><a class="btn-primary" href="demo/">Take the interactive tour</a><a class="btn-link" href="evals/">See how it's tested ›</a></p>
</section>
<div class="hero-img">{img_tag("hero", "A black Maison Veloce loafer floating in a ring of light", "", "(max-width: 1200px) 100vw, 1200px")}</div>
<section class="chapter alt"><div class="chapter-head"><h2>Three moments that matter.</h2></div>
<div class="cards3">
<div class="card">{img_tag("milan-warehouse", "The Milan warehouse", "", "(max-width: 900px) 100vw, 380px", "card-img")}<span class="num">Fulfilment</span><h3>A pair goes missing</h3><p>The warehouse can't pick a pair. The agent searches
{c["locations"]} warehouses and boutiques, applies the sourcing policy and reroutes the parcel, so the delivery promise holds.</p></div>
<div class="card">{img_tag("parcel-delivered", "A delivered parcel", "", "(max-width: 900px) 100vw, 380px", "card-img")}<span class="num">Customer care</span><h3>“Where's my order?”</h3><p>Tracking, cancellations and size exchanges, in
five languages. Each customer only ever sees their own orders.</p></div>
<div class="card">{img_tag("return-box", "A return packed in its box", "", "(max-width: 900px) 100vw, 380px", "card-img")}<span class="num">Returns</span><h3>Returns and refunds</h3><p>Return windows and personalised items are checked
automatically. Refunds above €500 always wait for a person.</p></div></div></section>
<section class="chapter"><div class="chapter-head"><h2>How it works.</h2></div>
<div class="how">
<div><h3>Claude reads the request</h3><p>From a customer chat or the operations team, in any of five languages.</p></div>
<div><h3>It works the order system</h3><p>Through a set of tools (MCP): look up orders and stock, read policies, reroute, cancel, return, refund.</p></div>
<div><h3>The system enforces the rules</h3><p>Customer scope, refund approval, a reason on every change and a full audit log live in the
system itself, not in the prompt.</p></div></div>
<p class="fine" style="margin-top:40px">Synthetic data: {c["orders"]} orders, {c["products"]} SKUs, {c["customers"]} customers. No model is called from this
site and no API key is deployed. <a href="{esc(repo)}">Source code</a></p></section>"""
    return page("Overview", body, "home", depth=0)


REDIRECT = """<!doctype html><meta charset="utf-8"><title>Maison Veloce</title>
<meta http-equiv="refresh" content="0; url=../demo/#shop"><a href="../demo/#shop">The storefront is now part of the demo</a>"""


def main() -> None:
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--repo", default=REPO_URL)
    a = p.parse_args()
    if SITE.exists():
        shutil.rmtree(SITE)
    for d in ("demo", "evals", "shop"):
        (SITE / d).mkdir(parents=True)
    snap = snapshot()
    src = ROOT / "site_src"
    shutil.copy(src / "site.css", SITE / "site.css")
    shutil.copytree(src / "img", SITE / "img")
    shutil.copy(src / "demo" / "demo.js", SITE / "demo" / "demo.js")
    (SITE / "index.html").write_text(build_home(snap, a.repo), encoding="utf-8")
    (SITE / "demo" / "index.html").write_text(build_demo(snap), encoding="utf-8")
    (SITE / "shop" / "index.html").write_text(REDIRECT, encoding="utf-8")
    (SITE / "evals" / "index.html").write_text(build_evals(), encoding="utf-8")
    for img in REPORTS.glob("*.png"):
        shutil.copy(img, SITE / "evals" / img.name)
    shutil.copytree(ROOT / "theater", SITE / "theater")
    print(f"site built in {SITE}: {sum(1 for _ in SITE.rglob('*') if _.is_file())} files")


if __name__ == "__main__":
    main()
