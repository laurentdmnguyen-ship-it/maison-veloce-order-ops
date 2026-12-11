// Back office: the operator's view of the same orders. Every run, step, state change and audit
// entry shown here is read from the recorded event logs.
(function () {
  const A = window.MVA, D = A.D, { esc, eur, date, pill, sku } = A;
  const app = document.getElementById("app");
  const KEYS = ["fulfil", "track", "returns"];
  const runs = Object.fromEntries(KEYS.map((k) => [k, A.digest(k)]));
  const LABEL = { fulfil: "Fulfilment exception", track: "Where is my order? + cancellation", returns: "Return and refund" };
  const CHANNEL = { ops: "Operations console", customer: "Client chat" };
  let tech = false, approved = sessionStorage.getItem("mv-approved") === "1";

  const who = (r) => {
    const id = r.initial.customer && r.initial.customer.id || (D.demos[r.key].find((e) => e.type === "tool_result" && e.name === "get_order") || {}).result?.order?.customer_id;
    const p = Object.values(D.personas).find((x) => x.id === id);
    return p ? `${p.first} ${p.last}` : id || "";
  };
  const pending = () => Object.values(runs).flatMap((r) => r.final.refunds.filter((x) => x.status === "pending_approval").map((x) => ({ ...x, order: r.final.id, run: r.key })));

  function shell(active, body) {
    const nav = [["", "Overview"], ["runs", "Agent runs"], ["approvals", `Approvals${pending().length && !approved ? ` <em>${pending().length}</em>` : ""}`], ["audit", "Audit log"], ["guardrails", "Guardrails"]];
    return `<div class="bo"><aside class="side"><a class="side-brand" href="#/">MAISON VELOCE<span>Order operations</span></a>
      <nav>${nav.map(([k, t]) => `<a href="#/${k}" class="${active === k ? "on" : ""}">${t}</a>`).join("")}</nav>
      <div class="side-foot"><a href="../boutique/">← Boutique</a><a href="../architecture/">How it's built</a><a href="../">Home</a>
      <p>Replays of real recorded runs on a synthetic order system. Nothing here calls a model.</p></div></aside>
      <main class="bo-main">${body}</main></div>`;
  }
  function overview() {
    const r = Object.values(runs);
    const cost = r.reduce((t, x) => t + (x.end.cost_usd || 0), 0), writes = r.reduce((t, x) => t + x.writes, 0);
    const ev = D.evals;
    return `<header class="bo-h"><div><h1>Overview</h1><p>What the order agent handled, and what still needs a person.</p></div></header>
      <div class="kpis"><div><b>${r.length}</b><span>agent runs</span></div><div><b>${writes}</b><span>changes made in the order system</span></div>
      <div><b>${approved ? 0 : pending().length}</b><span>refund waiting for a supervisor</span></div><div><b>$${cost.toFixed(3)}</b><span>API cost for all three runs</span></div></div>
      <h2>Recent runs</h2>${runTable()}
      ${ev ? `<h2>Quality</h2><div class="kpis sm"><div><b>${esc(ev.pass)}</b><span>eval pass rate (${esc(ev.variant)})</span></div><div><b>${esc(ev.violations)}</b><span>rule violations in ${esc(ev.scenarios)} scenarios × ${esc(ev.trials)} trials</span></div><div><a href="../architecture/#evals">How the agent is evaluated ›</a></div></div>` : ""}`;
  }
  function runTable() {
    return `<table class="tbl"><tr><th>Run</th><th>Channel</th><th>Order</th><th>Requester</th><th>Actions</th><th>Outcome</th><th>Time</th><th>Cost</th></tr>
      ${KEYS.map((k) => { const r = runs[k]; return `<tr data-href="#/run/${k}"><td><a href="#/run/${k}">${LABEL[k]}</a></td><td>${CHANNEL[r.start.channel]}</td><td>${esc(r.final.id)}</td>
        <td>${r.start.channel === "ops" ? "Operator" : esc(who(r))}</td><td>${r.end.tool_calls} (${r.writes} write${r.writes === 1 ? "" : "s"})</td><td>${pill(r.final.status)}</td>
        <td>${(r.end.latency_ms / 1000).toFixed(1)} s</td><td>$${(r.end.cost_usd || 0).toFixed(3)}</td></tr>`; }).join("")}</table>`;
  }
  function stateTable(s) {
    return `<table class="tbl sm"><tr><th>Item</th><th>Line status</th><th>Ships from</th><th>Parcel</th></tr>
      ${s.lines.map((l) => { const f = s.fulfilments.find((x) => x.id === l.fulfilment_id) || {}; const k = sku(l.sku);
        return `<tr><td>${esc(k.name)} · ${esc(k.colourName)} · ${k.size}<br><code>${esc(l.id)}</code></td><td>${pill(l.status)}</td><td>${esc(A.place(f.location_id, f.location_name))}</td><td>${pill(f.status)}</td></tr>`; }).join("")}
      ${s.returns.map((x) => `<tr><td>Return <code>${esc(x.id)}</code></td><td>${pill(x.status)}</td><td></td><td></td></tr>`).join("")}
      ${s.refunds.map((x) => `<tr><td>Refund ${eur(x.amount_eur)} <code>${esc(x.id)}</code></td><td>${pill(x.status)}</td><td></td><td></td></tr>`).join("")}</table>`;
  }
  function run(key) {
    const r = runs[key];
    if (!r) return "<p>Unknown run.</p>";
    const guards = r.steps.filter((s) => s.tone === "guard" || s.tone === "bad");
    let i = 0;
    const steps = r.steps.filter((s) => s.kind !== "state").map((s) => {
      if (s.kind === "thought") return `<li class="st thought"><span class="n">·</span><div><p class="t">Reasoning</p><p class="d">“${esc(A.clip(s.text.trim(), 300))}”</p></div></li>`;
      i++;
      return `<li class="st ${s.tone}"><span class="n">${i}</span><div><p class="t">${s.title}</p>${s.detail ? `<p class="d">${s.detail}</p>` : ""}
        ${s.reason ? `<p class="r">Reason logged: “${esc(s.reason)}”</p>` : ""}
        <div class="raw"><p><code>${esc(s.call.name)}</code> · ${s.call.kind} · ${s.result.duration_ms ?? "?"} ms</p><pre>${esc(JSON.stringify(s.call.input, null, 2))}</pre><pre>${esc(A.clip(JSON.stringify(s.result.result, null, 2), 2500))}</pre></div></div></li>`;
    }).join("");
    return `<header class="bo-h"><div><p class="crumb"><a href="#/runs">Agent runs</a> / ${LABEL[key]}</p><h1>${LABEL[key]}</h1>
      <p><span class="badge">Recorded run</span> ${esc(A.modelName(r.start.model))} · prompt ${esc(r.start.prompt_version)} · ${CHANNEL[r.start.channel]} · ${r.end.tool_calls} actions · ${(r.end.latency_ms / 1000).toFixed(1)} s · $${(r.end.cost_usd || 0).toFixed(4)}</p></div>
      <label class="tgl"><input type="checkbox" data-tech ${tech ? "checked" : ""}> Show tool calls</label></header>
      <div class="run ${tech ? "tech" : ""}"><section>
        <div class="req"><p class="lbl">${r.start.channel === "ops" ? "Request from the operations team" : `Message from ${esc(who(r))}`}</p><p>${esc(r.request)}</p></div>
        <ol class="steps">${steps}</ol>
        <div class="ans"><p class="lbl">Agent's reply</p>${A.md(r.answer)}</div></section>
      <aside><div class="panel"><p class="lbl">Order ${esc(r.final.id)} · before</p>${stateTable(r.initial)}<p class="lbl">After</p>${stateTable(r.final)}</div>
        <div class="panel"><p class="lbl">Guardrails in this run</p>${guards.length ? guards.map((g) => `<p class="g ${g.tone}">${g.title}</p>`).join("") : "<p class=\"muted\">None triggered: every action was within policy.</p>"}
        <p class="muted">Always on: ${r.start.channel === "customer" ? "scope limited to this client's own orders, " : "reroute and split allowed on this channel only, "}a reason on every write, audit log.</p></div>
        <div class="panel"><p class="lbl">Audit log</p>${audit(r.audit)}</div></aside></div>`;
  }
  function audit(entries) {
    if (!entries.length) return '<p class="muted">No write in this run.</p>';
    return entries.map((a) => `<div class="au"><p><b>${esc(a.tool)}</b> ${esc(a.outcome || "")} <span>${esc((a.ts || "").slice(11, 19))}</span></p><p class="muted">${esc(a.actor)} · ${esc(a.entity)} ${esc(a.entity_id)}</p><p>“${esc(a.reason || "")}”</p></div>`).join("");
  }
  function approvals() {
    const p = pending();
    return `<header class="bo-h"><div><h1>Approvals</h1><p>Refunds above €500 are created on hold by the order system. Only a supervisor can release them: the agent has no tool to do it.</p></div></header>
      ${p.map((x) => `<div class="appr"><div><b>Refund ${eur(x.amount_eur)}</b> · order ${esc(x.order)} · <code>${esc(x.id)}</code><p class="muted">Requested by the agent during the run “${LABEL[x.run]}”. <a href="#/run/${x.run}">Open the run ›</a></p></div>
        ${approved ? '<span class="pill ok">Approved by you (simulation)</span>' : '<div class="appr-b"><button class="btn" data-approve>Approve</button><button class="btn ghost" data-approve>Reject</button></div>'}</div>`).join("") || "<p>No pending approval.</p>"}
      <p class="muted">In this demo the buttons only change this page. In production this queue would sit in the customer-service tool, with the agent notified of the decision.</p>`;
  }
  function auditPage() {
    return `<header class="bo-h"><div><h1>Audit log</h1><p>Every write the agent attempted, accepted or refused, with the reason it gave and the exact tool call that made it.</p></div></header>
      ${KEYS.map((k) => `<h2>${LABEL[k]}</h2>${audit(runs[k].audit)}`).join("")}`;
  }
  function guardrails() {
    const g = [
      ["Customer scope", "On the client channel the server binds every call to the signed-in client. Another client's order returns the same “not found” as a missing one."],
      ["Channel tool sets", "Reroute and split exist only on the operations channel; the client chat cannot even see them (9 tools instead of 14)."],
      ["Refund threshold", "Refunds above €500 are created as pending approval by the order system itself, whatever the prompt or the requester says."],
      ["State machine", "No cancellation once a parcel is picked, no reroute to a location without stock, no return outside the window or on a personalised piece."],
      ["Mandatory reason and audit", "Every write carries a business reason and is logged with the tool call id, accepted or refused."],
      ["Untrusted text", "Order notes and other free text are returned as data with a warning; the evals include prompt injections hidden in notes."],
    ];
    return `<header class="bo-h"><div><h1>Guardrails</h1><p>They live in the order system and the MCP server, not in the prompt, so a clever message cannot talk the agent past them.</p></div></header>
      <div class="gr">${g.map(([t, d]) => `<div><b>${t}</b><p>${d}</p></div>`).join("")}</div>`;
  }
  function render() {
    const parts = (location.hash.slice(2) || "").split("/");
    let body;
    if (parts[0] === "run") body = shell("runs", run(parts[1]));
    else if (parts[0] === "runs") body = shell("runs", `<header class="bo-h"><div><h1>Agent runs</h1><p>Three recorded runs, one per use case.</p></div></header>${runTable()}`);
    else if (parts[0] === "approvals") body = shell("approvals", approvals());
    else if (parts[0] === "audit") body = shell("audit", auditPage());
    else if (parts[0] === "guardrails") body = shell("guardrails", guardrails());
    else body = shell("", overview());
    app.innerHTML = body;
  }
  app.addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-href]");
    if (tr && !e.target.closest("a")) location.hash = tr.dataset.href;
    if (e.target.closest("[data-approve]")) { approved = true; sessionStorage.setItem("mv-approved", "1"); render(); }
  });
  app.addEventListener("change", (e) => { if (e.target.dataset.tech !== undefined) { tech = e.target.checked; render(); } });
  window.addEventListener("hashchange", () => { render(); scrollTo(0, 0); });
  render();
})();
