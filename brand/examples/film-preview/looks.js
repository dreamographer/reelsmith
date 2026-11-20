// Film-style sketches for the style picker. tools/style_preview.py writes scene.json (the topic's one drawing, as
// shapes) next to this page and captures render(k): the drawing re-made in the k-th style of ORDER below.
// These are quick sketches of each look, written for Reelsmith from the materials and colour sections of the
// Lemo-Opuscar style guides. A real episode in a film style gets its own page written from the whole guide.
// Page contract: window.READY, window.DUR, window.render(t). Deterministic: every random number is seeded.
const W = 1080, H = 1920;
const ORDER = ["shadow-puppet", "papercut-red", "paper-lantern", "paper-popup", "ink-wash", "ukiyoe", "woodcut",
  "stained-glass", "gilded-illumination", "crayon-book", "watercolor", "printed-long-take", "silhouette-rhythm", "vintage-collage"];
const out = document.getElementById("c").getContext("2d");
let S = null;

// ------------------------------------------------------------------------------------------------ helpers
function rnd(seed) {
  let a = seed >>> 0;
  return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}
function cv(w = W, h = H) { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; }
const css = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a === undefined ? (c[3] === undefined ? 1 : c[3] / 255) : a})`;
const lum = (c) => (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255;
const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
function hsl(c) {
  const r = c[0] / 255, g = c[1] / 255, b = c[2] / 255, mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, d = mx - mn;
  if (!d) return [0, 0, l];
  const s = d / (1 - Math.abs(2 * l - 1));
  const h = mx === r ? ((g - b) / d + 6) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [h * 60, s, l];
}
function fromHsl(h, s, l) {
  const c = (1 - Math.abs(2 * l - 1)) * s, x = c * (1 - Math.abs(h / 60 % 2 - 1)), m = l - c / 2;
  const [r, g, b] = h < 60 ? [c, x, 0] : h < 120 ? [x, c, 0] : h < 180 ? [0, c, x] : h < 240 ? [0, x, c] : h < 300 ? [x, 0, c] : [c, 0, x];
  return [(r + m) * 255, (g + m) * 255, (b + m) * 255];
}
const nearest = (c, pal) => pal.reduce((best, p) => { const d = (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2; return d < best[1] ? [p, d] : best; }, [pal[0], 1e9])[0];
const solid = (op) => op.c[3] >= 200;
function trace(g, op, j) {
  g.beginPath();
  if (op.k === "o") { g.ellipse(op.cx, op.cy, op.rx, op.ry, 0, 0, 7); return; }
  op.pts.forEach((p, i) => { const q = j ? j(p, i) : p; i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]); });
  if (op.k === "p") g.closePath();
}
// Draw one shape. col = css fill; edge = css outline (closed shapes only); lw = outline width.
function paint(g, op, col, edge, lw = 2, j) {
  trace(g, op, j);
  g.lineCap = g.lineJoin = "round";
  if (op.k === "l") { g.lineWidth = op.w; g.strokeStyle = col; g.stroke(); return; }
  if (col) { g.fillStyle = col; g.fill(); }
  if (edge) { g.lineWidth = lw; g.strokeStyle = edge; g.stroke(); }
}
// A layer as its own canvas. map(op) -> css colour or null (skip).
function sheet(layer, map, edge, lw) {
  const c = cv(), g = c.getContext("2d");
  for (const op of layer.ops) { const col = map(op); if (col) paint(g, op, col, op.k === "l" ? null : edge, lw); }
  return c;
}
const sil = (layer, col) => sheet(layer, (op) => solid(op) ? col : null);
function noise(seed, cell, lo = 0, hi = 255) {            // soft grey mottle, upscaled from a small random field
  const w = Math.ceil(W / cell), h = Math.ceil(H / cell), s = cv(w, h), g = s.getContext("2d"), d = g.createImageData(w, h), r = rnd(seed);
  for (let i = 0; i < w * h; i++) { const v = lo + (hi - lo) * r(); d.data.set([v, v, v, 255], i * 4); }
  g.putImageData(d, 0, 0);
  const c = cv(), q = c.getContext("2d");
  q.imageSmoothingEnabled = cell > 2; q.drawImage(s, 0, 0, W, H);
  return c;
}
function over(g, src, mode, alpha = 1) { g.save(); g.globalCompositeOperation = mode; g.globalAlpha = alpha; g.drawImage(src, 0, 0); g.restore(); }
function fibres(g, seed, n, col, len = 40) {
  const r = rnd(seed); g.save(); g.strokeStyle = col; g.lineWidth = 1;
  for (let i = 0; i < n; i++) { const x = r() * W, y = r() * H, a = r() * 6.3; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + Math.cos(a) * len, y + Math.sin(a + 1) * len, x + Math.cos(a) * len * 2, y + Math.sin(a) * len * 2); g.stroke(); }
  g.restore();
}
function vignette(g, col, a = 0.5, inner = 0.45) {
  const gr = g.createRadialGradient(W / 2, H / 2, H * inner, W / 2, H / 2, H * 0.72);
  gr.addColorStop(0, css(col, 0)); gr.addColorStop(1, css(col, a));
  g.save(); g.fillStyle = gr; g.fillRect(0, 0, W, H); g.restore();
}
function shadowed(g, src, dx, dy, blur, a) {             // a piece with its cast shadow
  g.save(); g.shadowColor = `rgba(20,12,8,${a})`; g.shadowOffsetX = dx; g.shadowOffsetY = dy; g.shadowBlur = blur; g.drawImage(src, 0, 0); g.restore();
}
function hatch(g, op, col, gap, lw, ang, seed, wob = 2) { // parallel strokes clipped to a shape
  if (op.k === "l") return;
  const r = rnd(seed); g.save(); trace(g, op); g.clip();
  g.strokeStyle = col; g.lineWidth = lw; g.lineCap = "round";
  const b = bbox(op), cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2, R = Math.hypot(b[2] - b[0], b[3] - b[1]) / 2 + 8;
  const ux = Math.cos(ang), uy = Math.sin(ang);
  for (let d = -R; d <= R; d += gap) {
    const ox = cx - uy * d, oy = cy + ux * d, k = (r() - 0.5) * wob;
    g.beginPath(); g.moveTo(ox - ux * R + k, oy - uy * R); g.lineTo(ox + ux * R - k, oy + uy * R + k); g.stroke();
  }
  g.restore();
}
function bbox(op) {
  if (op.k === "o") return [op.cx - op.rx, op.cy - op.ry, op.cx + op.rx, op.cy + op.ry];
  let a = 1e9, b = 1e9, c = -1e9, d = -1e9;
  for (const [x, y] of op.pts) { a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y); }
  return [a, b, c, d];
}
function lbox(layer) {
  let b = [1e9, 1e9, -1e9, -1e9];
  for (const op of layer.ops) { const q = bbox(op); b = [Math.min(b[0], q[0]), Math.min(b[1], q[1]), Math.max(b[2], q[2]), Math.max(b[3], q[3])]; }
  return b;
}
const figs = () => S.layers.filter((l) => !l.back && !l.light);
const backs = () => S.layers.filter((l) => l.back);
const lights = () => S.layers.filter((l) => l.light);
const skyDark = () => { const b = backs()[0]; return b ? lum(b.ops[0].c) < 0.4 : false; };
function glow(g, col, a = 1, r = 2.2) {                  // the drawing's lights (stars, flames, lit patches), additive
  g.save(); g.globalCompositeOperation = "screen";
  for (const l of lights()) for (const op of l.ops) {      // a halo is soft and faint, the light itself is crisp
    g.filter = solid(op) ? "none" : "blur(22px)"; g.globalAlpha = a * (solid(op) ? 1 : Math.min(0.5, op.c[3] / 255 * r * 0.45)); paint(g, op, css(col, 1)); }
  g.restore();
}

// ------------------------------------------------------------------------------------------------ the 14 looks
const LOOKS = {
  // leather puppets on a lamp-lit cloth: dyed translucent hide, carved holes, dark seams; light never white
  "shadow-puppet"(g) {
    const gr = g.createRadialGradient(W * 0.5, H * 0.42, 60, W * 0.5, H * 0.45, H * 0.7);
    gr.addColorStop(0, "#ffe7ae"); gr.addColorStop(0.45, "#f0a044"); gr.addColorStop(1, "#4a1f0c");
    g.fillStyle = gr; g.fillRect(0, 0, W, H);
    const hide = noise(31, 5, 150, 255), r = rnd(9);
    for (const l of S.layers.filter((x) => !x.light && !(x.back && x === backs()[0]))) {
      const far = l.back || l.depth < 0.25;
      const c = sheet(l, (op) => {
        if (!solid(op)) return null;
        const [h, s, li] = hsl(op.c);
        return css(fromHsl(h, Math.min(1, s * 1.5 + 0.25), far ? 0.5 : Math.max(0.16, Math.min(0.42, li * 0.7))), far ? 0.3 : 0.94);
      }, far ? null : "rgba(40,14,6,.9)", 3);
      const q = c.getContext("2d");
      if (!far) {                                          // carving: rows of small cut holes
        q.save(); q.globalCompositeOperation = "destination-out";
        for (const op of l.ops) { if (op.k === "l" || !solid(op)) continue; const b = bbox(op); if ((b[2] - b[0]) * (b[3] - b[1]) < 9000) continue;
          q.save(); trace(q, op); q.clip();
          for (let y = b[1] + 22; y < b[3] - 10; y += 44) for (let x = b[0] + 20 + (Math.round((y - b[1]) / 44) % 2) * 22; x < b[2] - 10; x += 44) { q.beginPath(); q.ellipse(x, y, 3, 6, 0.6, 0, 7); q.fill(); }
          q.restore(); }
        q.restore();
        q.save(); q.globalCompositeOperation = "source-atop"; q.globalAlpha = 0.45; q.globalCompositeOperation = "multiply"; q.restore();
      }
      g.save(); g.globalCompositeOperation = "multiply"; g.drawImage(c, r() * 2, r() * 2); g.restore();
    }
    over(g, hide, "multiply", 0.22);
    g.save(); g.globalAlpha = 0.07; g.strokeStyle = "#3a1a08"; g.lineWidth = 1;                 // cloth weave
    for (let y = 0; y < H; y += 4) { g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }
    for (let x = 0; x < W; x += 4) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
    g.restore();
    glow(g, [255, 236, 190], 0.9);
    vignette(g, [60, 22, 6], 0.75, 0.38);
  },

  // one sheet of red paper, hand-cut: red block, pale cut lines, sawtooth border, a tight shadow on the paper
  "papercut-red"(g) {
    g.fillStyle = "#f4ecdb"; g.fillRect(0, 0, W, H);
    over(g, noise(5, 6, 200, 255), "multiply", 0.5); fibres(g, 6, 500, "rgba(150,120,80,.14)");
    const c = cv(), q = c.getContext("2d"), red = "#c5221d";
    const m = 46;
    q.fillStyle = red; q.fillRect(m, m, W - 2 * m, H - 2 * m); q.clearRect(m + 26, m + 26, W - 2 * m - 52, H - 2 * m - 52);
    q.fillStyle = red;                                     // sawtooth inside the frame
    for (let x = m + 26; x < W - m - 26; x += 24) { for (const [y, d] of [[m + 26, 16], [H - m - 26, -16]]) { q.beginPath(); q.moveTo(x, y); q.lineTo(x + 12, y + d); q.lineTo(x + 24, y); q.fill(); } }
    for (let y = m + 26; y < H - m - 26; y += 24) { for (const [x, d] of [[m + 26, 16], [W - m - 26, -16]]) { q.beginPath(); q.moveTo(x, y); q.lineTo(x + d, y + 12); q.lineTo(x, y + 24); q.fill(); } }
    q.save(); q.beginPath(); q.rect(m + 26, m + 26, W - 2 * m - 52, H - 2 * m - 52); q.clip();
    for (const l of S.layers) {
      if (l.back) {                                        // big fields become rows of cut crescents, not a red wall
        if (l === backs()[0]) continue;
        const b = lbox(l), r = rnd(l.ops.length);
        q.fillStyle = red;
        for (let y = Math.max(b[1], 0) + 40; y < Math.min(b[3], H); y += 54) for (let x = 60 + (y % 108 ? 0 : 50); x < W - 60; x += 100) { if (r() < 0.25) continue; q.beginPath(); q.ellipse(x, y, 34, 7, 0, 0, 7); q.fill(); }
        continue;
      }
      const piece = cv(), p = piece.getContext("2d");
      for (const op of l.ops) { if (solid(op)) paint(p, op, red); }
      p.globalCompositeOperation = "destination-out";      // pale details and every seam are cut away
      for (const op of l.ops) {
        if (!solid(op) || l.light) continue;
        if (op.k === "l") { if (lum(op.c) > 0.5 || lum(op.c) < 0.2) paint(p, { ...op, w: Math.max(3, op.w * 0.5) }, "#000"); continue; }
        const b = bbox(op), small = (b[2] - b[0]) * (b[3] - b[1]) < 5200;
        if (small && lum(op.c) > 0.55) paint(p, op, "#000"); else { trace(p, op); p.lineWidth = 3.2; p.strokeStyle = "#000"; p.stroke(); }
      }
      q.drawImage(piece, 0, 0);
    }
    q.restore();
    over(c.getContext("2d"), noise(8, 3, 190, 255), "source-atop", 0.0);
    shadowed(g, c, 5, 7, 6, 0.38);
    g.save(); g.globalCompositeOperation = "multiply"; g.globalAlpha = 0.16; const t = cv(), tg = t.getContext("2d"); tg.drawImage(c, 0, 0); tg.globalCompositeOperation = "source-in"; tg.drawImage(noise(12, 4, 60, 255), 0, 0); g.drawImage(t, 0, 0); g.restore();
  },

  // a paper-cut lightbox: stacked sheets lit from behind, far sheets glowing, near sheets dark
  "paper-lantern"(g) {
    const dark = skyDark();
    const gr = g.createRadialGradient(W * 0.5, H * 0.4, 40, W * 0.5, H * 0.45, H * 0.75);
    if (dark) { gr.addColorStop(0, "#ffe9b8"); gr.addColorStop(0.3, "#f3b765"); gr.addColorStop(0.7, "#7a4a6a"); gr.addColorStop(1, "#1b1630"); }
    else { gr.addColorStop(0, "#fff6dc"); gr.addColorStop(0.4, "#ffd58a"); gr.addColorStop(1, "#b9652f"); }
    g.fillStyle = gr; g.fillRect(0, 0, W, H);
    const ls = S.layers.filter((l) => !l.light && l !== backs()[0]);
    ls.forEach((l, i) => {
      const t = Math.min(1, l.back ? 0.14 : 0.42 + l.depth * 0.58);
      const tone = mix(dark ? [246, 196, 128] : [250, 214, 150], [38, 20, 26], Math.pow(t, 0.8));
      const c = sil(l, css(tone, 1)), q = c.getContext("2d");
      q.globalCompositeOperation = "destination-out";      // pale parts are windows cut in the sheet
      if (!l.back) for (const op of l.ops) if (solid(op) && op.k !== "l" && lum(op.c) > 0.72) paint(q, op, "#000");
      q.globalCompositeOperation = "source-atop"; q.globalAlpha = 0.25; q.drawImage(noise(40 + i, 4, 120, 255), 0, 0);
      q.globalAlpha = 1;
      g.save(); g.shadowColor = "rgba(255,214,150,.55)"; g.shadowBlur = 26; g.drawImage(c, 0, 0); g.restore();   // light spilling round the sheet
      g.save(); g.shadowColor = "rgba(12,6,10,.5)"; g.shadowBlur = 14; g.shadowOffsetY = 8; g.drawImage(c, 0, 0); g.restore();
    });
    glow(g, [255, 240, 200], 1, 2.6);
    g.save(); g.filter = "blur(18px)"; g.globalCompositeOperation = "screen"; g.globalAlpha = 0.35; g.drawImage(g.canvas, 0, 0); g.restore();
    vignette(g, [10, 6, 14], 0.8, 0.36);
  },

  // a pop-up book: cut card with a brown ink line, a wide white border, grey card edge, hard shadows on the page
  "paper-popup"(g) {
    g.fillStyle = "#efe6d2"; g.fillRect(0, 0, W, H);
    const bk = backs();
    for (const l of bk) g.drawImage(sheet(l, (op) => { const [h, s, li] = hsl(op.c); return css(fromHsl(h, s * 0.75, 0.25 + li * 0.75), op.c[3] / 255); }), 0, 0);
    over(g, noise(3, 5, 205, 255), "multiply", 0.6);
    g.fillStyle = "rgba(60,40,20,.16)"; g.fillRect(0, H * 0.83, W, 5);                      // the fold of the book
    const gr = g.createLinearGradient(0, H * 0.83 - 90, 0, H * 0.83 + 90); gr.addColorStop(0, "rgba(40,25,10,0)"); gr.addColorStop(0.5, "rgba(40,25,10,.2)"); gr.addColorStop(1, "rgba(40,25,10,0)");
    g.fillStyle = gr; g.fillRect(0, H * 0.83 - 90, W, 180);
    for (const l of figs()) {
      const art = sheet(l, (op) => css(op.c), "rgba(58,36,22,.95)", 3.2);
      const card = cv(), q = card.getContext("2d");
      q.lineJoin = q.lineCap = "round";
      for (const op of l.ops) { if (!solid(op)) continue; trace(q, op); q.strokeStyle = "#fbf7ec"; q.lineWidth = (op.k === "l" ? op.w : 0) + 22; q.stroke(); if (op.k !== "l") { q.fillStyle = "#fbf7ec"; q.fill(); } }
      const edge = cv(), e = edge.getContext("2d"); e.drawImage(card, 0, 5); e.globalCompositeOperation = "source-in"; e.fillStyle = "#b9b1a2"; e.fillRect(0, 0, W, H);
      shadowed(g, edge, 10 + l.depth * 14, 16 + l.depth * 20, 10, 0.4);
      g.drawImage(card, 0, 0); g.drawImage(art, 0, 0);
    }
    glow(g, [255, 240, 200], 0.8);
    over(g, noise(4, 2, 225, 255), "multiply", 0.5);
    vignette(g, [40, 26, 12], 0.35);
  },

  // ink on rice paper: five tones of one ink, wet washes with soft edges, dry brush contours, a red seal
  "ink-wash"(g) {
    g.fillStyle = "#f2ecde"; g.fillRect(0, 0, W, H);
    over(g, noise(2, 60, 215, 255), "multiply", 0.7); fibres(g, 3, 700, "rgba(120,100,70,.12)", 30);
    const ink = (li) => li < 0.18 ? 0.9 : li < 0.33 ? 0.72 : li < 0.5 ? 0.5 : li < 0.7 ? 0.28 : 0.1;
    const r = rnd(4);
    for (const l of S.layers) {
      if (l.light) continue;
      const wash = cv(), q = wash.getContext("2d");
      if (l.back) {                                        // big fields: a few broad pale washes, the paper left open
        const b = lbox(l);
        for (let i = 0; i < 9; i++) { const y = Math.max(0, b[1]) + (Math.min(H, b[3]) - Math.max(0, b[1])) * r(); q.fillStyle = `rgba(30,30,34,${0.05 + r() * 0.07})`; q.beginPath(); q.ellipse(W * r(), y, 300 + 400 * r(), 30 + 70 * r(), 0, 0, 7); q.fill(); }
        g.save(); g.filter = "blur(26px)"; g.globalCompositeOperation = "multiply"; g.drawImage(wash, 0, 0); g.restore();
        continue;
      }
      const far = 0.45 + 0.55 * Math.min(1, l.depth / 0.6);
      for (const op of l.ops) if (solid(op)) paint(q, op, `rgba(24,24,28,${ink(lum(op.c)) * far})`);
      g.save(); g.filter = "blur(5px)"; g.globalCompositeOperation = "multiply"; g.drawImage(wash, 0, 0); g.restore();
      g.save(); g.globalCompositeOperation = "multiply"; g.globalAlpha = 0.55; g.drawImage(wash, 0, 0); g.restore();
      g.save(); g.globalCompositeOperation = "multiply"; g.lineCap = "round";                  // loaded-brush contour, breaking up
      for (const op of l.ops) { if (!solid(op) || op.k === "l") continue; const b = bbox(op); if ((b[2] - b[0]) * (b[3] - b[1]) < 2500) continue;
        g.setLineDash([30 + r() * 90, 6 + r() * 26]); g.lineDashOffset = r() * 80; g.lineWidth = 1.5 + r() * 3.5; g.strokeStyle = `rgba(18,18,22,${0.55 * far + 0.2})`; trace(g, op); g.stroke(); }
      g.restore();
    }
    g.save(); g.globalCompositeOperation = "multiply";       // lights: a ring of pale wash round bare paper
    for (const l of lights()) for (const op of l.ops) if (solid(op)) { const b = bbox(op); g.filter = "blur(6px)"; g.strokeStyle = "rgba(30,30,36,.22)"; g.lineWidth = 7; g.beginPath(); g.ellipse((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, (b[2] - b[0]) * 0.55, (b[3] - b[1]) * 0.55, 0, 0, 7); g.stroke(); g.filter = "none"; paint(g, op, "rgba(20,20,24,.75)"); }
    g.restore();
    g.fillStyle = "#b5271d"; g.fillRect(W - 150, H - 560, 62, 62); g.fillStyle = "#f2ecde"; g.fillRect(W - 138, H - 548, 14, 38); g.fillRect(W - 116, H - 548, 16, 14); g.fillRect(W - 116, H - 526, 16, 16);
    vignette(g, [120, 100, 70], 0.22);
  },

  // a woodblock print: flat blocks in a few inks, a black key line, a graded sky, woodgrain, a sheet with a border
  "ukiyoe"(g) {
    const pal = ["#1f3f6e", "#22304f", "#8fb0c0", "#c2452d", "#d9a441", "#5f7f55", "#efe3c8", "#8c8778", "#e6c9a0", "#1c1a17", "#a8623c", "#d98f8a"].map(hex);
    g.fillStyle = "#e9dcc0"; g.fillRect(0, 0, W, H);
    const m = 44, c = cv(), q = c.getContext("2d");
    q.fillStyle = "#efe3c8"; q.fillRect(0, 0, W, H);
    const sky = backs()[0];
    if (sky) {                                             // bokashi: deep at the top edge, fading out to paper
      const top = nearest(sky.ops[0].c, pal), gr = q.createLinearGradient(0, 0, 0, H * 0.45);
      gr.addColorStop(0, css(top, 1)); gr.addColorStop(0.35, css(mix(top, [143, 176, 192], 0.55), 1)); gr.addColorStop(1, "rgba(239,227,200,1)");
      q.fillStyle = gr; q.fillRect(0, 0, W, H * 0.5);
    }
    S.layers.forEach((l, i) => {
      if (l === sky) return;
      if (l.light) { for (const op of l.ops) if (solid(op)) paint(q, op, "#efe3c8", "#1c1a17", 1.6); return; }
      const blk = sheet(l, (op) => css(nearest(op.c, pal), op.c[3] / 255), l.back ? null : "#1c1a17", 2.2);
      q.drawImage(blk, (i % 3 - 1) * 1.6, (i % 2) * 1.8 - 0.9);              // each block slightly out of register
    });
    const grain = cv(), w = grain.getContext("2d"), r = rnd(21); w.fillStyle = "#fff"; w.fillRect(0, 0, W, H); w.strokeStyle = "rgba(0,0,0,.5)"; w.lineWidth = 1;
    for (let y = 0; y < H; y += 5) { w.beginPath(); for (let x = 0; x <= W; x += 40) { const yy = y + 14 * Math.sin(x / 190 + y / 260) + 5 * Math.sin(x / 47 + y / 31); x ? w.lineTo(x, yy) : w.moveTo(x, yy); } w.globalAlpha = 0.15 + r() * 0.3; w.stroke(); }
    over(q, grain, "multiply", 0.35); over(q, noise(22, 2, 205, 255), "multiply", 0.55);
    g.save(); g.beginPath(); g.rect(m, m, W - 2 * m, H - 2 * m); g.clip(); g.drawImage(c, 0, 0); g.restore();
    g.strokeStyle = "#1c1a17"; g.lineWidth = 7; g.strokeRect(m, m, W - 2 * m, H - 2 * m); g.lineWidth = 1.6; g.strokeRect(m + 12, m + 12, W - 2 * m - 24, H - 2 * m - 24);
    g.fillStyle = "#c2452d"; g.fillRect(W - m - 96, m + 34, 54, 190); g.strokeStyle = "#1c1a17"; g.lineWidth = 2; g.strokeRect(W - m - 96, m + 34, 54, 190);
    fibres(g, 23, 400, "rgba(255,250,235,.25)", 22);
  },

  // a woodcut: black ink and bare paper only; tone is the width and spacing of the cuts; white knife lines part black from black
  "woodcut"(g) {
    const paper = "#efe6cf", ink = "#16130f";
    g.fillStyle = paper; g.fillRect(0, 0, W, H);
    const c = cv(), q = c.getContext("2d"), r = rnd(71);
    q.fillStyle = ink; q.fillRect(0, 0, W, H);
    S.layers.forEach((l, li) => {
      if (l.light) return;
      l.ops.forEach((op, i) => {
        if (!solid(op)) return;
        const v = lum(op.c);
        if (op.k === "l") { paint(q, op, v > 0.42 ? paper : ink); return; }
        if (l.back) {                                      // sky and water: black, opened by long gouge sweeps
          paint(q, op, ink); const b = bbox(op), n = Math.round((b[2] - b[0]) * (b[3] - b[1]) / 9000 * (0.25 + v * 2.2));
          q.save(); trace(q, op); q.clip(); q.strokeStyle = paper; q.lineCap = "round";
          for (let k = 0; k < n; k++) { const x = b[0] + (b[2] - b[0]) * r(), y = b[1] + (b[3] - b[1]) * r(), len = 40 + r() * 130; q.lineWidth = 1.5 + r() * (2 + v * 9); q.beginPath(); q.moveTo(x, y); q.quadraticCurveTo(x + len / 2, y - 6 + r() * 12, x + len, y - 3 + r() * 6); q.stroke(); }
          q.restore(); return;
        }
        if (v < 0.3) { paint(q, op, ink, paper, 2.4); return; }
        paint(q, op, paper, ink, 2.6);
        if (v < 0.78) hatch(q, op, ink, 5 + v * 16, v < 0.5 ? 3.4 : 1.9, (li * 37 + i * 23) % 180 * Math.PI / 180, li * 100 + i, 3);
      });
    });
    q.save(); q.fillStyle = paper;                          // the lights are cut clean out, with rays
    for (const l of lights()) for (const op of l.ops) if (solid(op)) paint(q, op, paper);
    q.restore();
    const m = 52;
    g.save(); g.beginPath();                                // the block's ragged edge
    const e = rnd(72), pts = [];
    for (let x = m; x < W - m; x += 26) pts.push([x, m + e() * 7]);
    for (let y = m; y < H - m; y += 26) pts.push([W - m - e() * 7, y]);
    for (let x = W - m; x > m; x -= 26) pts.push([x, H - m - e() * 7]);
    for (let y = H - m; y > m; y -= 26) pts.push([m + e() * 7, y]);
    pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.closePath(); g.clip(); g.drawImage(c, 0, 0); g.restore();
    over(g, noise(73, 2, 215, 255), "multiply", 0.5);
    g.save(); g.globalCompositeOperation = "screen"; g.globalAlpha = 0.5; g.drawImage(noise(74, 3, 0, 60), 0, 0); g.restore();   // ink printed a little dry
  },

  // a church window: jewel glass in black lead, lit from behind, the light blooming over the lead
  "stained-glass"(g) {
    g.fillStyle = "#0e0c12"; g.fillRect(0, 0, W, H);
    const c = cv(), q = c.getContext("2d"), r = rnd(51), lead = "#0b090b";
    const jewel = (col, k = 1) => { const [h, s, l] = hsl(col); return fromHsl(h, Math.min(1, s * 1.35 + 0.3), Math.max(0.2, Math.min(0.66, l * 0.9 + 0.12)) * k); };
    for (const l of backs()) {                              // big fields are leaded into small quarries
      const b = lbox(l), x0 = Math.max(0, b[0]), y0 = Math.max(0, b[1]), y1 = Math.min(H, b[3]);
      q.save(); q.beginPath(); for (const op of l.ops) if (solid(op) && op.k === "p") { op.pts.forEach((p, i) => i ? q.lineTo(p[0], p[1]) : q.moveTo(p[0], p[1])); q.closePath(); } q.clip();
      const base = l.ops[0].c;
      for (let y = y0 - 60; y < y1; y += 96) for (let x = x0 - 60 + ((y / 96 | 0) % 2) * 48; x < W; x += 96) {
        q.beginPath(); q.moveTo(x + 48, y); q.lineTo(x + 96, y + 60); q.lineTo(x + 48, y + 120); q.lineTo(x, y + 60); q.closePath();
        q.fillStyle = css(jewel(base, 0.8 + r() * 0.5), 1); q.fill(); q.strokeStyle = lead; q.lineWidth = 4; q.stroke();
      }
      q.restore();
    }
    for (const l of figs()) for (const op of l.ops) { if (!solid(op)) continue; if (op.k === "l") { paint(q, op, css(jewel(op.c), 1)); continue; } paint(q, op, css(jewel(op.c, 0.85 + r() * 0.3), 1), lead, 5.5); }
    for (const l of lights()) for (const op of l.ops) if (solid(op)) paint(q, op, "#fff3c4", lead, 3);
    const streak = cv(), sg = streak.getContext("2d"); sg.fillStyle = "#fff"; sg.fillRect(0, 0, W, H);
    for (let i = 0; i < 900; i++) { sg.strokeStyle = `rgba(0,0,0,${0.05 + r() * 0.16})`; sg.lineWidth = 1 + r() * 5; const x = r() * W, y = r() * H, a = -0.5 + r(); sg.beginPath(); sg.moveTo(x, y); sg.lineTo(x + Math.cos(a) * 150, y + Math.sin(a) * 150); sg.stroke(); }
    over(q, streak, "multiply", 0.7);
    const bl = q.createRadialGradient(W * 0.5, H * 0.4, 80, W * 0.5, H * 0.45, H * 0.7); bl.addColorStop(0, "rgba(255,244,214,.55)"); bl.addColorStop(1, "rgba(0,0,0,.45)");
    q.save(); q.globalCompositeOperation = "overlay"; q.fillStyle = bl; q.fillRect(0, 0, W, H); q.restore();
    g.save(); g.beginPath(); const m = 70, sh = 330;        // a pointed arch in the stone
    g.moveTo(m, H - m); g.lineTo(m, sh); g.quadraticCurveTo(m + 20, m + 30, W / 2, m - 10); g.quadraticCurveTo(W - m - 20, m + 30, W - m, sh); g.lineTo(W - m, H - m); g.closePath();
    g.clip(); g.drawImage(c, 0, 0);
    g.strokeStyle = lead; g.lineWidth = 9; for (const y of [H * 0.34, H * 0.67]) { g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }   // iron bars
    g.restore();
    g.save(); g.filter = "blur(14px)"; g.globalCompositeOperation = "screen"; g.globalAlpha = 0.5; g.drawImage(g.canvas, 0, 0); g.restore();
  },

  // a manuscript miniature: flat pigments with a darker rim and an ink line, burnished gold leaf, a border on vellum
  "gilded-illumination"(g) {
    const pal = ["#1f3a8a", "#16285c", "#c8321f", "#2f7a5a", "#f3ecd8", "#c9788a", "#c9952f", "#7a3b24", "#e3c19a", "#221a16", "#5d7fb0", "#8a2a3c"].map(hex);
    g.fillStyle = "#e7d9ba"; g.fillRect(0, 0, W, H);
    over(g, noise(81, 40, 205, 255), "multiply", 0.7);
    const leaf = cv(), lg = leaf.getContext("2d"), r = rnd(82);
    for (let y = 0; y < H; y += 54) for (let x = 0; x < W; x += 54) { const t = r(); lg.fillStyle = css(mix([196, 142, 44], [250, 214, 120], t), 1); lg.fillRect(x, y, 54, 54); lg.fillStyle = "rgba(90,50,10,.35)"; lg.fillRect(x, y, 54, 1.5); lg.fillRect(x, y, 1.5, 54); lg.fillStyle = "rgba(255,246,200,.5)"; lg.fillRect(x + 2, y + 2, 52, 1.5); }
    for (let i = 0; i < 900; i++) { lg.fillStyle = r() < 0.3 ? "rgba(150,50,30,.5)" : "rgba(255,250,220,.6)"; lg.fillRect(r() * W, r() * H, 2, 2); }
    const gold = (q, op, lw = 2) => { q.save(); trace(q, op); if (op.k === "l") { q.lineWidth = op.w; q.strokeStyle = q.createPattern(leaf, "repeat"); q.lineCap = "round"; q.stroke(); } else { q.fillStyle = q.createPattern(leaf, "repeat"); q.fill(); q.strokeStyle = "#3a2410"; q.lineWidth = lw; q.stroke(); } q.restore(); };
    const isGold = (c) => { const [h, s, l] = hsl(c); return h > 28 && h < 62 && s > 0.45 && l > 0.42; };
    const c = cv(), q = c.getContext("2d");
    S.layers.forEach((l) => {
      if (l.light) { for (const op of l.ops) if (solid(op)) gold(q, op, 1.5); return; }
      for (const op of l.ops) {
        if (!solid(op)) { continue; }
        if (isGold(op.c)) { gold(q, op); continue; }
        const p = nearest(op.c, pal);
        if (op.k === "l") { paint(q, op, css(p, 1)); continue; }
        paint(q, op, css(p, 1));
        if (!l.back) { q.save(); trace(q, op); q.clip(); q.lineWidth = 9; q.strokeStyle = css(mix(p, [20, 14, 10], 0.38), 1); q.stroke(); q.restore(); paint(q, op, null, "#221a16", 1.8); }
      }
      if (l.back && l === backs()[0] && lum(l.ops[0].c) < 0.4) {       // a diapered night: rows of gold dots
        q.save(); q.fillStyle = q.createPattern(leaf, "repeat"); for (let y = 150; y < H * 0.36; y += 62) for (let x = 130 + (y / 62 | 0) % 2 * 31; x < W - 110; x += 62) { q.beginPath(); q.arc(x, y, 3.4, 0, 7); q.fill(); } q.restore();
      }
    });
    for (const l of figs()) for (const op of l.ops) { if (!solid(op) || op.k === "l") continue; const b = bbox(op); if ((b[2] - b[0]) * (b[3] - b[1]) < 12000) continue;   // white-lead dots inside the big shapes
      q.save(); trace(q, op); q.clip(); q.fillStyle = "rgba(250,246,232,.85)"; const y = b[1] + 0.22 * (b[3] - b[1]);
      for (let x = b[0] + 14; x < b[2] - 10; x += 22) { q.beginPath(); q.arc(x, y, 2, 0, 7); q.fill(); } q.restore(); }
    const m = 120;
    g.save(); g.beginPath(); g.rect(m, m, W - 2 * m, H - 2 * m); g.clip(); g.drawImage(c, 0, 0); g.restore();
    g.save(); g.fillStyle = g.createPattern(leaf, "repeat"); g.beginPath(); g.rect(m - 26, m - 26, W - 2 * m + 52, H - 2 * m + 52); g.rect(m, m, W - 2 * m, H - 2 * m); g.fill("evenodd"); g.restore();
    g.strokeStyle = "#3a2410"; g.lineWidth = 2; g.strokeRect(m - 26, m - 26, W - 2 * m + 52, H - 2 * m + 52); g.strokeRect(m, m, W - 2 * m, H - 2 * m);
    const v = rnd(83); g.lineWidth = 2.5;                    // a vine in the margin
    for (const x of [52, W - 52]) { g.strokeStyle = "#2f7a5a"; g.beginPath(); for (let y = 90; y < H - 90; y += 12) { const xx = x + 16 * Math.sin(y / 70); y === 90 ? g.moveTo(xx, y) : g.lineTo(xx, y); } g.stroke();
      for (let y = 130; y < H - 110; y += 74) { const xx = x + 16 * Math.sin(y / 70), s = v() < 0.5 ? -1 : 1; g.fillStyle = ["#c8321f", "#1f3a8a", "#c9952f"][(y / 74 | 0) % 3]; g.beginPath(); g.ellipse(xx + s * 17, y, 12, 7, s * 0.6, 0, 7); g.fill(); g.strokeStyle = "#3a2410"; g.lineWidth = 1.2; g.stroke(); g.lineWidth = 2.5; } }
    const sh = g.createLinearGradient(0, 0, W, H); sh.addColorStop(0.3, "rgba(255,255,255,0)"); sh.addColorStop(0.45, "rgba(255,250,220,.22)"); sh.addColorStop(0.6, "rgba(255,255,255,0)");
    g.fillStyle = sh; g.fillRect(0, 0, W, H);
    vignette(g, [90, 60, 30], 0.3);
  },

  // a child's crayon picture book: zig-zag hatching with gaps, wax catching the paper's tooth, a heavy wobbly outline
  "crayon-book"(g) {
    g.fillStyle = "#f4efe3"; g.fillRect(0, 0, W, H);
    const tooth = noise(61, 2, 0, 255), r = rnd(62);
    S.layers.forEach((l, li) => {
      const c = cv(), q = c.getContext("2d");
      l.ops.forEach((op, i) => {
        if (!solid(op)) return;
        const [h, s, li2] = hsl(op.c), col = fromHsl(h, Math.min(1, s * 1.2 + 0.12), l.light ? 0.7 : Math.max(0.24, Math.min(0.8, li2 * 0.9 + 0.12)));
        if (op.k === "l") { paint(q, op, css(col, 0.95)); return; }
        const big = l.back, ang = ((li * 53 + i * 17) % 50 + 20) * Math.PI / 180;
        q.save(); q.globalAlpha = big ? 0.8 : 0.9;
        hatch(q, { ...op }, css(col, 1), big ? 11 : 7.5, big ? 13 : 7, ang, li * 91 + i, 9);
        if (big) hatch(q, op, css(col, 0.5), 21, 8, ang + 1.3, li * 97 + i, 9);
        q.restore();
        if (!big) { const j = (p) => [p[0] + (r() - 0.5) * 3, p[1] + (r() - 0.5) * 3]; q.save(); q.lineCap = q.lineJoin = "round"; q.strokeStyle = css(mix(col, [40, 26, 30], 0.6), 0.9); q.lineWidth = 4.2; trace(q, op, op.k === "o" ? null : j); q.stroke(); q.restore(); }
      });
      q.save(); q.globalCompositeOperation = "destination-out"; q.globalAlpha = 0.24; q.drawImage(tooth, 0, 0); q.restore();   // wax skips the pits of the paper
      g.drawImage(c, (r() - 0.5) * 3, (r() - 0.5) * 3);
    });
    over(g, noise(63, 3, 222, 255), "multiply", 0.6);
    vignette(g, [120, 90, 50], 0.18);
  },

  // watercolour: thin washes laid three times with shaky edges so they pool dark at the rim, paper left for the lights
  "watercolor"(g) {
    g.fillStyle = "#f6f1e4"; g.fillRect(0, 0, W, H);
    over(g, noise(91, 50, 228, 255), "multiply", 0.8); fibres(g, 92, 500, "rgba(130,110,80,.08)", 18);
    const r = rnd(93);
    g.save(); g.globalCompositeOperation = "multiply";
    S.layers.forEach((l) => {
      if (l.light) return;
      const far = l.back ? 0.5 : Math.min(1, 0.55 + l.depth * 0.75);
      if (!l.back) { g.save(); g.globalCompositeOperation = "source-over"; g.globalAlpha = 0.86; g.drawImage(sil(l, "#f6f1e4"), 0, 0); g.restore(); }   // the figure was masked: paper kept under it
      for (const op of l.ops) {
        if (!solid(op)) continue;
        const [h, s, li] = hsl(op.c), col = fromHsl(h, Math.min(1, s * 0.95 + 0.08), Math.min(0.86, 0.34 + li * 0.62));
        const amp = l.back ? 16 : 5;
        for (let k = 0; k < 3; k++) paint(g, op, css(col, 0.42 * far + 0.08), null, 0, op.k === "o" ? null : (p) => [p[0] + (r() - 0.5) * amp, p[1] + (r() - 0.5) * amp]);
        if (op.k !== "l" && !l.back) { g.lineWidth = 1.6; g.strokeStyle = css(mix(col, [40, 40, 60], 0.5), 0.3); trace(g, op); g.stroke(); }
      }
      if (l.back) { for (let i = 0; i < 16; i++) { const b = lbox(l), x = r() * W, y = Math.max(0, b[1]) + r() * (Math.min(H, b[3]) - Math.max(0, b[1])), rad = 60 + r() * 170;     // blooms in the wet wash
        const gr = g.createRadialGradient(x, y, rad * 0.5, x, y, rad); const c0 = l.ops[0].c; gr.addColorStop(0, css(c0, 0)); gr.addColorStop(0.9, css(c0, 0.07)); gr.addColorStop(1, css(c0, 0)); g.fillStyle = gr; g.fillRect(x - rad, y - rad, rad * 2, rad * 2); } }
    });
    g.restore();
    g.save(); g.filter = "blur(7px)";                        // lights: colour lifted back to the paper
    for (const l of lights()) for (const op of l.ops) paint(g, op, `rgba(255,250,232,${solid(op) ? 0.95 : op.c[3] / 255 * 0.45})`);
    g.restore();
    over(g, noise(94, 2, 205, 255), "multiply", 0.45);
    vignette(g, [120, 100, 70], 0.16);
  },

  // an engraved print: only ink and paper; one horizontal line screen whose line width is the tone; paper edges round every form
  "printed-long-take"(g) {
    const c = cv(), q = c.getContext("2d");
    q.fillStyle = "#000"; q.fillRect(0, 0, W, H);
    for (const l of S.layers) for (const op of l.ops) {
      if (!solid(op)) continue;
      const v = l.light ? 255 : Math.round(255 * Math.pow(lum(op.c), 0.7));
      paint(q, op, `rgba(${v},${v},${v},${l.light ? Math.min(1, op.c[3] / 255 * 1.6) : 1})`, l.back || l.light || op.k === "l" ? null : "#fff", 3);
    }
    const src = q.getImageData(0, 0, W, H).data, im = g.createImageData(W, H), d = im.data, pitch = 9;
    const P = [240, 233, 216], K = [20, 18, 22];
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = (y * W + x) * 4, tone = src[i] / 255;
      const wob = 1.2 * Math.sin(x / 90 + y / 300);
      const dist = Math.abs(((y + wob) % pitch) - pitch / 2) / (pitch / 2);      // 0 on the line's centre
      const paper = tone > 0.93 ? 1 : tone < 0.05 ? 0 : (dist > 1 - tone ? 1 : 0);
      const a = tone > 0.93 || tone < 0.05 ? paper : Math.min(1, Math.max(0, (dist - (1 - tone)) * 3 + 0.5));
      d[i] = K[0] + (P[0] - K[0]) * a; d[i + 1] = K[1] + (P[1] - K[1]) * a; d[i + 2] = K[2] + (P[2] - K[2]) * a; d[i + 3] = 255;
    }
    g.putImageData(im, 0, 0);
    over(g, noise(111, 2, 215, 255), "multiply", 0.5);
    g.strokeStyle = "#f0e9d8"; g.lineWidth = 60; g.strokeRect(0, 0, W, H); g.strokeStyle = "#141216"; g.lineWidth = 3; g.strokeRect(34, 34, W - 68, H - 68);
  },

  // silhouettes against a burning sky over water: black figures, a huge sun, rim light, reflections, a glitter path
  "silhouette-rhythm"(g) {
    const fb = figs().filter((l) => l.depth < 0.95).map(lbox), wl = Math.min(H * 0.8, Math.max(H * 0.5, ...fb.map((b) => Math.min(b[3], H))));
    const sky = g.createLinearGradient(0, 0, 0, wl); sky.addColorStop(0, "#3a1d5c"); sky.addColorStop(0.35, "#a52a5e"); sky.addColorStop(0.7, "#ee6a2c"); sky.addColorStop(1, "#ffd27a");
    g.fillStyle = sky; g.fillRect(0, 0, W, wl);
    const sx = W * 0.5, sy = wl - 300, r = rnd(121);
    let gr = g.createRadialGradient(sx, sy, 60, sx, sy, 800); gr.addColorStop(0, "rgba(255,244,200,.95)"); gr.addColorStop(0.25, "rgba(255,200,110,.5)"); gr.addColorStop(1, "rgba(255,160,80,0)");
    g.fillStyle = gr; g.fillRect(0, 0, W, wl);
    g.fillStyle = "#fff6d8"; g.beginPath(); g.arc(sx, sy, 210, 0, 7); g.fill();
    g.fillStyle = "rgba(90,30,70,.35)"; for (let i = 0; i < 9; i++) { const y = 120 + r() * (wl - 560); g.beginPath(); g.ellipse(r() * W, y, 180 + r() * 260, 9 + r() * 12, 0, 0, 7); g.fill(); }
    const water = g.createLinearGradient(0, wl, 0, H); water.addColorStop(0, "#f2a24c"); water.addColorStop(0.35, "#a8415a"); water.addColorStop(1, "#1d0f2e");
    g.fillStyle = water; g.fillRect(0, wl, W, H - wl);
    for (let y = wl + 6; y < H; y += 9 + (y - wl) * 0.03) { const w = 120 + (y - wl) * 0.5 * (0.5 + r()); g.fillStyle = `rgba(255,236,170,${0.75 * (1 - (y - wl) / (H - wl))})`; g.fillRect(sx - w / 2 + (r() - 0.5) * 60, y, w, 3); }
    const c = cv(), q = c.getContext("2d");
    for (const l of figs()) q.drawImage(sil(l, "#0b0610"), 0, 0);
    const rim = cv(), rg = rim.getContext("2d"); rg.drawImage(c, 0, 0); rg.globalCompositeOperation = "source-in"; rg.fillStyle = "#ffcf7a"; rg.fillRect(0, 0, W, H); rg.globalCompositeOperation = "destination-out"; rg.drawImage(c, 0, 5); rg.drawImage(c, 3, 3);
    const refl = cv(), fg = refl.getContext("2d");
    for (let y = 0; y < H - wl; y += 4) fg.drawImage(c, 0, wl - y - 4, W, 4, 7 * Math.sin(y / 17) * (y / 300 + 0.3), wl + y, W, 4);
    g.save(); g.globalAlpha = 0.5; g.drawImage(refl, 0, 0); g.restore();
    g.save(); g.shadowColor = "rgba(255,190,110,.6)"; g.shadowBlur = 30; g.drawImage(c, 0, 0); g.restore();
    g.drawImage(rim, 0, 0);
    glow(g, [255, 240, 200], 0.7);
    over(g, noise(122, 2, 215, 255), "multiply", 0.35);
    vignette(g, [20, 6, 30], 0.55);
  },

  // a vintage collage: sepia engraving cut-outs on cream card with a white margin, torn colour papers, halftone, old paper
  "vintage-collage"(g) {
    g.fillStyle = "#e8dcc2"; g.fillRect(0, 0, W, H);
    over(g, noise(101, 70, 200, 255), "multiply", 0.8); fibres(g, 102, 600, "rgba(120,90,50,.13)", 26);
    const r = rnd(103), papers = ["#5c8a8a", "#c9a23f", "#b4573a", "#7d8c5a"].map(hex);
    backs().forEach((l, i) => {                              // big fields: sheets of torn colour paper with a fibre fringe
      const b = lbox(l), y0 = Math.max(40, b[1] + 30), y1 = Math.min(H - 60, b[3] - 20), c = cv(), q = c.getContext("2d");
      const edge = (off) => { q.beginPath(); for (let x = 30; x <= W - 30; x += 14) { const y = y0 + off + 9 * r(); x === 30 ? q.moveTo(x, y) : q.lineTo(x, y); } for (let x = W - 30; x >= 30; x -= 14) q.lineTo(x, y1 - off - 9 * r()); q.closePath(); };
      q.fillStyle = "#f6f0e0"; edge(-6); q.fill(); q.fillStyle = css(mix(papers[i % 4], l.ops[0].c, 0.35), 1); edge(0); q.fill();
      q.save(); q.globalCompositeOperation = "source-atop"; q.fillStyle = "rgba(20,14,10,.2)"; for (let y = y0; y < y1; y += 9) for (let x = 30 + (y % 18 ? 0 : 4.5); x < W; x += 9) { q.beginPath(); q.arc(x, y, 1.9, 0, 7); q.fill(); } q.restore();   // halftone
      shadowed(g, c, 4, 6, 7, 0.3);
    });
    const tint = (c) => { const [h, s, l] = hsl(c); return s > 0.6 && l > 0.3 && l < 0.7 && (h < 50 || h > 330); };
    for (const l of figs()) {
      const art = cv(), q = art.getContext("2d");
      l.ops.forEach((op, i) => {
        if (!solid(op)) return;
        const v = lum(op.c);
        if (op.k === "l") { paint(q, op, v > 0.28 ? "#e6d9bd" : "#3a281c"); return; }
        if (tint(op.c)) { paint(q, op, css(nearest(op.c, ["#b8862c", "#c9a23f", "#a6402c"].map(hex)), 1), "#3a281c", 1.6); return; }   // hand-colour, flat
        paint(q, op, "#f1e8d2", "#3a281c", 1.8);
        if (v < 0.8) hatch(q, op, "#3a281c", 3.2 + v * 9, 1.1 + (1 - v) * 1.3, 0.6, i, 1);
        if (v < 0.35) hatch(q, op, "#3a281c", 4 + v * 10, 1.2, -0.7, i + 7, 1);
      });
      const card = cv(), k = card.getContext("2d"); k.lineJoin = k.lineCap = "round";
      for (const op of l.ops) { if (!solid(op)) continue; trace(k, op); k.strokeStyle = "#f6f0e0"; k.lineWidth = (op.k === "l" ? op.w : 0) + 16; k.stroke(); if (op.k !== "l") { k.fillStyle = "#f6f0e0"; k.fill(); } }
      const under = cv(), u = under.getContext("2d"); u.drawImage(card, 3, 4); u.globalCompositeOperation = "source-in"; u.fillStyle = "#a89878"; u.fillRect(0, 0, W, H);
      shadowed(g, under, 5 + l.depth * 8, 8 + l.depth * 10, 9, 0.38);
      g.drawImage(card, 0, 0); g.drawImage(art, 0, 0);
    }
    g.save(); g.fillStyle = "#b8862c"; for (const l of lights()) for (const op of l.ops) if (solid(op)) paint(g, op, "#c9a23f", "#3a281c", 1.5); g.restore();
    over(g, noise(104, 2, 215, 255), "multiply", 0.5);
    vignette(g, [70, 45, 20], 0.4);
  },
};

// ------------------------------------------------------------------------------------------------ page contract
window.DUR = ORDER.length;
window.render = (t) => {
  const style = new URLSearchParams(location.search).get("style") || ORDER[Math.max(0, Math.min(ORDER.length - 1, Math.round(t)))];
  const c = cv(), g = c.getContext("2d");
  g.fillStyle = "#000"; g.fillRect(0, 0, W, H);
  (LOOKS[style] || LOOKS[ORDER[0]])(g);
  out.setTransform(1, 0, 0, 1, 0, 0); out.globalAlpha = 1; out.globalCompositeOperation = "source-over"; out.filter = "none";
  out.drawImage(c, 0, 0);
};
fetch("scene.json").then((r) => r.json()).then((j) => { S = j; window.render(0); window.READY = true; });
