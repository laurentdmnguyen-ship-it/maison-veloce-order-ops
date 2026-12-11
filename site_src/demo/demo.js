// Maison Veloce interactive demo: a storefront (PLP, PDP, bag, checkout) followed by three
// post-purchase moments, each one a replay of a real recorded agent run. Every agent step shown
// here is read from the recording; nothing about the agent's behaviour is typed by hand.
(function () {
  const D = window.MV;
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const eur = (n) => "€" + Number(n).toLocaleString("en-GB", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  const product = (code) => D.products.find((p) => p.code === code);
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const fmtDate = (iso) => { if (!iso) return ""; const [y, m, d] = iso.slice(0, 10).split("-"); return `${+d} ${MONTHS[+m - 1]}`; };
  const clip = (s, n) => (s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s);

  function sku(s) {
    const [, m, c, size] = s.split("-");
    const p = product(m);
    return { model: m, colour: c, size, name: p ? `Veloce ${p.name}` : s, colourName: D.colours[c]?.name || c, hex: D.colours[c]?.hex || "#999" };
  }
  // Product photos: an exact photo for the model and colour when there is one, otherwise the
  // model's main photo with a "shown in" note.
  function photos(m, c) {
    const p = D.photos[m];
    const own = p.byColour[c];
    return own ? { list: own, shownIn: null } : { list: p.byColour[p.main], shownIn: p.shownIn };
  }
  const img = (name, alt, cls = "", sizes = "(max-width: 900px) 50vw, 300px") =>
    `<img class="${cls}" src="${D.img}${name}-sm.webp" srcset="${D.img}${name}-sm.webp ${D.imgW[name] / 2}w, ${D.img}${name}.webp ${D.imgW[name]}w" sizes="${sizes}" alt="${esc(alt)}" loading="lazy" decoding="async">`;
  const shoe = (m, c) => img(photos(m, c).list[0], `Veloce ${product(m).name} ${D.colours[c].name}`);
  function place(id, fallback) {
    const n = D.locations[id] || fallback || id;
    const m = /^Maison Veloce (.+?) \d+$/.exec(n);
    return m ? `${m[1]} boutique` : n;
  }
  const STATUS = {
    exception: ["Problem", "bad"], allocated: ["Being prepared", "info"], pending: ["Being prepared", "info"],
    picked: ["Packed", "info"], shipped: ["Shipped", "ok"], delivered: ["Delivered", "ok"], cancelled: ["Cancelled", "mute"],
    return_requested: ["Return started", "warn"], requested: ["Return label sent", "warn"], pending_approval: ["Awaiting supervisor", "warn"],
    issued: ["Refunded", "ok"], confirmed: ["On track", "ok"], partially_shipped: ["Partly shipped", "info"],
  };
  const pill = (s) => { const [t, c] = STATUS[s] || [s, "mute"]; return `<span class="pill ${c}">${esc(t)}</span>`; };

  // ------------------------------------------------------------------ storefront
  const ELISE = D.demos.fulfil.find((e) => e.type === "tool_result" && e.name === "get_order").result;
  const ELISE_BAG = ELISE.lines.map((l) => l.sku);
  const store = { view: "plp", img: 0, model: null, colour: null, size: null, bag: [], placed: false, swapped: false };
  const storeEl = $("#store");
  const urlEl = $("#store-url");
  const stockOf = (s) => D.stock[s] || { EU: 0, US: 0 };

  function storeHeader() {
    return `<div class="s-head"><button class="s-logo" data-go="plp">MAISON VELOCE</button>
      <nav><button data-go="plp">Collection</button><button class="s-bag" data-go="bag">Bag${store.bag.length ? ` <b>${store.bag.length}</b>` : ""}</button></nav></div>`;
  }
  function viewPLP() {
    urlEl.textContent = "maison-veloce.example/collection";
    return `<div class="s-body"><div class="banner-hero">${img("collection", "Loafers on a stone step in Paris", "", "(max-width: 900px) 100vw, 1100px")}<div><h3>The collection</h3><p>Five silhouettes, made in Italy.</p></div></div>
      <div class="plp">${D.products.map((p) => `<button class="tile" data-pdp="${p.code}">
        <div class="tile-pic">${shoe(p.code, D.photos[p.code].colour)}</div>
        <div class="tile-meta"><span class="tile-name">Veloce ${esc(p.name)}</span><span>${eur(p.price)}</span></div>
        <div class="dots">${p.colours.map((c) => `<i style="background:${D.colours[c].hex}"></i>`).join("")}</div>
        ${p.code === "ALT" ? '<span class="tag">Élise\'s pick</span>' : ""}</button>`).join("")}</div></div>`;
  }
  function viewPDP() {
    const p = product(store.model);
    urlEl.textContent = `maison-veloce.example/veloce-${p.name.toLowerCase()}`;
    const c = store.colour;
    const sizes = ["39", "40", "41", "42"].map((s) => {
      const st = stockOf(`VLC-${p.code}-${c}-${s}`);
      const out = st.EU + st.US === 0;
      return `<button class="size${store.size === s ? " on" : ""}${out ? " out" : ""}" data-size="${s}" ${out ? "disabled" : ""}>${s}</button>`;
    }).join("");
    let avail = "Select a size to see availability.";
    if (store.size) {
      const st = stockOf(`VLC-${p.code}-${c}-${store.size}`);
      avail = st.EU > 0
        ? `<span class="dot ok"></span>${st.EU <= 10 ? `Only ${st.EU} left in Europe` : "In stock in Europe"}, across our warehouses and boutiques.`
        : `<span class="dot warn"></span>Ships from the US.`;
    }
    return `<div class="s-body pdp">
      <div class="pdp-gallery">${(() => {
        const ph = photos(p.code, c), i = Math.min(store.img, ph.list.length - 1);
        return `<div class="pdp-pic">${img(ph.list[i], `Veloce ${p.name}`, "", "(max-width: 900px) 100vw, 640px")}${ph.shownIn ? `<span class="shown">Shown in ${esc(ph.shownIn)}</span>` : ""}</div>` +
          (ph.list.length > 1 ? `<div class="thumbs">${ph.list.map((n, k) => `<button class="thumb${k === i ? " on" : ""}" data-img="${k}">${img(n, "", "", "80px")}</button>`).join("")}</div>` : "");
      })()}</div>
      <div class="pdp-info"><button class="back" data-go="plp">‹ Collection</button>
        <h3>Veloce ${esc(p.name)}</h3><p class="price">${eur(p.price)}</p><p class="blurb">${esc(p.blurb)}</p>
        <p class="label">Colour · <span>${esc(D.colours[c].name)}</span></p>
        <div class="swatches">${p.colours.map((k) => `<button class="sw${k === c ? " on" : ""}" data-colour="${k}" style="background:${D.colours[k].hex}" aria-label="${esc(D.colours[k].name)}"></button>`).join("")}</div>
        <p class="label">Size (EU)</p><div class="sizes">${sizes}</div>
        <p class="avail">${avail}</p>
        <button class="btn-primary wide" data-add ${store.size ? "" : "disabled"}>Add to bag</button>
        <p class="fine">Stock is read from the same order system the agent works in.</p></div></div>`;
  }
  function bagLines(list) {
    return list.map((s, i) => { const k = sku(s), p = product(k.model); return `<div class="bag-line">
      <div class="bag-pic">${shoe(k.model, k.colour)}</div>
      <div><b>${esc(k.name)}</b><br><span class="muted">${esc(k.colourName)} · EU ${k.size}</span></div>
      <div class="bag-right">${eur(p.price)}${store.placed ? "" : `<button class="link" data-remove="${i}">Remove</button>`}</div></div>`; }).join("");
  }
  const total = (list) => list.reduce((t, s) => t + product(sku(s).model).price, 0);
  function viewBag() {
    urlEl.textContent = "maison-veloce.example/bag";
    const missing = ELISE_BAG.filter((s) => !store.bag.includes(s));
    const suggest = missing.length ? `<div class="hint"><div><b>Following Élise's order?</b><br><span class="muted">She bought the ${ELISE_BAG.map((s) => { const k = sku(s); return `${k.name.replace("Veloce ", "")} ${k.colourName} ${k.size}`; }).join(" and the ")}.</span></div>
      <button class="btn-secondary" data-fill>Add her items</button></div>` : "";
    return `<div class="s-body narrow"><h3>Your bag</h3>${store.bag.length ? bagLines(store.bag) : '<p class="muted">Your bag is empty.</p>'}
      ${suggest}<div class="sum"><span>Subtotal</span><b>${eur(total(store.bag))}</b></div>
      <button class="btn-primary wide" data-go="checkout" ${store.bag.length ? "" : "disabled"}>Check out</button></div>`;
  }
  function viewCheckout() {
    urlEl.textContent = "maison-veloce.example/checkout";
    const c = ELISE.customer, o = ELISE.order;
    return `<div class="s-body checkout"><div><h3>Checkout</h3>
      <div class="field"><span>Signed in as</span><b>${esc(c.first_name)} ${esc(c.last_name)}</b><em class="vic">VIC member</em></div>
      <div class="field"><span>Deliver to</span><b>${esc(o.ship_city)}, France</b></div>
      <p class="label">Delivery</p>
      <div class="opt"><span class="radio"></span><div><b>Standard</b><br><span class="muted">3–5 business days</span></div><span>Free</span></div>
      <div class="opt on"><span class="radio"></span><div><b>Express</b><br><span class="muted">Arrives by ${fmtDate(o.promised_by)}</span></div><span>Included for VIC</span></div>
      <div class="field"><span>Payment</span><b>Demo only, no payment is taken</b></div></div>
      <div class="co-sum"><p class="label">Summary</p>${bagLines(store.bag)}<div class="sum"><span>Total</span><b>${eur(total(store.bag))}</b></div>
      <button class="btn-primary wide" data-place>Place order</button></div></div>`;
  }
  function viewConfirm() {
    urlEl.textContent = "maison-veloce.example/order/" + ELISE.order.id;
    return `<div class="s-body narrow confirm"><div class="check">✓</div><h3>Thank you, ${esc(ELISE.customer.first_name)}.</h3>
      <p>Order <b>${esc(ELISE.order.id)}</b> is confirmed. Express delivery to ${esc(ELISE.order.ship_city)}, promised by <b>${fmtDate(ELISE.order.promised_by)}</b>.</p>
      ${store.swapped ? '<p class="fine">For the rest of the story we follow Élise\'s recorded order, so your bag was replaced with her two pairs.</p>' : ""}
      ${bagLines(store.bag)}
      <button class="btn-primary" data-next>See what happens next ↓</button></div>`;
  }
  function renderStore() {
    const v = { plp: viewPLP, pdp: viewPDP, bag: viewBag, checkout: viewCheckout, confirm: viewConfirm }[store.view];
    storeEl.innerHTML = storeHeader() + v();
    document.querySelectorAll("[data-flow]").forEach((el) => {
      const order = ["plp", "pdp", "bag", "checkout", "confirm"];
      const i = order.indexOf(el.dataset.flow), cur = order.indexOf(store.view);
      el.classList.toggle("on", i === cur);
      el.classList.toggle("done", i < cur);
    });
  }
  storeEl.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b || b.disabled) return;
    const d = b.dataset;
    if (d.go) { if (store.placed && d.go !== "plp") return; store.view = d.go; }
    if (d.go === "plp" && store.placed) { store.placed = false; store.bag = []; store.swapped = false; }
    if (d.pdp) { const p = product(d.pdp); Object.assign(store, { view: "pdp", model: p.code, colour: D.photos[p.code].colour, size: null, img: 0 }); }
    if (d.colour) { store.colour = d.colour; store.size = null; store.img = 0; }
    if (d.img) store.img = +d.img;
    if (d.size) store.size = d.size;
    if ("add" in d) { store.bag.push(`VLC-${store.model}-${store.colour}-${store.size}`); store.view = "bag"; }
    if (d.remove) store.bag.splice(+d.remove, 1);
    if ("fill" in d) ELISE_BAG.forEach((s) => { if (!store.bag.includes(s)) store.bag.push(s); });
    if ("place" in d) {
      const same = store.bag.length === ELISE_BAG.length && ELISE_BAG.every((s) => store.bag.includes(s));
      store.swapped = !same; store.bag = [...ELISE_BAG]; store.placed = true; store.view = "confirm";
    }
    if ("next" in d) { $("#fulfil").scrollIntoView({ behavior: "smooth" }); scenes.fulfil.play(); return; }
    renderStore();
    const dev = storeEl.closest(".device"), top = dev.getBoundingClientRect().top;
    if (top < 90 || top > innerHeight * 0.5) scrollTo({ top: scrollY + top - 160, behavior: "smooth" });
  });
  renderStore();

  // ------------------------------------------------------------------ agent scenes
  function lineName(ctx, lineId) {
    const l = ctx.lines[lineId];
    if (!l) return lineId;
    const k = sku(l.sku);
    return `${k.name.replace("Veloce ", "")} ${k.colourName}`;
  }
  function narrate(call, res, ctx) {
    const i = call.input || {}, r = res?.result || {};
    if (res?.is_error) {
      const err = r.error || r;
      return { tone: "bad", title: `The order system refused: ${call.name.replace(/_/g, " ")}`, detail: esc(err.message || JSON.stringify(err)) };
    }
    switch (call.name) {
      case "get_order": {
        const o = r.order, c = r.customer || {};
        (r.lines || []).forEach((l) => (ctx.lines[l.id] = l));
        const n = (r.lines || []).length;
        return { tone: "read", title: `Opened order ${o.id}`, detail: `${n} pair${n > 1 ? "s" : ""} · ${o.shipping_method} delivery to ${esc(o.ship_city)}${c.tier === "vic" ? " · VIC client" : ""} · promised by ${fmtDate(o.promised_by)}` };
      }
      case "search_orders": return { tone: "read", title: "Searched the customer's orders", detail: "" };
      case "get_customer": return { tone: "read", title: "Looked up the customer", detail: "" };
      case "get_policy":
        return { tone: "read", title: `Read the ${esc(r.topic || i.topic)} policy`, detail: `“${esc(clip((r.policy || "").replace(/`/g, ""), 170))}”` };
      case "get_fulfilment_options": {
        const ok = (r.options || []).filter((o) => o.meets_promise);
        const k = sku(r.sku);
        const fastest = ok.map((o) => o.estimated_delivery).sort()[0];
        return { tone: "read", title: `Searched every location for the ${k.name.replace("Veloce ", "")} ${k.colourName} ${k.size}`, detail: `${ok.length} of ${(r.options || []).length} locations can deliver on time${fastest ? `, earliest ${fmtDate(fastest)}` : ""}` };
      }
      case "get_inventory": return { tone: "read", title: "Checked stock", detail: "" };
      case "list_locations": return { tone: "read", title: "Listed warehouses and boutiques", detail: "" };
      case "reroute_fulfilment":
        return { tone: "write", title: `Moved the parcel to the ${esc(place(r.to_location_id, r.location_name))}`, detail: `From ${esc(place(r.from_location_id))} · ${r.lines_moved.length} pairs, still one parcel · arrives ${fmtDate(r.estimated_delivery)}`, reason: i.reason };
      case "split_order_line":
        return { tone: "write", title: "Split the order into two parcels", detail: "", reason: i.reason };
      case "add_order_note":
        return { tone: "write", title: "Left a note for the team", detail: `“${esc(clip(i.text || "", 200))}”` };
      case "cancel_order_line":
        return { tone: "write", title: `Cancelled the ${esc(lineName(ctx, i.order_line_id))}`, detail: `It had not shipped yet. ${eur(r.amount_released_eur)} card authorisation released, nothing was charged.`, reason: i.reason };
      case "create_return":
        return { tone: "write", title: `Opened return ${esc(r.return_id)}`, detail: `Delivered ${r.days_since_delivery} days ago, inside the 30-day window · prepaid return label created`, reason: i.reason };
      case "create_exchange_order":
        return { tone: "write", title: "Created a size exchange", detail: "", reason: i.reason };
      case "issue_refund":
        if (r.status === "pending_approval")
          return { tone: "guard", title: `Refund of ${eur(r.amount_eur)} held for a supervisor`, detail: "Above €500 the order system itself puts refunds on hold for a person to approve. The agent cannot approve it, whatever it is told." };
        return { tone: "write", title: `Refunded ${eur(r.amount_eur)}`, detail: "" };
      default:
        return { tone: call.kind === "write" ? "write" : "read", title: call.name.replace(/_/g, " "), detail: "" };
    }
  }
  function md(s) {
    const lines = esc(s).split("\n");
    let out = "", inList = false;
    for (const ln of lines) {
      const t = ln.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(https?:\/\/[^\s<]+)/g, '<span class="url">$1</span>');
      if (/^- /.test(ln)) { if (!inList) { out += "<ul>"; inList = true; } out += `<li>${t.slice(2)}</li>`; continue; }
      if (inList) { out += "</ul>"; inList = false; }
      if (ln.trim()) out += `<p>${t}</p>`;
    }
    return out + (inList ? "</ul>" : "");
  }
  const modelName = (m) => (m || "").replace(/^claude-/, "Claude ").replace(/-(\d+)-(\d+)$/, " $1.$2").replace(/ (\w)/g, (x) => x.toUpperCase());

  function orderState(r) {
    return {
      id: r.order.id, status: r.order.status, method: r.order.shipping_method, city: r.order.ship_city,
      lines: r.lines.map((l) => ({ id: l.id, sku: l.sku, status: l.status, fulfilment_id: l.fulfilment_id })),
      fulfilments: r.fulfilments.map((f) => ({ id: f.id, location_id: f.location_id, location_name: f.location_name, status: f.status, carrier: f.carrier, tracking: f.tracking_number })),
      returns: r.returns.map((x) => ({ id: x.id, status: x.status })),
      refunds: r.refunds.map((x) => ({ id: x.id, status: x.status, amount_eur: x.amount_eur })),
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
  const STAGES = ["Ordered", "Preparing", "Shipped", "Delivered"];
  function tracker(status) {
    const idx = { pending: 1, exception: 1, picked: 1, shipped: 2, delivered: 3, cancelled: -1 }[status] ?? 1;
    if (idx < 0) return `<div class="tracker cancelled"><span>Cancelled before shipping</span></div>`;
    return `<div class="tracker">${STAGES.map((s, i) => `<div class="stage${i < idx ? " done" : ""}${i === idx ? (status === "exception" ? " bad" : " now") : ""}"><i></i><span>${i === idx && status === "exception" ? "Stuck" : s}</span></div>`).join("")}</div>`;
  }
  function renderOrder(s) {
    const parcels = s.fulfilments.map((f, i) => {
      const lines = s.lines.filter((l) => l.fulfilment_id === f.id);
      return `<div class="parcel" data-k="${esc(f.id + f.status + f.location_id)}">
        <div class="parcel-head"><span>Parcel ${s.fulfilments.length > 1 ? i + 1 + " " : ""}from <b>${esc(place(f.location_id, f.location_name))}</b></span>${pill(f.status)}</div>
        ${tracker(f.status)}
        ${f.tracking ? `<p class="muted small">${esc(f.carrier)} · ${esc(f.tracking)}</p>` : ""}
        ${lines.map((l) => { const k = sku(l.sku); return `<div class="o-line" data-k="${esc(l.id + l.status)}"><div class="o-pic">${shoe(k.model, k.colour)}</div><div>${esc(k.name)}<br><span class="muted small">${esc(k.colourName)} · EU ${k.size}</span></div>${pill(l.status)}</div>`; }).join("")}
      </div>`;
    }).join("");
    const extra = [
      ...s.returns.map((x) => `<div class="o-extra" data-k="${esc(x.id + x.status)}"><span>Return ${esc(x.id)}</span>${pill(x.status)}</div>`),
      ...s.refunds.map((x) => `<div class="o-extra" data-k="${esc(x.id + x.status)}"><span>Refund ${x.amount_eur != null ? eur(x.amount_eur) : esc(x.id)}</span>${pill(x.status)}</div>`),
    ].join("");
    return `<div class="o-head"><div><p class="eyebrow">Order</p><b>${esc(s.id)}</b> <span class="muted">· ${esc(s.method)} to ${esc(s.city)}</span></div>${pill(s.status)}</div>${parcels}${extra}`;
  }

  class Scene {
    constructor(root, events, opts) {
      this.root = root; this.events = events; this.opts = opts; this.timer = null; this.played = false;
      this.start = events.find((e) => e.type === "session_start");
      this.end = events.find((e) => e.type === "session_end");
      const first = events.find((e) => e.type === "tool_result" && e.name === "get_order");
      this.initial = first ? orderState(first.result) : null;
      this.build();
      this.reset();
    }
    build() {
      const s = this.start;
      const writes = this.events.filter((e) => e.type === "tool_call" && e.kind === "write").length;
      this.root.querySelector(".run-meta").innerHTML =
        `<span class="badge">Recorded run</span> ${esc(modelName(s.model))} · ${this.end.tool_calls} actions · ${writes} change${writes === 1 ? "" : "s"} · ${(this.end.latency_ms / 1000).toFixed(0)} s · ${"$" + this.end.cost_usd.toFixed(3)} of API usage`;
      this.root.querySelector("[data-replay]").onclick = () => this.play();
      this.root.querySelector("[data-tech]").onchange = (e) => this.root.classList.toggle("tech", e.target.checked);
    }
    reset() {
      clearTimeout(this.timer);
      this.chat = this.root.querySelector(".chat-body");
      this.steps = this.root.querySelector(".steps");
      this.orderEl = this.root.querySelector(".order");
      this.chat.innerHTML = ""; this.steps.innerHTML = "";
      this.root.closest(".chapter").classList.remove("rerouted");
      this.root.querySelector(".outcome").hidden = true;
      this.state = this.initial;
      this.orderEl.innerHTML = this.state ? renderOrder(this.state) : "";
      this.ctx = { lines: {} };
      this.pending = {};
    }
    beats() {
      const out = [];
      let last = 0;
      for (const e of this.events) {
        const gap = Math.min(1500, Math.max(500, (e.t - last) * 180));
        if (["user_message", "tool_call", "thinking", "assistant_text", "oms_state", "final_answer", "session_end"].includes(e.type)) { out.push([e, gap]); last = e.t; }
        if (e.type === "tool_result") out.push([e, 650]);
      }
      return out;
    }
    play() {
      this.reset(); this.played = true;
      const beats = this.beats();
      let i = 0;
      const next = () => {
        if (i >= beats.length) return;
        const [e, gap] = beats[i++];
        this.timer = setTimeout(() => { this.apply(e); next(); }, i === 1 ? 300 : gap);
      };
      next();
    }
    bubble(who, html, cls = "") {
      const typing = this.chat.querySelector(".typing");
      if (typing) typing.remove();
      this.chat.insertAdjacentHTML("beforeend", `<div class="msg ${who} ${cls}">${html}</div>`);
      this.chat.scrollTop = this.chat.scrollHeight;
    }
    typing() {
      if (!this.chat.querySelector(".typing")) this.chat.insertAdjacentHTML("beforeend", '<div class="msg agent typing"><i></i><i></i><i></i></div>');
      this.chat.scrollTop = this.chat.scrollHeight;
    }
    apply(e) {
      if (e.type === "user_message") { this.bubble("user", esc(e.text)); this.typing(); }
      if (e.type === "thinking" || e.type === "assistant_text") {
        this.steps.insertAdjacentHTML("beforeend", `<li class="step thought"><span class="ico"></span><div><p class="s-title">Reasoning</p><p class="s-detail">“${esc(clip(e.text.trim(), 220))}”</p></div></li>`);
      }
      if (e.type === "tool_call") {
        const li = document.createElement("li");
        li.className = `step working ${e.kind}`;
        li.innerHTML = `<span class="ico"><i class="spin"></i></span><div><p class="s-title">${e.kind === "write" ? "Making a change…" : "Looking it up…"}</p></div>`;
        this.steps.appendChild(li);
        this.pending[e.id] = { li, call: e };
      }
      if (e.type === "tool_result") {
        const p = this.pending[e.id];
        if (!p) return;
        const n = narrate(p.call, e, this.ctx);
        const icon = { read: "", write: "", guard: "", bad: "" }[n.tone];
        p.li.className = `step ${n.tone}`;
        if (p.call.name === "reroute_fulfilment" && !e.is_error) this.root.closest(".chapter").classList.add("rerouted");
        p.li.innerHTML = `<span class="ico">${icon}</span><div><p class="s-title">${n.title}</p>${n.detail ? `<p class="s-detail">${n.detail}</p>` : ""}
          ${n.reason ? `<p class="s-reason">Reason written to the audit log: “${esc(n.reason)}”</p>` : ""}
          <div class="raw"><code>${esc(p.call.name)}</code><pre>${esc(JSON.stringify(p.call.input, null, 1))}</pre><pre>${esc(clip(JSON.stringify(e.result, null, 1), 1400))}</pre></div></div>`;
      }
      if (e.type === "oms_state") {
        const prev = new Set([...this.orderEl.querySelectorAll("[data-k]")].map((x) => x.dataset.k));
        this.state = mergeState(this.state, e.after);
        this.orderEl.innerHTML = renderOrder(this.state);
        this.orderEl.querySelectorAll("[data-k]").forEach((x) => { if (!prev.has(x.dataset.k)) x.classList.add("flash"); });
      }
      if (e.type === "final_answer") this.bubble("agent", md(e.text));
      if (e.type === "session_end") {
        const o = this.root.querySelector(".outcome");
        o.hidden = false;
      }
    }
  }
  const scenes = {};
  for (const key of ["fulfil", "track", "returns"]) {
    const root = document.getElementById(key);
    scenes[key] = new Scene(root.querySelector(".scene"), D.demos[key], {});
    new IntersectionObserver((entries, obs) => {
      if (entries[0].isIntersecting && !scenes[key].played) { scenes[key].play(); obs.disconnect(); }
    }, { threshold: 0.35 }).observe(root.querySelector(".scene"));
  }

  // chapter rail
  const links = [...document.querySelectorAll(".rail a")];
  const io = new IntersectionObserver((entries) => {
    entries.forEach((en) => { if (en.isIntersecting) links.forEach((a) => a.classList.toggle("on", a.getAttribute("href") === "#" + en.target.id)); });
  }, { rootMargin: "-45% 0px -50% 0px" });
  links.forEach((a) => { const t = document.querySelector(a.getAttribute("href")); if (t) io.observe(t); });
})();
