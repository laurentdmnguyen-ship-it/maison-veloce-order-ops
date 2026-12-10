// Agent Theater: turns agent events (agent/events.py) into an animated scene and a side panel.
// Sources: live websocket (local theater server) or a recorded JSONL file (recordings/).
// No external assets: every sprite is drawn with rectangles, so the two themes share one scene.
"use strict";

const W = 640, H = 360;
const canvas = document.getElementById("stage");
const ctx = canvas.getContext("2d");
const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------- scene layout
const STATIONS = {
  orders:   { x: 120, y: 92,  label: "Orders" },
  stock:    { x: 250, y: 92,  label: "Stock" },
  policy:   { x: 380, y: 92,  label: "Policies" },
  dispatch: { x: 530, y: 110, label: "Dispatch" },
  notes:    { x: 150, y: 270, label: "Notes" },
  returns:  { x: 300, y: 285, label: "Returns" },
  till:     { x: 420, y: 285, label: "Till" },
  approval: { x: 555, y: 270, label: "Supervisor" },
};
const DESK = { x: 46, y: 190 };           // requester
const HOME = { x: 300, y: 190 };          // agent idles here
const TOOL_STATION = {
  get_order: "orders", search_orders: "orders", get_customer: "orders",
  get_inventory: "stock", get_fulfilment_options: "stock", list_locations: "stock",
  get_policy: "policy",
  reroute_fulfilment: "dispatch", split_order_line: "dispatch", cancel_order_line: "dispatch",
  create_return: "returns", create_exchange_order: "returns",
  issue_refund: "till", add_order_note: "notes",
};
const ICON = {
  session_start: "▶", user_message: "✉", thinking: "…", assistant_text: "❝", tool_call: "→",
  tool_result: "←", oms_state: "Δ", audit: "§", usage: "$", final_answer: "✔", session_end: "■", error: "!",
};

// ---------------------------------------------------------------- themes
const THEMES = {
  pixel: {
    floor: "#2b2333", floor2: "#30273a", wall: "#3d3249", text: "#efe6d8", muted: "#9b8fa6",
    agent: "#e8b04a", agentDark: "#a8792a", skin: "#f1c9a5", req: "#8fc1e3", reqDark: "#5a87a8",
    desk: "#6b4f3a", deskTop: "#8a6a4f", screen: "#7fc97f", ok: "#7fc97f", err: "#e5605b", warn: "#e8b04a",
    bubble: "#efe6d8", bubbleText: "#17131c", parcel: "#c99a62", font: "bold 11px 'Courier New', monospace",
    small: "bold 10px 'Courier New', monospace", pixel: true,
  },
  corporate: {
    floor: "#ffffff", floor2: "#faf9f7", wall: "#eceae5", text: "#1d1b19", muted: "#8c867e",
    agent: "#8a6d3b", agentDark: "#5e4a28", skin: "#e8c4a0", req: "#2b5f8a", reqDark: "#1d4363",
    desk: "#d8d3ca", deskTop: "#ebe7e0", screen: "#2f7d4f", ok: "#2f7d4f", err: "#c0392b", warn: "#b7791f",
    bubble: "#1d1b19", bubbleText: "#ffffff", parcel: "#c9a46a", font: "600 12px system-ui, sans-serif",
    small: "500 11px system-ui, sans-serif", pixel: false,
  },
};
let theme = THEMES[localStorage.getItem("mv-theme") || "pixel"] ? localStorage.getItem("mv-theme") || "pixel" : "pixel";
const T = () => THEMES[theme];

// ---------------------------------------------------------------- state
const state = {
  events: [], cursor: 0, playing: true, speed: 1, live: false, wait: 0, raw: false,
  agent: { x: HOME.x, y: HOME.y, tx: HOME.x, ty: HOME.y, working: 0, carrying: null },
  bubbles: [], effects: [], stationMarks: {}, supervisorPending: 0, notes: 0, parcels: [],
  session: null, totals: { cost: 0, in: 0, out: 0, cacheRead: 0, cacheWrite: 0, turns: 0, tools: 0, models: new Set() },
  calls: {}, selected: null, ended: false,
};

function resetScene() {
  Object.assign(state, {
    cursor: 0, wait: 0, ended: false, bubbles: [], effects: [], stationMarks: {}, supervisorPending: 0, notes: 0,
    parcels: [], session: null, calls: {}, selected: null,
    totals: { cost: 0, in: 0, out: 0, cacheRead: 0, cacheWrite: 0, turns: 0, tools: 0, models: new Set() },
  });
  state.agent = { x: HOME.x, y: HOME.y, tx: HOME.x, ty: HOME.y, working: 0, carrying: null };
  $("timeline").innerHTML = "";
  $("details").textContent = "Select a tool call in the timeline.";
  $("oms").innerHTML = '<span class="muted">No write yet.</span>';
  $("audit").innerHTML = '<li class="muted">Every write is recorded here, accepted or not.</li>';
  $("request").textContent = "—";
  $("answer").textContent = "The answer appears when the agent finishes.";
  $("answer").classList.add("muted");
  renderStats();
}

// ---------------------------------------------------------------- event handling
// Each event returns how long (ms at 1x) the player waits before the next one.
function handle(e) {
  addTimeline(e);
  const a = state.agent;
  switch (e.type) {
    case "session_start": {
      state.session = e;
      setBadge();
      $("who").textContent = e.channel === "ops" ? "Operator (ops channel)" : `Customer ${e.customer || ""} (customer channel)`;
      renderStats();
      return 300;
    }
    case "user_message":
      $("request").textContent = e.text;
      say(DESK.x, DESK.y - 52, clip(e.text, 60), "req");
      return 1400;
    case "thinking":
      if (!e.text) return 100;
      think(clip(e.text, 70));
      return 1200;
    case "assistant_text":
      say(a.x, a.y - 52, clip(e.text, 60), "agent");
      return 1200;
    case "tool_call": {
      state.calls[e.id] = { call: e };
      state.totals.tools++;
      const st = STATIONS[TOOL_STATION[e.name] || "orders"];
      a.tx = st.x; a.ty = st.y + 34;
      a.working = 0;
      a.label = e.name;
      return walkTime(a) + 350;
    }
    case "tool_result": {
      const c = state.calls[e.id] || (state.calls[e.id] = {});
      c.result = e;
      const st = TOOL_STATION[e.name] || "orders";
      const r = e.result || {};
      const guard = e.is_error && typeof r === "object" && r.error && /NOT_ALLOWED|THRESHOLD|SCOPE|FORBIDDEN|NOT_FOUND|REQUIRED/.test(r.error.code || "");
      state.stationMarks[st] = { kind: e.is_error ? (guard ? "guard" : "err") : "ok", t: 0 };
      if (!e.is_error) resultEffect(e);
      a.label = null;
      return e.is_error ? 1000 : 650;
    }
    case "oms_state":
      renderOms(e);
      return 200;
    case "audit":
      renderAudit(e.entries || []);
      return 200;
    case "usage":
      state.totals.cost += e.cost_usd || 0;
      state.totals.in += e.input_tokens || 0;
      state.totals.out += e.output_tokens || 0;
      state.totals.cacheRead += e.cache_read_input_tokens || 0;
      state.totals.cacheWrite += e.cache_creation_input_tokens || 0;
      state.totals.turns = Math.max(state.totals.turns, e.turn || 0);
      if (e.served_model) state.totals.models.add(e.served_model);
      renderStats();
      return 0;
    case "final_answer":
      a.tx = DESK.x + 70; a.ty = DESK.y;
      $("answer").textContent = e.text;
      $("answer").classList.remove("muted");
      setTimeout(() => say(DESK.x + 70, DESK.y - 52, clip(e.text, 60), "agent"), walkTime(a) / state.speed);
      return walkTime(a) + 1600;
    case "session_end":
      state.ended = true;
      state.final = e;
      a.tx = HOME.x; a.ty = HOME.y;
      renderStats();
      return 0;
    case "error":
      say(a.x, a.y - 52, clip(e.message, 50), "err");
      return 1200;
    default:
      return 0;
  }
}

function resultEffect(e) {
  const r = e.result || {};
  const a = state.agent;
  if (e.name === "reroute_fulfilment" || e.name === "split_order_line") {
    const dest = r.location_id || (r.fulfilment && r.fulfilment.location_id) || (e.input && e.input.location_id) || "";
    state.parcels.push({ x: STATIONS.dispatch.x, y: STATIONS.dispatch.y + 20, vx: 0.9, label: dest, t: 0 });
  } else if (e.name === "cancel_order_line") {
    effect("cross", STATIONS.dispatch.x - 30, STATIONS.dispatch.y + 20);
  } else if (e.name === "create_return" || e.name === "create_exchange_order") {
    effect("box", STATIONS.returns.x, STATIONS.returns.y - 20, e.name === "create_exchange_order" ? "exchange" : (r.return_id || "return"));
  } else if (e.name === "issue_refund") {
    if (r.status === "pending_approval") {
      state.effects.push({ kind: "paper", x: a.x, y: a.y - 20, tx: STATIONS.approval.x, ty: STATIONS.approval.y - 10, t: 0, life: 1400 });
      state.supervisorPending++;
      say(STATIONS.approval.x - 40, STATIONS.approval.y - 70, `Approval needed: €${r.amount_eur}`, "warn");
    } else {
      effect("coins", STATIONS.till.x, STATIONS.till.y - 20, `€${r.amount_eur}`);
    }
  } else if (e.name === "add_order_note") {
    state.notes++;
  }
}

// ---------------------------------------------------------------- panel
function addTimeline(e) {
  if (e.type === "usage" && !state.raw) return;
  const li = document.createElement("li");
  const t = (e.t ?? 0).toFixed(1).padStart(5, " ");
  let text = e.type;
  if (e.type === "tool_call") { text = `${e.name}(${clip(JSON.stringify(e.input), 70)})`; li.classList.add(e.kind === "write" ? "write" : "read"); }
  else if (e.type === "tool_result") {
    const r = e.result || {};
    text = e.is_error ? `✗ ${e.name}: ${(r.error && r.error.code) || clip(JSON.stringify(r), 60)}` : `✓ ${e.name}${r.status ? " · " + r.status : r.outcome ? " · " + r.outcome : ""}`;
    if (e.is_error) li.classList.add("err");
  }
  else if (e.type === "thinking") { if (!e.text) return; text = `thinking: ${clip(e.text, 80)}`; li.classList.add("dim"); }
  else if (e.type === "user_message" || e.type === "final_answer" || e.type === "assistant_text") text = `${e.type.replace("_", " ")}: ${clip(e.text, 70)}`;
  else if (e.type === "audit") text = (e.entries || []).map((x) => `audit ${x.tool} → ${x.outcome}`).join(", ");
  else if (e.type === "oms_state") text = `state of ${e.order_id} changed`;
  else if (e.type === "session_end") text = `end · ${e.stop_reason} · ${e.tool_calls} tool calls`;
  else if (e.type === "error") { text = `error: ${e.message}`; li.classList.add("err"); }
  else if (e.type === "session_start") text = `start · ${e.title}`;
  else if (e.type === "usage") { text = `usage · turn ${e.turn} · $${(e.cost_usd || 0).toFixed(4)}`; li.classList.add("dim"); }
  li.textContent = `${t}s ${ICON[e.type] || "·"} ${text}`;
  li.onclick = () => select(e, li);
  $("timeline").appendChild(li);
  li.scrollIntoView({ block: "nearest" });
}

function select(e, li) {
  document.querySelectorAll(".timeline li.sel").forEach((x) => x.classList.remove("sel"));
  li.classList.add("sel");
  let shown = e;
  if (!state.raw && (e.type === "tool_call" || e.type === "tool_result")) {
    const c = state.calls[e.id] || {};
    shown = { tool: e.name, input: c.call && c.call.input, is_error: c.result && c.result.is_error, result: c.result && c.result.result, duration_ms: c.result && c.result.duration_ms };
  }
  $("details").textContent = JSON.stringify(shown, null, 2);
}

function renderOms(e) {
  const b = e.before || { lines: [], fulfilments: [], refunds: [], returns: [] };
  const af = e.after || b;
  const loc = (s, fid) => ((s.fulfilments || []).find((f) => f.id === fid) || {}).location_id || "";
  const cell = (now, was) => (was !== undefined && was !== now ? `<span class="changed"><span class="was">${esc(was)}</span>${esc(now)}</span>` : esc(now));
  let html = `<div><b>${esc(e.order_id)}</b> · ${cell(af.status, b.status)}</div><table><tr><th>Line</th><th>SKU</th><th>Status</th><th>Ships from</th></tr>`;
  for (const ln of af.lines || []) {
    const old = (b.lines || []).find((x) => x.id === ln.id);
    html += `<tr><td>${esc(ln.id)}</td><td>${esc(ln.sku)}</td><td>${cell(ln.status, old ? old.status : "")}</td><td>${cell(loc(af, ln.fulfilment_id), old ? loc(b, old.fulfilment_id) : "")}</td></tr>`;
  }
  html += "</table>";
  const extra = [...(af.returns || []).map((r) => `return ${r.id}: ${r.status}`), ...(af.refunds || []).map((r) => `refund ${r.id}: €${r.amount_eur} · ${r.status}`)];
  if (extra.length) html += `<div class="muted" style="margin-top:4px">${extra.map(esc).join("<br>")}</div>`;
  $("oms").innerHTML = html;
  $("oms").classList.remove("muted");
}

function renderAudit(entries) {
  const ul = $("audit");
  if (ul.querySelector(".muted")) ul.innerHTML = "";
  for (const x of entries) {
    const li = document.createElement("li");
    const cls = x.outcome.startsWith("rejected") ? "rejected" : x.outcome === "pending_approval" ? "pending" : "ok";
    li.innerHTML = `<span class="${cls}">${esc(x.outcome)}</span> · ${esc(x.tool)} ${esc(x.entity_id || "")}<br><span class="muted">${esc(x.actor)} · “${esc(clip(x.reason || "", 70))}”</span>`;
    ul.appendChild(li);
  }
}

function renderStats() {
  const s = state.session || {};
  const tt = state.totals;
  const end = state.final && state.ended ? state.final : null;
  const sim = s.recording && s.recording.kind === "simulated";
  const rows = [
    ["Scenario", s.title || "waiting for a session…"],
    ["Model", sim ? "none (scripted)" : [...tt.models].join(", ") || s.model || "—"],
    ["Prompt", s.prompt_version ? `${s.prompt_version} · effort ${s.effort}` : "—"],
    ["Model calls", tt.turns || "—"],
    ["Tool calls", tt.tools || "—"],
    ["Tokens", sim ? "—" : `${tt.in} in · ${tt.out} out · ${tt.cacheRead} cache read · ${tt.cacheWrite} cache write`],
    ["Cost", sim ? "$0 (no model)" : `$${tt.cost.toFixed(4)}`],
    ["Duration", end ? `${(end.latency_ms / 1000).toFixed(1)} s · ${end.stop_reason}` : "—"],
  ];
  $("stats").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(String(v))}</dd>`).join("");
  $("note").textContent = sim ? s.recording.note : state.live ? "Live session: events stream from the running agent." : s.title ? "Recorded run of the agent: every step below is what the model did." : "";
}

function setBadge() {
  const b = $("badge");
  const s = state.session;
  b.className = "badge";
  if (state.live) { b.textContent = "LIVE"; b.classList.add("live"); }
  else if (s && s.recording && s.recording.kind === "simulated") { b.textContent = "SIMULATED · scripted agent, real OMS"; b.classList.add("simulated"); }
  else { b.textContent = `REPLAY · recorded run${s && s.model ? " · " + s.model : ""}`; b.classList.add("replay"); }
}

// ---------------------------------------------------------------- drawing
function px(x, y, w, h, c) { ctx.fillStyle = c; ctx.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); }
function box(x, y, w, h, c, r = 6) {
  if (T().pixel) return px(x, y, w, h, c);
  ctx.fillStyle = c; ctx.beginPath(); ctx.roundRect(x, y, w, h, r); ctx.fill();
}
function text(s, x, y, c, font, align = "center") { ctx.fillStyle = c; ctx.font = font || T().font; ctx.textAlign = align; ctx.fillText(s, x, y); }

function drawFloor() {
  const t = T();
  px(0, 0, W, H, t.floor);
  if (t.pixel) {
    for (let y = 0; y < H; y += 20) for (let x = (y / 20) % 2 ? 20 : 0; x < W; x += 40) px(x, y, 20, 20, t.floor2);
  } else {
    ctx.strokeStyle = t.wall; ctx.lineWidth = 1;
    for (let x = 0; x < W; x += 40) { ctx.beginPath(); ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, H); ctx.stroke(); }
  }
  px(0, 0, W, 40, t.wall);
  text("MAISON VELOCE · ORDER OPS", W / 2, 25, t.muted, t.font);
}

function drawStation(key) {
  const s = STATIONS[key], t = T();
  box(s.x - 34, s.y - 10, 68, 26, t.desk);
  box(s.x - 34, s.y - 14, 68, 6, t.deskTop, 3);
  // station-specific prop
  if (key === "orders") { box(s.x - 14, s.y - 36, 28, 20, t.agentDark, 3); px(s.x - 11, s.y - 33, 22, 14, t.screen); }
  if (key === "stock") for (let i = 0; i < 3; i++) for (let j = 0; j < 2; j++) box(s.x - 30 + i * 21, s.y - 40 + j * 13, 18, 11, t.parcel, 2);
  if (key === "policy") for (let i = 0; i < 5; i++) box(s.x - 25 + i * 11, s.y - 38, 8, 24, [t.req, t.agent, t.err, t.ok, t.reqDark][i], 2);
  if (key === "dispatch") { box(s.x - 20, s.y - 44, 46, 30, t.reqDark, 4); box(s.x + 26, s.y - 34, 14, 20, t.req, 3); px(s.x - 12, s.y - 14, 8, 6, t.text); px(s.x + 22, s.y - 14, 8, 6, t.text); }
  if (key === "returns") box(s.x - 12, s.y - 34, 24, 18, t.parcel, 2);
  if (key === "till") { box(s.x - 14, s.y - 34, 28, 18, t.agentDark, 3); px(s.x - 8, s.y - 30, 16, 5, t.ok); }
  if (key === "approval") { drawPerson(s.x, s.y - 26, t.reqDark, t.req, false); if (state.supervisorPending) text(`⏳ ${state.supervisorPending}`, s.x + 26, s.y - 40, t.warn, t.font); }
  if (key === "notes") { box(s.x - 30, s.y - 46, 60, 34, t.deskTop, 3); for (let i = 0; i < Math.min(state.notes + 1, 6); i++) px(s.x - 26 + (i % 3) * 19, s.y - 42 + Math.floor(i / 3) * 15, 15, 12, i < state.notes ? t.warn : t.floor2); }
  text(s.label, s.x, s.y + 30, t.muted, t.small);
  const m = state.stationMarks[key];
  if (m && m.t < 1600) {
    const y = s.y - 60 - Math.min(10, m.t / 40);
    if (m.kind === "ok") text("✓", s.x, y, t.ok, "bold 20px sans-serif");
    else if (m.kind === "err") text("✗", s.x, y, t.err, "bold 20px sans-serif");
    else { text("⛨", s.x, y, t.err, "bold 22px sans-serif"); text("refused", s.x, y + 14, t.err, t.small); }
  }
}

function drawPerson(x, y, body, dark, walking, phase = 0) {
  const t = T();
  const bob = walking ? Math.round(Math.sin(phase / 60) * 2) : 0;
  if (t.pixel) {
    px(x - 6, y - 26 + bob, 12, 10, t.skin);
    px(x - 7, y - 28 + bob, 14, 4, dark);
    px(x - 8, y - 16 + bob, 16, 16, body);
    px(x - 8, y, 6, 6 + (walking && bob > 0 ? 2 : 0), dark);
    px(x + 2, y, 6, 6 + (walking && bob < 0 ? 2 : 0), dark);
  } else {
    ctx.fillStyle = t.skin; ctx.beginPath(); ctx.arc(x, y - 21 + bob, 6, 0, Math.PI * 2); ctx.fill();
    box(x - 8, y - 14 + bob, 16, 16, body, 6);
    box(x - 6, y + 1, 5, 6, dark, 2); box(x + 1, y + 1, 5, 6, dark, 2);
  }
}

function drawAgent(dt) {
  const a = state.agent, t = T();
  const dx = a.tx - a.x, dy = a.ty - a.y, d = Math.hypot(dx, dy);
  const step = 0.22 * dt * state.speed;
  const walking = d > 1;
  if (walking) { a.x += (dx / d) * Math.min(step, d); a.y += (dy / d) * Math.min(step, d); } else a.working += dt;
  a.phase = (a.phase || 0) + dt;
  drawPerson(a.x, a.y, t.agent, t.agentDark, walking, a.phase);
  text("agent", a.x, a.y + 20, t.muted, t.small);
  if (a.label && !walking) { const s = Math.floor(a.working / 200) % 4; text(".".repeat(s), a.x + 14, a.y - 30, t.text, t.font, "left"); }
}

function wrap(s, maxW) {
  const words = s.split(" "), lines = [];
  let cur = "";
  for (const w of words) {
    const next = cur ? cur + " " + w : w;
    if (ctx.measureText(next).width > maxW && cur) { lines.push(cur); cur = w; } else cur = next;
  }
  if (cur) lines.push(cur);
  if (lines.length > 3) { lines.length = 3; lines[2] = lines[2].replace(/.{0,2}$/, "…"); }
  return lines;
}

function bubble(b, dt) {
  const t = T();
  b.t += dt;
  if (b.t > b.life / state.speed) return false;
  ctx.font = t.small;
  const lines = wrap(b.text, 230);
  const w = Math.max(...lines.map((l) => ctx.measureText(l).width)) + 18;
  const h = lines.length * 14 + 10;
  const x = Math.max(4, Math.min(W - w - 4, b.x - w / 2));
  const y = Math.max(44, b.y - (lines.length - 1) * 14);
  const col = b.kind === "err" ? t.err : b.kind === "warn" ? t.warn : b.kind === "req" ? t.req : b.kind === "think" ? t.muted : t.bubble;
  box(x, y, w, h, col, 8);
  px(Math.max(x + 6, Math.min(x + w - 12, b.x - 3)), y + h, 6, 5, col);
  lines.forEach((l, i) => text(l, x + w / 2, y + 17 + i * 14, b.kind === "think" || b.kind === "req" ? t.floor : t.bubbleText, t.small));
  return true;
}

function drawEffects(dt) {
  const t = T();
  state.effects = state.effects.filter((f) => {
    f.t += dt * state.speed;
    if (f.t > f.life) return false;
    const k = f.t / f.life;
    if (f.kind === "paper") { const x = f.x + (f.tx - f.x) * k, y = f.y + (f.ty - f.y) * k - Math.sin(k * Math.PI) * 30; px(x - 5, y - 6, 10, 12, t.text); px(x - 3, y - 3, 6, 1, t.muted); }
    if (f.kind === "coins") for (let i = 0; i < 4; i++) { const y = f.y - k * 30 - i * 6; ctx.fillStyle = t.warn; ctx.beginPath(); ctx.arc(f.x - 12 + i * 8, y, 4, 0, 7); ctx.fill(); }
    if (f.kind === "box") { box(f.x - 10, f.y - 8 - k * 10, 20, 14, t.parcel, 2); }
    if (f.kind === "cross") { text("✗", f.x, f.y - k * 10, t.err, "bold 22px sans-serif"); }
    if (f.label && k < 0.9) text(f.label, f.x, f.y - 30 - k * 10, t.text, t.small);
    return true;
  });
  state.parcels = state.parcels.filter((p) => {
    p.t += dt * state.speed;
    const x = p.x + p.t * 0.06;
    if (x > W + 30) return false;
    box(x - 12, p.y - 10, 24, 18, t.parcel, 3);
    px(x - 12, p.y - 3, 24, 3, t.agentDark);
    text(`→ ${p.label}`, x, p.y - 16, t.text, t.small);
    return true;
  });
}

let last = performance.now();
function frame(now) {
  const dt = Math.min(64, now - last); last = now;
  drawFloor();
  Object.keys(STATIONS).forEach(drawStation);
  for (const m of Object.values(state.stationMarks)) m.t += dt * state.speed;
  drawPerson(DESK.x, DESK.y, T().req, T().reqDark, false);
  text(state.session && state.session.channel === "ops" ? "operator" : "customer", DESK.x, DESK.y + 20, T().muted, T().small);
  drawEffects(dt);
  drawAgent(dt);
  state.bubbles = state.bubbles.filter((b) => bubble(b, dt));
  if (!state.session) text(state.live ? "Waiting for the agent… run `make demo` in a terminal." : "Loading…", W / 2, H / 2, T().muted, T().font);
  if (!state.playing) text("❚❚ paused · P to play · N next step", W / 2, H - 12, T().muted, T().small);
  tick(dt);
  requestAnimationFrame(frame);
}

function tick(dt) {
  if (!state.playing) return;
  state.wait -= dt * state.speed;
  while (state.wait <= 0 && state.cursor < state.events.length) state.wait += handle(state.events[state.cursor++]);
}

function stepOnce() { if (state.cursor < state.events.length) { state.wait = 0; handle(state.events[state.cursor++]); } }

// ---------------------------------------------------------------- helpers
function say(x, y, s, kind) { state.bubbles.push({ x, y, text: s, kind, t: 0, life: 2600 }); }
function think(s) { const a = state.agent; state.bubbles.push({ x: a.x, y: a.y - 58, text: s, kind: "think", t: 0, life: 2000 }); }
function effect(kind, x, y, label) { state.effects.push({ kind, x, y, label, t: 0, life: 1400 }); }
function walkTime(a) { return Math.hypot(a.tx - a.x, a.ty - a.y) / 0.22; }
function clip(s, n) { s = String(s || "").replace(/\s+/g, " "); return s.length > n ? s.slice(0, n - 1) + "…" : s; }
function esc(s) { return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }

// ---------------------------------------------------------------- sources
let recordings = [];
let ws = null;

async function loadRecording(file) {
  if (ws) { ws.close(); ws = null; }
  state.live = false;
  resetScene();
  const res = await fetch(`recordings/${file}`);
  const lines = (await res.text()).split("\n").filter(Boolean);
  state.events = lines.map((l) => JSON.parse(l));
  state.playing = true;
  updatePlay();
  history.replaceState(null, "", `?rec=${encodeURIComponent(file)}`);
}

function connectLive() {
  state.live = true;
  state.events = [];
  resetScene();
  setBadge();
  const url = `ws://${location.hostname || "127.0.0.1"}:7778/subscribe`;
  ws = new WebSocket(url);
  ws.onmessage = (m) => {
    const e = JSON.parse(m.data);
    if (e.type === "session_start" && state.events.length) { state.events = []; resetScene(); }
    state.events.push(e);
  };
  ws.onclose = () => { if (state.live) setTimeout(() => state.live && connectLive(), 2000); };
  history.replaceState(null, "", "?live=1");
}

async function init() {
  try { recordings = await (await fetch("recordings/index.json")).json(); } catch { recordings = []; }
  const sel = $("source");
  const isLocal = ["127.0.0.1", "localhost"].includes(location.hostname) && location.port === "7777";
  if (isLocal) sel.add(new Option("● Live agent", "__live__"));
  for (const r of recordings) sel.add(new Option(`${r.kind === "simulated" ? "[simulated] " : ""}${r.title}`, r.file));
  const params = new URLSearchParams(location.search);
  const want = params.get("rec") || (params.get("live") || (isLocal && !recordings.length) ? "__live__" : recordings[0] && recordings[0].file);
  if (want) { sel.value = want; await choose(want); }
  sel.onchange = () => choose(sel.value);
}
function choose(v) { return v === "__live__" ? connectLive() : loadRecording(v); }

// ---------------------------------------------------------------- controls
function updatePlay() { $("play").textContent = state.playing ? "❚❚" : "▶"; }
function setTheme(name) { theme = name; document.body.dataset.theme = name; localStorage.setItem("mv-theme", name); }
function cycleSpeed() { state.speed = state.speed === 1 ? 2 : state.speed === 2 ? 4 : 1; $("speed").textContent = `${state.speed}×`; }
function nextRecording() { const sel = $("source"); sel.selectedIndex = (sel.selectedIndex + 1) % sel.options.length; choose(sel.value); }
function toggleHelp() { $("helpbox").hidden = !$("helpbox").hidden; }

$("play").onclick = () => { state.playing = !state.playing; updatePlay(); };
$("step").onclick = () => { state.playing = false; updatePlay(); stepOnce(); };
$("speed").onclick = cycleSpeed;
$("restart").onclick = () => { if (!state.live) { const ev = state.events; resetScene(); state.events = ev; state.playing = true; updatePlay(); } };
$("theme").onclick = () => setTheme(theme === "pixel" ? "corporate" : "pixel");
$("help").onclick = toggleHelp;
$("helpclose").onclick = toggleHelp;
document.addEventListener("keydown", (ev) => {
  if (ev.target.tagName === "SELECT") return;
  const k = ev.key.toLowerCase();
  if (k === "p" || k === " ") { ev.preventDefault(); $("play").click(); }
  else if (k === "n") $("step").click();
  else if (k === "f") cycleSpeed();
  else if (k === "r") $("restart").click();
  else if (k === "t") $("theme").click();
  else if (k === "d") { state.raw = !state.raw; }
  else if (k === "l") nextRecording();
  else if (k === "h" || k === "?") toggleHelp();
  else if (k === "escape") $("helpbox").hidden = true;
});

setTheme(theme);
resetScene();
init();
requestAnimationFrame(frame);
