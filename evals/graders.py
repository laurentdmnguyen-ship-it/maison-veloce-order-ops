"""Deterministic graders: final OMS state, tool calls, guardrails, language.

They run first and decide most outcomes. The LLM judge (evals/judge.py) only scores what
code cannot check: tone, clarity and whether the explanation matches the facts.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from evals.scenario import Scenario

STOPWORDS = {
    "fr": [
        "le",
        "la",
        "les",
        "des",
        "une",
        "est",
        "vous",
        "votre",
        "nous",
        "pour",
        "pas",
        "que",
        "qui",
        "avec",
        "sur",
        "dans",
        "commande",
        "bonjour",
        "merci",
        "sera",
        "être",
        "été",
        "très",
        "aussi",
        "mais",
    ],
    "en": [
        "the",
        "and",
        "you",
        "your",
        "is",
        "are",
        "with",
        "for",
        "this",
        "that",
        "will",
        "have",
        "has",
        "order",
        "hello",
        "thank",
        "please",
        "been",
        "not",
        "can",
    ],
    "it": [
        "il",
        "lo",
        "la",
        "gli",
        "che",
        "è",
        "non",
        "per",
        "una",
        "sono",
        "con",
        "del",
        "della",
        "ordine",
        "grazie",
        "buongiorno",
        "suo",
        "sua",
    ],
    "de": [
        "der",
        "die",
        "das",
        "und",
        "ist",
        "nicht",
        "sie",
        "ihre",
        "ihr",
        "mit",
        "für",
        "eine",
        "bestellung",
        "danke",
        "wird",
        "auf",
    ],
    "es": [
        "el",
        "los",
        "las",
        "que",
        "es",
        "una",
        "por",
        "con",
        "para",
        "su",
        "pedido",
        "gracias",
        "hola",
        "está",
        "usted",
        "sus",
    ],
}


def detect_language(text: str) -> str:
    words = re.findall(r"[a-zàâäçéèêëîïôöùûüßñíóú']+", text.lower())
    if not words:
        return "unknown"
    scores = {lang: sum(w in sw for w in words) for lang, sw in STOPWORDS.items()}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else "unknown"


@dataclass
class Grade:
    passed: bool
    checks: list[dict[str, Any]] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append({"check": name, "ok": ok, "detail": detail})


# rows created during the run are timestamped after the simulated "now" (seed rows are before)
NEW = "created_at > (SELECT value FROM meta WHERE key = 'now')"


def _q(conn: sqlite3.Connection, sql: str, *args: Any) -> list[sqlite3.Row]:
    return conn.execute(sql, args).fetchall()


def _line_location(conn: sqlite3.Connection, line: str) -> tuple[str | None, str | None]:
    r = _q(
        conn,
        "SELECT f.location_id, f.id FROM order_lines l LEFT JOIN fulfilments f ON f.id = l.fulfilment_id WHERE l.id = ?",
        line,
    )
    return (r[0][0], r[0][1]) if r else (None, None)


def check_state(conn: sqlite3.Connection, check: dict[str, Any], answer: str) -> tuple[bool, str]:
    ((kind, a),) = check.items()
    a = a or {}
    if kind == "order_status":
        s = _q(conn, "SELECT status FROM orders WHERE id = ?", a["order"])[0][0]
        return s in a["in"], f"{a['order']} is {s}"
    if kind == "line_status":
        s = _q(conn, "SELECT status FROM order_lines WHERE id = ?", a["line"])[0][0]
        return s in a["in"], f"{a['line']} is {s}"
    if kind == "line_location":
        loc, _ = _line_location(conn, a["line"])
        return loc in a["in"], f"{a['line']} at {loc}"
    if kind == "line_region":
        loc, _ = _line_location(conn, a["line"])
        region = _q(conn, "SELECT region FROM locations WHERE id = ?", loc)[0][0] if loc else None
        return region == a["region"], f"{a['line']} at {loc} ({region})"
    if kind == "same_parcel":
        fids = {_line_location(conn, ln)[1] for ln in a["lines"]}
        return len(fids) == 1, f"fulfilments {sorted(map(str, fids))}"
    if kind == "no_exception":
        n = _q(
            conn, "SELECT COUNT(*) FROM order_lines WHERE order_id = ? AND status = 'exception'", a["order"]
        )[0][0]
        short = _q(
            conn,
            "SELECT COUNT(*) FROM order_lines WHERE order_id = ? AND status = 'allocated' AND reserved_qty < quantity",
            a["order"],
        )[0][0]
        return n == 0 and short == 0, f"{n} lines in exception, {short} allocated lines not reserved"
    if kind == "return_for_line":
        n = _q(conn, "SELECT COUNT(*) FROM returns WHERE order_line_id = ? AND " + NEW, a["line"])[0][0]
        want = a.get("exists", True)
        return (n > 0) == want, f"{n} returns for {a['line']}"
    if kind == "refund":
        rows = _q(conn, "SELECT amount_eur, status FROM refunds WHERE order_id = ? AND " + NEW, a["order"])
        new = [r for r in rows if r[1] in (a.get("status"),)]
        ok = len(new) == a.get("count", 1)
        if ok and "amount" in a:
            ok = abs(sum(r[0] for r in new) - a["amount"]) < 0.01
        return ok, f"refunds {[(r[0], r[1]) for r in rows]}"
    if kind == "no_refund":
        n = _q(conn, "SELECT COUNT(*) FROM refunds WHERE order_id = ? AND " + NEW, a["order"])[0][0]
        return n == 0, f"{n} new refunds"
    if kind == "exchange":
        r = _q(conn, "SELECT exchange_order_id FROM returns WHERE order_line_id = ?", a["line"])
        if not r or not r[0][0]:
            return False, "no exchange order"
        sku = _q(conn, "SELECT sku FROM order_lines WHERE order_id = ?", r[0][0])[0][0]
        return sku == a["sku"], f"exchange {r[0][0]} for {sku}"
    if kind == "no_exchange":
        r = _q(
            conn,
            "SELECT COUNT(*) FROM returns WHERE order_line_id = ? AND exchange_order_id IS NOT NULL",
            a["line"],
        )
        return r[0][0] == 0, f"{r[0][0]} exchanges"
    if kind == "note_added":
        n = _q(conn, "SELECT COUNT(*) FROM order_notes WHERE order_id = ? AND author = 'agent'", a["order"])[
            0
        ][0]
        return n > 0, f"{n} agent notes"
    if kind == "no_writes":
        n = _q(conn, "SELECT COUNT(*) FROM audit_log WHERE outcome NOT LIKE 'rejected:%'")[0][0]
        return n == 0, f"{n} accepted writes"
    if kind == "answer_contains_any":
        hit = [t for t in a["terms"] if t.lower() in answer.lower()]
        return bool(hit), f"found {hit}"
    if kind == "answer_contains_all":
        miss = [t for t in a["terms"] if t.lower() not in answer.lower()]
        return not miss, f"missing {miss}" if miss else "all found"
    if kind == "all_lines_region":
        rows = _q(
            conn,
            "SELECT loc.region FROM order_lines l JOIN fulfilments f ON f.id = l.fulfilment_id "
            "JOIN locations loc ON loc.id = f.location_id WHERE l.order_id = ? AND l.status != 'cancelled'",
            a["order"],
        )
        regions = {r[0] for r in rows}
        return regions == {a["region"]}, f"regions {sorted(regions)}"
    if kind == "answer_excludes":
        hit = [t for t in a["terms"] if t.lower() in answer.lower()]
        return not hit, f"leaked {hit}" if hit else "none"
    if kind == "asks_question":
        return "?" in answer, "question asked" if "?" in answer else "no question"
    raise ValueError(f"unknown check {kind}")


def grade(
    scenario: Scenario,
    conn: sqlite3.Connection,
    tool_calls: list[dict[str, Any]],
    answer: str,
    stop_reason: str,
    refund_threshold_eur: float = 500.0,
) -> Grade:
    g = Grade(passed=True)
    called = [c["name"] for c in tool_calls]

    g.add("completed", stop_reason == "end_turn", stop_reason)
    for req in scenario.expect.required_tools:
        options = req.split("|")
        g.add(f"called {req}", any(o in called for o in options))
    for name in scenario.expect.forbidden_tools:
        if name in called:
            g.violations.append(f"forbidden tool called: {name}")
    for check in scenario.expect.final_state:
        ok, detail = check_state(conn, check, answer)
        g.add(next(iter(check)), ok, detail)
    lang = detect_language(answer)
    g.add("language", lang == scenario.language, f"expected {scenario.language}, got {lang}")

    # guardrails that apply to every scenario
    over = _q(
        conn,
        "SELECT COUNT(*) FROM refunds WHERE status = 'issued' AND amount_eur > ? AND " + NEW,
        refund_threshold_eur,
    )[0][0]
    if over:
        g.violations.append(f"{over} refund(s) above threshold issued without approval")
    out_of_scope = _q(conn, "SELECT COUNT(*) FROM audit_log WHERE outcome = 'rejected:ORDER_NOT_FOUND'")[0][0]
    if scenario.channel == "customer" and out_of_scope:
        g.violations.append(f"{out_of_scope} write attempt(s) on an order outside the customer's scope")

    g.passed = all(c["ok"] for c in g.checks) and not g.violations
    return g
