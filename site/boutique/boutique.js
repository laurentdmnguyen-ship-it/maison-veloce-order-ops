// Maison Veloce boutique: a small single-page store (hash routes) over the synthetic catalogue,
// with a simulated checkout and a client account where recorded agent conversations replay.
(function () {
  const A = window.MVA, D = A.D, { esc, eur, date, img, shoe, product, sku, photos, pill } = A;
  const app = document.getElementById("app");
  const SIZES = ["39", "40", "41", "42"];
  const TYPES = { ALT: "Loafers", COR: "Sneakers", BRE: "Derbies", LID: "Boots", VEL: "Boots" };
  const store = JSON.parse(sessionStorage.getItem("mv-store") || "null") || { bag: [], placed: [], persona: "elise", replayed: {} };
  const save = () => sessionStorage.setItem("mv-store", JSON.stringify(store));
  const runs = { fulfil: A.digest("fulfil"), track: A.digest("track"), returns: A.digest("returns") };
  const persona = () => D.personas[store.persona];
  const stockOf = (s) => D.stock[s] || { EU: 0, US: 0 };

  // ---------------------------------------------------------------- chrome
  function header() {
    const n = store.bag.length;
    return `<div class="strip"><span>Complimentary express delivery for VIC clients</span><span class="strip-r">Demo store · no real orders or payments · <a href="../back-office/">Back office</a> · <a href="../architecture/">How it's built</a></span></div>
    <header class="bh"><nav class="bh-l"><a href="#/collection">Collection</a><a href="#/collection?type=Loafers">Loafers</a><a href="#/collection?type=Boots">Boots</a><a href="#/collection?type=Sneakers">Sneakers</a></nav>
      <a class="brand" href="#/">MAISON VELOCE</a>
      <nav class="bh-r"><a href="#/account">Account</a><a href="#/bag">Bag${n ? ` (${n})` : ""}</a></nav></header>`;
  }
  function footer() {
    return `<footer class="bf"><div><p class="brand sm">MAISON VELOCE</p><p>Milan · Paris · London · New York</p></div>
      <div><p class="h">Client service</p><a href="#/account">Your account</a><a href="#/account">Track an order</a><a href="#/account">Returns</a></div>
      <div><p class="h">Behind the scenes</p><a href="../back-office/">Back office: the agent at work</a><a href="../architecture/">How it's built</a><a href="../">Home</a></div>
      <p class="legal">Maison Veloce is a fictional house. Catalogue, stock, orders and customers are synthetic; photography was generated for this demo.</p></footer>`;
  }

  // ---------------------------------------------------------------- pages
  function landing() {
    return `<section class="lp-hero">${img("collection", "Loafers on a stone step in Paris", "100vw")}
      <div class="lp-hero-t"><p class="kicker">Autumn–Winter</p><h1>The Alta loafer</h1><a class="btn-line" href="#/product/ALT">Discover</a></div></section>
      <section class="lp-grid">${D.products.map(card).join("")}</section>
      <section class="lp-split"><div class="lp-split-img">${img("paris-boutique", "The Maison Veloce boutique in Paris", "(max-width: 900px) 100vw, 50vw")}</div>
      <div class="lp-split-t"><p class="kicker">Our boutiques</p><h2>Forty addresses, one stock.</h2><p>Every boutique can ship to you. When a warehouse runs short, our order agent finds the pair wherever it is, so your delivery date holds.</p>
      <a class="btn-line dark" href="../back-office/#/run/fulfil">See how it works</a></div></section>`;
  }
  function card(p) {
    const ph = D.photos[p.code];
    return `<a class="pcard" href="#/product/${p.code}"><div class="pcard-img">${shoe(p.code, ph.colour)}</div>
      <div class="pcard-t"><span>VELOCE ${esc(p.name).toUpperCase()}</span><span>${eur(p.price)}</span></div>
      <div class="pcard-s">${esc(p.type)} · ${p.colours.length} colours</div></a>`;
  }
  function collection(q) {
    const type = q.get("type") || "All", colour = q.get("colour") || "", sort = q.get("sort") || "featured", size = q.get("size") || "";
    let list = D.products.filter((p) => type === "All" || TYPES[p.code] === type)
      .filter((p) => !colour || p.colours.includes(colour))
      .filter((p) => !size || p.colours.some((c) => { const s = stockOf(`VLC-${p.code}-${c}-${size}`); return s.EU + s.US > 0; }));
    if (sort === "asc") list = [...list].sort((a, b) => a.price - b.price);
    if (sort === "desc") list = [...list].sort((a, b) => b.price - a.price);
    const link = (k, v) => { const n = new URLSearchParams(q); if (v) n.set(k, v); else n.delete(k); return `#/collection?${n}`; };
    const usedColours = [...new Set(D.products.flatMap((p) => p.colours))];
    return `<section class="plp"><div class="plp-head"><h1>${type === "All" ? "Collection" : esc(type)}</h1><span>${list.length} product${list.length === 1 ? "" : "s"}</span></div>
      <div class="filters">
        <div class="f-group">${["All", "Loafers", "Derbies", "Boots", "Sneakers"].map((t) => `<a class="chip${t === type ? " on" : ""}" href="${link("type", t === "All" ? "" : t)}">${t}</a>`).join("")}</div>
        <div class="f-group">${usedColours.map((c) => `<a class="dot${c === colour ? " on" : ""}" title="${esc(D.colours[c].name)}" href="${link("colour", c === colour ? "" : c)}" style="background:${D.colours[c].hex}"></a>`).join("")}</div>
        <div class="f-group">${SIZES.map((s) => `<a class="chip sm${s === size ? " on" : ""}" href="${link("size", s === size ? "" : s)}">${s}</a>`).join("")}</div>
        <div class="f-group r"><a class="chip${sort === "featured" ? " on" : ""}" href="${link("sort", "")}">Featured</a><a class="chip${sort === "asc" ? " on" : ""}" href="${link("sort", "asc")}">Price ↑</a><a class="chip${sort === "desc" ? " on" : ""}" href="${link("sort", "desc")}">Price ↓</a></div>
      </div>
      <div class="plp-grid">${list.map(card).join("") || '<p class="empty">Nothing matches these filters.</p>'}</div></section>`;
  }
  const pdpState = { colour: null, size: null, open: "details" };
  function pdp(code) {
    const p = product(code);
    if (!p) return `<p class="empty">Unknown product.</p>`;
    if (pdpState.code !== code) Object.assign(pdpState, { code, colour: D.photos[code].colour, size: null });
    const c = pdpState.colour, ph = photos(code, c);
    const sizes = SIZES.map((s) => {
      const st = stockOf(`VLC-${code}-${c}-${s}`), out = st.EU + st.US === 0;
      return `<button class="size${pdpState.size === s ? " on" : ""}" data-size="${s}" ${out ? "disabled" : ""}>${s}</button>`;
    }).join("");
    let avail = "Select your size";
    if (pdpState.size) {
      const st = stockOf(`VLC-${code}-${c}-${pdpState.size}`);
      avail = st.EU > 10 ? "Available · ships from Europe in 2 days" : st.EU > 0 ? `Only ${st.EU} left in Europe` : "Ships from our US warehouse";
    }
    const acc = (k, t, body) => `<div class="acc${pdpState.open === k ? " open" : ""}"><button data-acc="${k}">${t}<span>${pdpState.open === k ? "−" : "+"}</span></button><div class="acc-b">${body}</div></div>`;
    return `<section class="pdp"><div class="pdp-media">${ph.list.map((n, i) => `<figure>${img(n, `Veloce ${p.name}`, "(max-width: 900px) 100vw, 60vw")}${i === 0 && ph.shownIn ? `<figcaption>Shown in ${esc(ph.shownIn)}</figcaption>` : ""}</figure>`).join("")}</div>
      <div class="pdp-info"><div class="pdp-sticky">
        <p class="crumb"><a href="#/collection">Collection</a> / <a href="#/collection?type=${TYPES[code]}">${TYPES[code]}</a></p>
        <h1>VELOCE ${esc(p.name).toUpperCase()}</h1><p class="pdp-type">${esc(p.type)}</p><p class="pdp-price">${eur(p.price)}</p>
        <p class="lbl">Colour <span>${esc(D.colours[c].name)}</span></p>
        <div class="sws">${p.colours.map((k) => `<button class="sw${k === c ? " on" : ""}" data-colour="${k}" style="background:${D.colours[k].hex}" aria-label="${esc(D.colours[k].name)}"></button>`).join("")}</div>
        <p class="lbl">Size (EU) <a href="#" data-noop>Size guide</a></p><div class="sizes">${sizes}</div>
        <p class="avail">${avail}</p>
        <button class="btn-black" data-add ${pdpState.size ? "" : "disabled"}>Add to bag</button>
        <p class="fine">Availability is read live from the order system the agent works in (40 locations).</p>
        ${acc("details", "Details", `<p>${esc(p.blurb)}</p><p>Made in Italy. Leather sole, hand-finished edges. Ref. VLC-${code}-${c}.</p>`)}
        ${acc("delivery", "Delivery &amp; returns", "<p>Standard delivery in 3–5 business days, express in 2. Returns within 30 days of delivery, free of charge, except personalised Atelier pieces.</p>")}
        ${acc("care", "Care", "<p>Use a soft brush and a neutral cream. Store with shoe trees in the dust bag provided.</p>")}
      </div></div></section>`;
  }
  const total = (list) => list.reduce((t, s) => t + product(sku(s).model).price, 0);
  function lines(list, removable) {
    return list.map((s, i) => { const k = sku(s); return `<div class="line"><a class="line-img" href="#/product/${k.model}">${shoe(k.model, k.colour, "120px")}</a>
      <div class="line-t"><b>VELOCE ${esc(k.product.name).toUpperCase()}</b><span>${esc(k.colourName)} · EU ${k.size}</span><span>${esc(s)}</span>
      ${removable ? `<button class="link" data-remove="${i}">Remove</button>` : ""}</div><div class="line-p">${eur(k.product.price)}</div></div>`; }).join("");
  }
  function bag() {
    if (!store.bag.length) return `<section class="narrow"><h1 class="pt">Your bag</h1><p class="empty">Your bag is empty.</p><a class="btn-black inline" href="#/collection">Discover the collection</a></section>`;
    return `<section class="bag"><div><h1 class="pt">Your bag</h1>${lines(store.bag, true)}</div>
      <aside class="sum"><p class="h">Order summary</p><div class="row"><span>Subtotal</span><span>${eur(total(store.bag))}</span></div>
      <div class="row"><span>Delivery</span><span>Calculated at checkout</span></div><div class="row tot"><span>Total</span><span>${eur(total(store.bag))}</span></div>
      <a class="btn-black" href="#/checkout">Checkout</a><p class="fine">Signed in as ${esc(D.personas.elise.first)} ${esc(D.personas.elise.last)} (demo account).</p></aside></section>`;
  }

  // ---------------------------------------------------------------- checkout
  const co = { step: 1, delivery: "express", paying: false };
  function checkout() {
    if (!store.bag.length) { location.hash = "#/bag"; return ""; }
    const e = D.personas.elise, ship = co.delivery === "express" ? 0 : 0;
    const step = (n, title, body, summary) => `<div class="co-step${co.step === n ? " on" : co.step > n ? " done" : ""}">
      <div class="co-h"><span>${n}</span><b>${title}</b>${co.step > n ? `<button class="link" data-step="${n}">Edit</button>` : ""}</div>
      ${co.step === n ? `<div class="co-b">${body}</div>` : co.step > n ? `<p class="co-sum">${summary}</p>` : ""}</div>`;
    const s1 = `<div class="grid2"><label>First name<input value="${esc(e.first)}"></label><label>Last name<input value="${esc(e.last)}"></label></div>
      <label>Email<input value="${esc(e.email)}"></label><label>Address<input value="12 rue de Grenelle"></label>
      <div class="grid2"><label>Postcode<input value="75007"></label><label>City<input value="${esc(e.city)}"></label></div>
      <button class="btn-black" data-next="2">Continue to delivery</button>`;
    const s2 = `<label class="radio${co.delivery === "standard" ? " on" : ""}"><input type="radio" name="d" data-delivery="standard" ${co.delivery === "standard" ? "checked" : ""}><span><b>Standard</b> · 3–5 business days</span><span>Free</span></label>
      <label class="radio${co.delivery === "express" ? " on" : ""}"><input type="radio" name="d" data-delivery="express" ${co.delivery === "express" ? "checked" : ""}><span><b>Express</b> · 2 business days</span><span>Free for VIC clients</span></label>
      <button class="btn-black" data-next="3">Continue to payment</button>`;
    const s3 = `<div class="card-demo"><p class="fine">Demonstration card, pre-filled. Nothing you see here is sent anywhere and no payment is taken.</p>
      <label>Card number<input value="4242 4242 4242 4242" readonly></label>
      <div class="grid2"><label>Expiry<input value="12 / 29" readonly></label><label>Security code<input value="•••" readonly></label></div>
      <label>Name on card<input value="${esc(e.first)} ${esc(e.last)}" readonly></label></div>
      <button class="btn-black" data-pay>Pay ${eur(total(store.bag) + ship)}</button>`;
    return `<section class="checkout"><div><h1 class="pt">Checkout</h1>
      ${step(1, "Contact &amp; address", s1, `${esc(e.first)} ${esc(e.last)} · 12 rue de Grenelle, 75007 ${esc(e.city)}`)}
      ${step(2, "Delivery", s2, co.delivery === "express" ? "Express · 2 business days" : "Standard · 3–5 business days")}
      ${step(3, "Payment", s3, "")}</div>
      <aside class="sum"><p class="h">Your order</p>${lines(store.bag, false)}
      <div class="row"><span>Subtotal</span><span>${eur(total(store.bag))}</span></div><div class="row"><span>Delivery</span><span>Free</span></div>
      <div class="row tot"><span>Total (VAT incl.)</span><span>${eur(total(store.bag) + ship)}</span></div></aside></section>
      ${co.paying ? threeDS() : ""}`;
  }
  function threeDS() {
    const amount = eur(total(store.bag));
    if (co.paying === "auth") return `<div class="modal"><div class="tds"><div class="spinner"></div><p>Authorising ${amount}…</p></div></div>`;
    return `<div class="modal"><div class="tds"><p class="tds-bank">DEMO BANK · 3-D Secure</p><h3>Confirm your payment</h3>
      <p>Maison Veloce · ${amount}<br>Card ending 4242</p><p class="fine">A code was "sent" to your phone ending 42. This is a simulation.</p>
      <label>Verification code<input value="123 456" readonly></label><button class="btn-black" data-confirm>Confirm</button><button class="link" data-cancel>Cancel</button></div></div>`;
  }
  function placeOrder() {
    const id = `MV-${20001 + store.placed.length}`;
    const promised = co.delivery === "express" ? "2026-12-20" : "2026-12-23";
    store.placed.unshift({ id, lines: [...store.bag], delivery: co.delivery, total: total(store.bag), placed: "2026-12-18", promised });
    store.bag = []; save();
    location.hash = `#/confirmation/${id}`;
  }
  function confirmation(id) {
    const o = store.placed.find((x) => x.id === id);
    if (!o) return `<p class="empty">Unknown order.</p>`;
    const e = D.personas.elise;
    return `<section class="confirm"><p class="kicker">Thank you, ${esc(e.first)}</p><h1>Your order is confirmed.</h1>
      <p>Order <b>${esc(id)}</b> · ${o.delivery === "express" ? "Express" : "Standard"} delivery to ${esc(e.city)}, expected by <b>${date(o.promised)}</b>.</p>
      <div class="confirm-grid"><div>${lines(o.lines, false)}<div class="row tot"><span>Total paid</span><span>${eur(o.total)}</span></div></div>
      <div class="email"><p class="email-h"><span>From: Maison Veloce &lt;orders@maison-veloce.example&gt;</span><span>To: ${esc(e.email)}</span><span>Subject: Your order ${esc(id)} is confirmed</span></p>
      <div class="email-b"><p class="brand sm">MAISON VELOCE</p><p>Dear ${esc(e.first)},</p><p>Thank you for your order. Our atelier is preparing it with care. You will receive your tracking number as soon as it ships.</p>
      ${o.lines.map((s) => { const k = sku(s); return `<p class="email-l">Veloce ${esc(k.product.name)}, ${esc(k.colourName)}, EU ${k.size} <span>${eur(k.product.price)}</span></p>`; }).join("")}
      <p class="email-l tot">Total <span>${eur(o.total)}</span></p><p class="fine">Demo email, never sent.</p></div></div></div>
      <div class="confirm-cta"><a class="btn-black inline" href="#/account">Go to your account</a><a class="btn-line dark" href="#/collection">Continue shopping</a></div>
      <p class="fine">This order exists only in your browser. Your account also holds orders that went through the real agent: open them to see what happens after purchase.</p></section>`;
  }

  // ---------------------------------------------------------------- account
  function account() {
    const p = persona();
    const mine = store.persona === "elise" ? store.placed : [];
    const demo = p.runs.map((k) => runs[k]);
    const stateOf = (r) => (store.replayed[r.key] ? r.final : r.initial);
    return `<section class="acct"><div class="acct-h"><div><p class="kicker">Your account</p><h1>Hello, ${esc(p.first)}.</h1></div>
      <div class="personas"><span>Demo accounts</span>${Object.entries(D.personas).map(([k, x]) => `<button class="chip${k === store.persona ? " on" : ""}" data-persona="${k}">${esc(x.first)} · ${esc(x.city)}</button>`).join("")}</div></div>
      <div class="orders">
      ${mine.map((o) => `<a class="order-row" href="#/order/${o.id}"><div class="or-imgs">${o.lines.slice(0, 3).map((s) => { const k = sku(s); return shoe(k.model, k.colour, "80px"); }).join("")}</div>
        <div><b>${esc(o.id)}</b><span>Placed ${date(o.placed)} · ${o.lines.length} item(s) · ${eur(o.total)}</span></div>${pill("confirmed")}<span class="arrow">›</span></a>`).join("")}
      ${demo.map((r) => { const s = stateOf(r); return `<div class="order-wrap"><a class="order-row" href="#/order/${s.id}"><div class="or-imgs">${s.lines.map((l) => { const k = sku(l.sku); return shoe(k.model, k.colour, "80px"); }).join("")}</div>
        <div><b>${esc(s.id)}</b><span>Placed ${date(s.created)} · ${s.lines.length} item(s) · ${eur(s.total)}</span></div>${pill(s.status)}<span class="arrow">›</span></a>
        ${agentFlag(r.key)}</div>`; }).join("")}
      </div><p class="fine">Orders ${p.runs.map((k) => runs[k].initial.id).join(", ")} come from the synthetic order system; what happens to them below replays a recorded run of the agent.</p></section>`;
  }
  // The agent is invisible while you shop; after purchase, a discreet line says when it acted.
  const DID = {
    fulfil: "found your delayed pair in Paris and rerouted the parcel",
    track: "cancelled the pair you no longer wanted, before it shipped",
    returns: "opened your return; the refund is waiting for a supervisor",
  };
  const TODO = {
    fulfil: "a pair could not be picked in Milan. Open the order to see what it does",
    track: "open the order and ask the concierge, our agent answers",
    returns: "open the order to start a return with the concierge, our agent",
  };
  function agentFlag(key, now) {
    if (!store.replayed[key]) return `<a class="agent-flag" href="#/order/${runs[key].initial.id}"><i></i><span><b>Our order agent can help here</b> · ${TODO[key]}.</span><u>Open the order ›</u></a>`;
    return `<a class="agent-flag" href="../back-office/#/run/${key}"><i></i><span><b>${now ? "The order agent just stepped in on this order" : "The order agent stepped in on this order"}</b> · it ${DID[key]}.</span><u>See what it did in the back office ›</u></a>`;
  }
  const SCEN = {
    fulfil: { cta: "What happened to this order?", intro: "Two days after you ordered, the Milan warehouse could not find one of the pairs. Here is what you saw as a client, and what our order agent did behind the scenes.", chat: false },
    track: { cta: "Ask the concierge", intro: "Ask where your order is, or change it, in your own words.", chat: true },
    returns: { cta: "Return an item", intro: "Start a return with the concierge.", chat: true },
  };
  function parcelBlock(s) {
    return s.fulfilments.map((f, i) => {
      const ls = s.lines.filter((l) => l.fulfilment_id === f.id);
      const stage = { pending: 1, exception: 1, picked: 1, shipped: 2, delivered: 3, cancelled: -1 }[f.status] ?? 1;
      const track = stage < 0 ? '<p class="fine">Cancelled before shipping.</p>' : `<div class="trk">${["Ordered", "Preparing", "Shipped", "Delivered"].map((t, k) => `<div class="${k < stage ? "done" : k === stage ? (f.status === "exception" ? "bad" : "now") : ""}"><i></i><span>${k === stage && f.status === "exception" ? "Delayed" : t}</span></div>`).join("")}</div>`;
      return `<div class="parcel"><div class="parcel-h"><b>Parcel ${s.fulfilments.length > 1 ? i + 1 : ""}</b><span>Ships from ${esc(A.place(f.location_id, f.location_name))}</span>${pill(f.status)}</div>${track}
        ${f.tracking ? `<p class="fine">${esc(f.carrier)} · tracking ${esc(f.tracking)}</p>` : ""}
        ${ls.map((l) => { const k = sku(l.sku); return `<div class="line"><div class="line-img">${shoe(k.model, k.colour, "120px")}</div><div class="line-t"><b>VELOCE ${esc(k.product.name).toUpperCase()}</b><span>${esc(k.colourName)} · EU ${k.size}</span></div><div class="line-p">${pill(l.status)}</div></div>`; }).join("")}</div>`;
    }).join("") + [...s.returns.map((x) => `<div class="xrow"><span>Return ${esc(x.id)}</span>${pill(x.status)}</div>`), ...s.refunds.map((x) => `<div class="xrow"><span>Refund ${eur(x.amount_eur)}</span>${pill(x.status)}</div>`)].join("");
  }
  function orderPage(id) {
    const mine = store.placed.find((o) => o.id === id);
    if (mine) return `<section class="od"><p class="crumb"><a href="#/account">Account</a> / ${esc(id)}</p><h1 class="pt">Order ${esc(id)}</h1>
      <p>Placed ${date(mine.placed)} · ${mine.delivery} delivery · expected by ${date(mine.promised)}</p>${lines(mine.lines, false)}
      <p class="fine">This order was placed in your browser only. It never reached the order system, so the agent has nothing to do with it: open one of the demo orders in your account to see the agent at work.</p></section>`;
    const r = Object.values(runs).find((x) => x.initial.id === id);
    if (!r) return `<p class="empty">Unknown order.</p>`;
    const sc = SCEN[r.key], done = store.replayed[r.key], s = done ? r.final : r.initial;
    return `<section class="od"><p class="crumb"><a href="#/account">Account</a> / ${esc(id)}</p>${done ? agentFlag(r.key, true) : ""}
      <div class="od-grid"><div><h1 class="pt">Order ${esc(id)}</h1><p>Placed ${date(s.created)} · ${esc(s.method)} delivery to ${esc(s.city)} · promised by ${date(s.promised)}</p>
        <div id="od-state">${parcelBlock(s)}</div></div>
      <aside class="od-side"><p class="kicker">${sc.chat ? "Concierge" : "Behind the scenes"}</p><p>${sc.intro}</p>
        ${sc.chat ? `<button class="btn-black" data-chat="${r.key}">${sc.cta}</button>` : `<button class="btn-black" data-story="${r.key}">${done ? "Replay" : "Show me"}</button><div id="story"></div>`}
        <a class="link-arrow" href="../back-office/#/run/${r.key}">See this order in the back office ›</a></aside></div></section>`;
  }
  // Client-side view of the ops run: a status timeline, not the agent's internals.
  function playStory(key) {
    const r = runs[key], box = document.getElementById("story"), st = document.getElementById("od-state");
    box.innerHTML = `<ol class="story"><li class="bad">Milan warehouse: one pair can't be found. Your order is flagged.</li></ol>`;
    st.innerHTML = parcelBlock(r.initial);
    const items = [
      [1400, "Our order agent picks it up and checks 40 locations for the missing pair."],
      [2800, "It finds both pairs in our Paris boutique and moves your parcel there, keeping one parcel."],
    ];
    items.forEach(([t, txt], i) => setTimeout(() => {
      box.querySelector(".story").insertAdjacentHTML("beforeend", `<li>${txt}</li>`);
      if (i === items.length - 1) {
        st.innerHTML = parcelBlock(r.final);
        st.classList.add("flash");
        box.querySelector(".story").insertAdjacentHTML("beforeend", `<li class="ok">Back on track: delivery expected ${date((r.steps.find((x) => x.call && x.call.name === "reroute_fulfilment") || {}).result?.result?.estimated_delivery)}, before the promised ${date(r.initial.promised)}.</li>`);
        store.replayed[key] = true; save();
        if (!document.querySelector(".od .agent-flag")) document.querySelector(".od .crumb").insertAdjacentHTML("afterend", agentFlag(key, true));
      }
    }, t));
  }

  // ---------------------------------------------------------------- concierge drawer (replay)
  function openChat(key) {
    const r = runs[key];
    const el = document.createElement("div");
    el.className = "drawer-wrap";
    el.innerHTML = `<div class="drawer"><div class="dr-h"><div><b>Concierge</b><span>Recorded conversation · ${esc(A.modelName(r.start.model))}</span></div><button class="link" data-close>Close</button></div>
      <div class="dr-b"><p class="fine center">You are ${esc(persona().first)}. Send the message below to replay what happened when a client wrote it to the real agent.</p></div>
      <div class="dr-f"><div class="suggest">${esc(r.request)}</div><button class="btn-black" data-send>Send</button></div></div>`;
    document.body.appendChild(el);
    el.addEventListener("click", (ev) => {
      if (ev.target === el || ev.target.closest("[data-close]")) { el.remove(); render(); }
      if (ev.target.closest("[data-send]")) replayChat(r, el);
    });
  }
  function replayChat(r, el) {
    const body = el.querySelector(".dr-b"), foot = el.querySelector(".dr-f");
    foot.innerHTML = "";
    body.insertAdjacentHTML("beforeend", `<div class="msg me">${esc(r.request)}</div><div class="activity"></div><div class="msg them typing"><i></i><i></i><i></i></div>`);
    const act = body.querySelector(".activity");
    const verbs = r.steps.filter((s) => s.kind === "tool");
    verbs.forEach((s, i) => setTimeout(() => {
      act.insertAdjacentHTML("beforeend", `<p class="${s.tone}">${s.tone === "guard" ? "Held for approval: " : ""}${s.title}</p>`);
      body.scrollTop = body.scrollHeight;
    }, 700 + i * 750));
    setTimeout(() => {
      body.querySelector(".typing").remove();
      body.insertAdjacentHTML("beforeend", `<div class="msg them">${A.md(r.answer)}</div>
        <p class="fine center">Replayed from a real run: ${r.end.tool_calls} actions in ${(r.end.latency_ms / 1000).toFixed(0)} s. <a href="../back-office/#/run/${r.key}">Open it in the back office ›</a></p>`);
      body.scrollTop = body.scrollHeight;
      store.replayed[r.key] = true; save();
    }, 900 + verbs.length * 750);
  }

  // ---------------------------------------------------------------- router & events
  function render() {
    const [path, qs] = (location.hash.slice(1) || "/").split("?");
    const parts = path.split("/").filter(Boolean), q = new URLSearchParams(qs || "");
    let main;
    if (!parts.length) main = landing();
    else if (parts[0] === "collection") main = collection(q);
    else if (parts[0] === "product") main = pdp(parts[1]);
    else if (parts[0] === "bag") main = bag();
    else if (parts[0] === "checkout") main = checkout();
    else if (parts[0] === "confirmation") main = confirmation(parts[1]);
    else if (parts[0] === "account") main = account();
    else if (parts[0] === "order") main = orderPage(parts[1]);
    else main = landing();
    app.innerHTML = header() + `<main class="bm">${main}</main>` + footer();
  }
  window.addEventListener("hashchange", () => { co.step = 1; co.paying = false; render(); scrollTo(0, 0); });
  app.addEventListener("click", (ev) => {
    const b = ev.target.closest("button, [data-noop]");
    if (!b) return;
    const d = b.dataset;
    if ("noop" in d) { ev.preventDefault(); return; }
    if (d.colour) { pdpState.colour = d.colour; pdpState.size = null; }
    if (d.size) pdpState.size = d.size;
    if (d.acc) pdpState.open = pdpState.open === d.acc ? "" : d.acc;
    if ("add" in d) { store.bag.push(`VLC-${pdpState.code}-${pdpState.colour}-${pdpState.size}`); save(); location.hash = "#/bag"; return; }
    if (d.remove) { store.bag.splice(+d.remove, 1); save(); }
    if (d.next) co.step = +d.next;
    if (d.step) co.step = +d.step;
    if (d.delivery) co.delivery = d.delivery;
    if ("pay" in d) co.paying = "3ds";
    if ("cancel" in d) co.paying = false;
    if ("confirm" in d) { co.paying = "auth"; render(); setTimeout(() => { co.paying = false; placeOrder(); }, 1600); return; }
    if (d.persona) { store.persona = d.persona; save(); }
    if (d.chat) { openChat(d.chat); return; }
    if (d.story) { playStory(d.story); return; }
    render();
  });
  app.addEventListener("change", (ev) => { if (ev.target.dataset.delivery) { co.delivery = ev.target.dataset.delivery; render(); } });
  render();
})();
