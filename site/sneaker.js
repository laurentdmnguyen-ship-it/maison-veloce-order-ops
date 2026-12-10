// Parametric sneaker illustrations (no image assets). Toe points right.
(function () {
  const UPPER = {
    COR: "M50 160 C48 130 56 104 78 96 C98 90 118 92 134 100 L176 116 C214 120 262 126 300 134 C340 140 362 148 366 160 Z",
    ALT: "M52 160 C50 120 52 74 62 52 C66 44 74 42 84 42 L122 42 C126 64 140 90 168 104 C214 116 268 124 304 132 C344 140 362 148 366 160 Z",
    BRE: "M50 160 C48 134 54 112 74 104 C96 98 116 98 132 104 L170 118 C214 124 266 130 304 136 C342 142 362 150 366 160 Z",
    LID: "M52 160 C50 142 58 128 80 124 C120 120 170 122 214 126 C270 132 318 138 344 146 C358 150 366 154 366 160 Z",
    VEL: "M50 160 C46 128 58 100 82 92 C104 86 124 90 140 100 L180 114 C222 120 270 126 306 134 C344 141 362 149 366 160 Z",
  };
  const LACES = { COR: [[138, 112], [196, 127]], ALT: [[120, 70], [180, 114]], BRE: [[136, 114], [196, 129]], VEL: [[144, 110], [200, 123]] };
  const HEEL = {
    ALT: "M52 160 C50 120 52 74 62 52 L84 50 C80 90 82 130 92 160 Z",
    LID: "M52 160 C50 142 58 128 80 124 L92 126 C86 136 86 150 90 160 Z",
  };
  const DEFAULT_HEEL = "M50 160 C48 132 56 106 76 98 L94 104 C86 122 86 142 90 160 Z";

  function shade(hex, pct) {
    const n = parseInt(hex.slice(1), 16);
    const f = (v) => Math.max(0, Math.min(255, Math.round(v + (pct < 0 ? v : 255 - v) * pct)));
    return "#" + [n >> 16, (n >> 8) & 255, n & 255].map((v) => f(v).toString(16).padStart(2, "0")).join("");
  }
  function lum(hex) {
    const n = parseInt(hex.slice(1), 16);
    return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
  }
  let uid = 0;
  window.sneakerSVG = function (model, hex, label) {
    const id = "g" + uid++;
    const light = lum(hex) > 0.6;
    const sole = light ? "#ffffff" : "#f3f1ec";
    const out = light ? "#d8d3ca" : "#2a2826";
    const line = light ? "rgba(0,0,0,.18)" : "rgba(255,255,255,.28)";
    const lace = light ? "#efece6" : shade(hex, 0.75);
    let laces = "";
    const L = LACES[model];
    if (L) {
      const [[x1, y1], [x2, y2]] = L;
      for (let i = 0; i < 5; i++) {
        const k = i / 4, x = x1 + (x2 - x1) * k, y = y1 + (y2 - y1) * k;
        laces += `<circle cx="${x - 6}" cy="${y + 7}" r="2.2" fill="${line}"/><circle cx="${x + 9}" cy="${y - 3}" r="2.2" fill="${line}"/>`;
        laces += `<path d="M${x - 6} ${y + 7} L${x + 9} ${y - 3}" stroke="${lace}" stroke-width="4" stroke-linecap="round"/>`;
      }
    } else {
      laces = `<path d="M150 124 L164 140 L178 125" fill="none" stroke="${line}" stroke-width="2"/>`;
    }
    const stripe = model === "COR" || model === "VEL"
      ? `<path d="M178 150 C214 128 246 122 284 124" fill="none" stroke="${light ? shade(hex, -0.25) : shade(hex, 0.35)}" stroke-width="7" stroke-linecap="round" opacity=".8"/>`
      : "";
    return `<svg viewBox="22 34 360 174" class="shoe" role="img" aria-label="${label || ""}">
<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${shade(hex, 0.12)}"/><stop offset="1" stop-color="${shade(hex, -0.12)}"/></linearGradient>
<radialGradient id="${id}s" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="rgba(0,0,0,.22)"/><stop offset="1" stop-color="rgba(0,0,0,0)"/></radialGradient></defs>
<ellipse cx="206" cy="198" rx="176" ry="10" fill="url(#${id}s)"/>
<path d="${UPPER[model]}" fill="url(#${id})"/>
<path d="${HEEL[model] || DEFAULT_HEEL}" fill="${shade(hex, -0.18)}" opacity=".55"/>
<path d="M300 134 C340 140 362 148 366 160 L290 160 C288 150 292 140 300 134 Z" fill="${shade(hex, light ? -0.06 : 0.1)}" opacity=".9"/>
${stripe}${laces}
<path d="M58 152 C150 150 260 150 358 153" fill="none" stroke="${line}" stroke-width="1.4" stroke-dasharray="4 4"/>
<path d="M42 160 L368 160 Q376 168 372 178 L40 178 Q34 168 42 160 Z" fill="${sole}"/>
<path d="M40 178 L372 178 Q374 190 360 192 L54 192 Q38 190 40 178 Z" fill="${out}"/>
<text x="96" y="146" font-size="11" font-weight="700" letter-spacing="1" fill="${line}" font-family="system-ui, sans-serif">MV</text>
</svg>`;
  };
})();
