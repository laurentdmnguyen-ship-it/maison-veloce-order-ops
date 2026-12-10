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
