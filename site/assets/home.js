// Home page: "the agent at work". Plays a recorded run step by step: the request, the tool calls
// over MCP, what the order system's guardrails allowed or held, and the result. Everything shown
// is derived from the recordings in window.MV.demos (see agent.js); no model is called.
(function () {
  const A = window.MVA, { esc, eur, clip } = A;
  const root = document.getElementById("live");
  if (!root) return;
  const KEYS = ["fulfil", "track", "returns"];
  const LABEL = { fulfil: "Delayed parcel", track: "Where is my order?", returns: "Return and refund" };
  const WHO = { ops: "Operations analyst, back office", customer: "Client, in the boutique chat" };
  const runs = Object.fromEntries(KEYS.map((k) => [k, A.digest(k)]));
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let current = 0, timers = [], started = false;

  // What the order system checked on each write: guardrails live below the tools (ADR-003).
  function guard(s) {
    const r = (s.result && s.result.result) || {};
    switch (s.call.name) {
      case "reroute_fulfilment": return { tone: "ok", text: "Allowed by the order system: the new location has both pairs and nothing has shipped. The reason is written to the audit log." };
      case "cancel_order_line": return { tone: "ok", text: "Allowed: the parcel is not picked yet and the order belongs to the signed-in client. Written to the audit log." };
      case "create_return": return { tone: "ok", text: `Allowed: delivered ${r.days_since_delivery ?? "a few"} days ago, inside the 30-day window, not a personalised piece.` };
      case "issue_refund":
        if (r.status === "pending_approval") return { tone: "hold", text: `Held: above €500 the order system itself puts the ${eur(r.amount_eur)} refund on hold for a supervisor. The agent cannot approve it, whatever it is told.` };
        return { tone: "ok", text: "Allowed: within the amount returned and below the approval threshold." };
      default: return null;
    }
  }

  function items(r) {
    const out = [{ stage: 0, cls: "req", html: `<span class="who">${esc(WHO[r.start.channel])}</span>“${esc(r.request)}”` }];
    for (const s of r.steps) {
      if (s.kind !== "tool") continue;
      const tag = s.tone === "guard" ? "write" : s.tone;
      out.push({ stage: 1, cls: `tool ${tag}`, html: `<code>${esc(s.call.name)}</code><span>${s.title}</span>` });
      const g = s.call.kind === "write" || s.tone === "guard" ? guard(s) : null;
      if (g) out.push({ stage: 2, cls: `guard ${g.tone}`, html: esc(g.text) });
    }
    let first = "";
    for (const ln of r.answer.split("\n").map((x) => x.trim().replace(/\*\*/g, ""))) {
      if (!ln || /^[-*#]/.test(ln)) continue;
      first += (first ? " " : "") + ln;
      if (first.length > 90) break;
    }
    out.push({
      stage: 3, cls: "res",
      html: `<span class="who">Answer sent</span>“${esc(clip(first, 260))}”
        <span class="meta">${r.end.tool_calls} tool calls · ${(r.end.latency_ms / 1000).toFixed(1)} s · $${(r.end.cost_usd || 0).toFixed(3)} · ${esc(A.modelName(r.start.model))}</span>
        <a class="link" href="back-office/#/run/${r.key}">Every step of this run in the back office →</a>`,
    });
    return out;
  }

  function stop() { timers.forEach(clearTimeout); timers = []; }
  function play(i) {
    stop();
    current = i;
    const r = runs[KEYS[i]], list = items(r);
    root.querySelectorAll(".live-tabs button").forEach((b, k) => b.classList.toggle("on", k === i));
    const feed = root.querySelector(".live-feed"), stages = root.querySelectorAll(".live-stages li");
    feed.innerHTML = list.map((x) => `<li class="${x.cls}${reduce ? " in" : ""}" data-stage="${x.stage}">${x.html}</li>`).join("");
    const setStage = (n) => stages.forEach((s, k) => { s.classList.toggle("on", k === n); s.classList.toggle("done", k < n); });
    if (reduce) { setStage(3); return; }
    setStage(0);
    const lis = [...feed.children];
    let t = 300;
    lis.forEach((li) => {
      timers.push(setTimeout(() => { li.classList.add("in"); setStage(+li.dataset.stage); }, t));
      t += li.classList.contains("req") ? 1500 : li.classList.contains("res") ? 0 : 1100;
    });
    timers.push(setTimeout(() => play((current + 1) % KEYS.length), t + 7000));
  }

  root.querySelector(".live-tabs").innerHTML = KEYS.map((k, i) => `<button data-i="${i}"><span>0${i + 1}</span>${LABEL[k]}</button>`).join("");
  root.querySelector(".live-tabs").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) play(+b.dataset.i); });
  const io = new IntersectionObserver((es) => {
    if (es.some((e) => e.isIntersecting) && !started) { started = true; play(0); }
  }, { threshold: 0.25 });
  io.observe(root);
})();
