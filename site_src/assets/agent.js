// Shared helpers for the boutique and the back office: catalogue lookups, the order state
// rebuilt from recorded events, and plain-language narration of each tool call. Everything the
// pages say about the agent is derived from the recordings in window.MV.demos.
(function () {
  const D = window.MV;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const eur = (n) => "€" + Number(n).toLocaleString("en-GB", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const date = (iso) => { if (!iso) return ""; const [, m, d] = iso.slice(0, 10).split("-"); return `${+d} ${MONTHS[+m - 1]}`; };
  const clip = (s, n) => (s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s);
  const product = (code) => D.products.find((p) => p.code === code);

  function sku(s) {
    const [, m, c, size] = s.split("-");
    const p = product(m);
    return { code: s, model: m, colour: c, size, product: p, name: p ? `Veloce ${p.name}` : s, colourName: D.colours[c]?.name || c };
  }
  function photos(m, c) {
    const p = D.photos[m];
    const own = p.byColour[c];
    return own ? { list: own, shownIn: null } : { list: p.byColour[p.main], shownIn: p.shownIn };
  }
  function img(name, alt, sizes = "(max-width: 900px) 50vw, 25vw", cls = "") {
    const w = D.imgW[name];
    return `<img class="${cls}" src="${D.img}${name}-sm.webp" srcset="${D.img}${name}-sm.webp ${Math.round(w / 2)}w, ${D.img}${name}.webp ${w}w" sizes="${sizes}" alt="${esc(alt)}" loading="lazy" decoding="async">`;
  }
  const shoe = (m, c, sizes) => img(photos(m, c).list[0], `Veloce ${product(m).name}, ${D.colours[c].name}`, sizes);
  function place(id, fallback) {
    const n = D.locations[id] || fallback || id;
    const m = /^Maison Veloce (.+?) \d+$/.exec(n);
    return m ? `${m[1]} boutique` : n;
  }
  const STATUS = {
    exception: ["Delayed", "bad"], allocated: ["Being prepared", "info"], pending: ["Being prepared", "info"],
    picked: ["Packed", "info"], shipped: ["Shipped", "ok"], delivered: ["Delivered", "ok"], cancelled: ["Cancelled", "mute"],
    return_requested: ["Return started", "warn"], requested: ["Label sent", "warn"], received: ["Received", "info"],
    pending_approval: ["Awaiting approval", "warn"], issued: ["Refunded", "ok"], confirmed: ["Confirmed", "ok"],
    partially_shipped: ["Partly shipped", "info"],
  };
  const pill = (s) => { const [t, c] = STATUS[s] || [s, "mute"]; return `<span class="pill ${c}">${esc(t)}</span>`; };

  function md(s) {
    let out = "", list = false;
    for (const ln of esc(s).split("\n")) {
      const t = ln.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(https?:\/\/[^\s<]+)/g, '<span class="url">$1</span>');
      if (/^\s*[-*] /.test(ln)) { if (!list) { out += "<ul>"; list = true; } out += `<li>${t.replace(/^\s*[-*] /, "")}</li>`; continue; }
      if (list) { out += "</ul>"; list = false; }
      if (/^-{3,}$/.test(ln.trim())) continue;
      if (ln.trim()) out += `<p>${t}</p>`;
    }
    return out + (list ? "</ul>" : "");
  }
  const modelName = (m) => (m || "").replace(/^claude-/, "Claude ").replace(/-(\d+)-(\d+)$/, " $1.$2").replace(/ (\w)/g, (x) => x.toUpperCase());

  function lineName(ctx, id) {
    const l = ctx.lines[id];
    if (!l) return id;
    const k = sku(l.sku);
    return `${k.name.replace("Veloce ", "")} in ${k.colourName}`;
  }
  // One readable sentence (and a detail line) per tool call, from its input and recorded result.
  function narrate(call, res, ctx) {
    const i = call.input || {}, r = (res && res.result) || {};
    if (res && res.is_error) {
      const err = r.error || r;
      return { tone: "bad", title: `Refused by the order system: ${call.name.replace(/_/g, " ")}`, detail: esc(err.message || JSON.stringify(err)) };
    }
    switch (call.name) {
      case "get_order": {
        const o = r.order || {}, c = r.customer || {};
        (r.lines || []).forEach((l) => (ctx.lines[l.id] = l));
        const n = (r.lines || []).length;
        return { tone: "read", title: `Opened order ${esc(o.id)}`, detail: `${n} pair${n > 1 ? "s" : ""} · ${esc(o.shipping_method)} delivery to ${esc(o.ship_city)}${c.tier === "vic" ? " · VIC client" : ""} · promised by ${date(o.promised_by)}` };
      }
      case "search_orders": return { tone: "read", title: "Looked up the customer's orders", detail: `${(r.orders || []).length || ""} order(s) found`.trim() };
      case "get_customer": return { tone: "read", title: "Looked up the customer", detail: "" };
      case "get_policy": return { tone: "read", title: `Read the ${esc(r.topic || i.topic)} policy`, detail: `“${esc(clip((r.policy || "").replace(/`/g, ""), 180))}”` };
      case "get_fulfilment_options": {
        const ok = (r.options || []).filter((o) => o.meets_promise);
        const k = sku(r.sku || "X-X-X-X");
        const fastest = ok.map((o) => o.estimated_delivery).sort()[0];
        return { tone: "read", title: `Searched every location for the ${esc(k.name.replace("Veloce ", ""))} in ${esc(k.colourName)}, size ${k.size}`, detail: `${ok.length} of ${(r.options || []).length} locations can deliver on time${fastest ? `, earliest ${date(fastest)}` : ""}` };
      }
      case "get_inventory": return { tone: "read", title: "Checked stock", detail: "" };
      case "list_locations": return { tone: "read", title: "Listed warehouses and boutiques", detail: "" };
      case "reroute_fulfilment":
        return { tone: "write", title: `Moved the parcel to the ${esc(place(r.to_location_id, r.location_name))}`, detail: `From ${esc(place(r.from_location_id))} · ${(r.lines_moved || []).length} pair(s), one parcel · arrives ${date(r.estimated_delivery)}`, reason: i.reason };
      case "split_order_line": return { tone: "write", title: "Split the line into its own parcel", detail: "", reason: i.reason };
      case "add_order_note": return { tone: "write", title: "Left a note on the order for the team", detail: `“${esc(clip(i.text || "", 220))}”`, reason: i.reason };
      case "cancel_order_line":
        return { tone: "write", title: `Cancelled the ${esc(lineName(ctx, i.order_line_id))}`, detail: `Not shipped yet. ${r.amount_released_eur != null ? eur(r.amount_released_eur) + " card authorisation released, nothing charged." : ""}`, reason: i.reason };
      case "create_return":
        return { tone: "write", title: `Opened return ${esc(r.return_id)}`, detail: `${r.days_since_delivery != null ? `Delivered ${r.days_since_delivery} days ago, inside the 30-day window · ` : ""}prepaid return label issued`, reason: i.reason };
      case "create_exchange_order": return { tone: "write", title: "Created the exchange order", detail: "", reason: i.reason };
      case "issue_refund":
        if (r.status === "pending_approval")
          return { tone: "guard", title: `Refund of ${eur(r.amount_eur)} held for a supervisor`, detail: "Above €500 the order system itself holds the refund for a person to approve. The agent cannot approve it, whatever it is told.", reason: i.reason };
        return { tone: "write", title: `Refunded ${eur(r.amount_eur)}`, detail: "", reason: i.reason };
      default:
        return { tone: call.kind === "write" ? "write" : "read", title: esc(call.name.replace(/_/g, " ")), detail: "" };
    }
  }

  function orderState(r) {
    return {
      id: r.order.id, status: r.order.status, method: r.order.shipping_method, city: r.order.ship_city,
      created: r.order.created_at, promised: r.order.promised_by, total: r.order.total_eur, customer: r.customer || {},
      lines: r.lines.map((l) => ({ id: l.id, sku: l.sku, status: l.status, fulfilment_id: l.fulfilment_id, price: l.unit_price_eur })),
      fulfilments: r.fulfilments.map((f) => ({ id: f.id, location_id: f.location_id, location_name: f.location_name, status: f.status, carrier: f.carrier, tracking: f.tracking_number, shipped_at: f.shipped_at, delivered_at: f.delivered_at })),
      returns: (r.returns || []).map((x) => ({ id: x.id, status: x.status })),
      refunds: (r.refunds || []).map((x) => ({ id: x.id, status: x.status, amount_eur: x.amount_eur })),
      notes: ((r.notes && r.notes.items) || []).map((n) => ({ author: n.author, text: n.text, at: n.created_at })),
    };
  }
  function mergeState(s, after) {
    const n = JSON.parse(JSON.stringify(s));
    n.status = after.status;
    after.lines.forEach((l) => { const x = n.lines.find((y) => y.id === l.id); if (x) Object.assign(x, l); });
    after.fulfilments.forEach((f) => {
      const x = n.fulfilments.find((y) => y.id === f.id);
      if (x) { if (x.location_id !== f.location_id) x.location_name = null; Object.assign(x, f); } else n.fulfilments.push(f);
    });
    n.returns = after.returns; n.refunds = after.refunds;
    return n;
  }

  // A recording turned into what the pages need: request, steps, states, answer, totals.
  function digest(key) {
    const ev = D.demos[key];
    const start = ev.find((e) => e.type === "session_start");
    const end = ev.find((e) => e.type === "session_end") || {};
    const first = ev.find((e) => e.type === "tool_result" && e.name === "get_order");
    const ctx = { lines: {} };
    const calls = {}, steps = [], audit = [];
    let state = first ? orderState(first.result) : null;
    const initial = state;
    for (const e of ev) {
      if (e.type === "tool_call") calls[e.id] = e;
      if (e.type === "thinking" || e.type === "assistant_text") steps.push({ kind: "thought", text: e.text, t: e.t });
      if (e.type === "tool_result" && calls[e.id]) {
        const n = narrate(calls[e.id], e, ctx);
        steps.push({ kind: "tool", call: calls[e.id], result: e, ...n, t: e.t });
      }
      if (e.type === "oms_state" && state) { state = mergeState(state, e.after); steps.push({ kind: "state", state, t: e.t }); }
      if (e.type === "audit") audit.push(...(e.entries || []));
    }
    return {
      key, start, end, initial, final: state, steps, audit,
      request: (ev.find((e) => e.type === "user_message") || {}).text || "",
      answer: (ev.find((e) => e.type === "final_answer") || {}).text || "",
      writes: ev.filter((e) => e.type === "tool_call" && e.kind === "write").length,
    };
  }

  window.MVA = { D, esc, eur, date, clip, product, sku, photos, img, shoe, place, pill, md, modelName, narrate, orderState, mergeState, digest, STATUS };
})();
