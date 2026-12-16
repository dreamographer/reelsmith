// Face-cut collage kit (house style `facecut`). Reelsmith's own: a paper cut-out world on a table, characters as ink
// stick figures with the owner's real photo heads (faces/<NAME>/<expression>.png, cut by tools/faces.py).
// Canvas 2D, deterministic: every function draws from (arguments, t) only. Read README.md in this folder first.
//
//   import * as K from './kit.js';
//   await K.load();                                   // faces, fonts, paper: call once, then set window.READY
//   K.table(g);  K.torn(g, {x, y, w, h, color: K.C.teal, seed: 3});  K.figure(g, 'HOST', {x, y, pose, face});
//   K.slip(g, 'റിസർച്ച്', {x, y, rot: -4, bg: K.C.mustard});  K.ransom(g, '108', {x, y, size: 160, t, at: 2.1});
//
// Angles are degrees. A limb hangs straight down at 0; positive turns it clockwise on screen (a left arm swings
// out to the viewer's left). The torso stands up at 0; positive leans it to the right.

export const C = {
  paper: '#ECDFC2', card: '#F6EEDB', ink: '#221C17', ochre: '#C65F3A', teal: '#2F7F7A', mustard: '#E1AB3B',
  navy: '#22344A', blue: '#b9c6ff', peach: '#f8bd98', mint: '#a5e8bb', rose: '#f6aaa3', cut: '#B49D78', fringe: '#F6F0E2',
};
export const W = 1080, H = 1920;

// ------------------------------------------------------------------------------------------------ loading
const IMG = {};
let FACES = {};
function image(src) {
  return new Promise((ok) => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => { console.warn('optional file missing: ' + src); ok(null); }; im.src = src; });
}
export async function load() {
  FACES = await (await fetch('faces/index.json')).json();
  const jobs = [];
  for (const n in FACES) for (const e of FACES[n].expressions) jobs.push(image(`faces/${n}/${e}.png`).then((im) => { IMG[`${n}/${e}`] = im; }));
  jobs.push(image('paper/table.jpg').then((im) => { IMG.table = im; }));
  jobs.push(image('paper/mottle.png').then((im) => { IMG.mottle = im; }));
  try {
    const fonts = await (await fetch('fonts/index.json')).json();
    for (const f of fonts) {
      const raw = f.replace(/\.(ttf|otf)$/i, '').replace(/[-_](Regular|Bold)$/i, '');
      for (const fam of new Set([raw, raw.replace(/([a-z])([A-Z])/g, '$1 $2')]))   // NotoSerifMalayalam -> "Noto Serif Malayalam"
        jobs.push(new FontFace(fam, `url(fonts/${f})`).load().then((ff) => document.fonts.add(ff)).catch(() => {}));
    }
  } catch (e) { /* no fonts folder: system fonts */ }
  await Promise.all(jobs);
  await document.fonts.ready;
}
export const faces = () => FACES;
export function img(src) { return IMG[src]; }
export async function loadImages(list) { await Promise.all(list.map((s) => image(s).then((im) => { IMG[s] = im; }))); }

// ------------------------------------------------------------------------------------------------ maths
export const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const seg = (t, a, b) => clamp((t - a) / (b - a));
export const ease = {
  inOut: (x) => x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2,
  out: (x) => 1 - Math.pow(1 - x, 3), in: (x) => x * x * x,
  expo: (x) => x >= 1 ? 1 : 1 - Math.pow(2, -10 * x),
  back: (x, s = 1.7) => 1 + (s + 1) * Math.pow(x - 1, 3) + s * Math.pow(x - 1, 2),
  bounce: (x) => { const n = 7.5625, d = 2.75; if (x < 1 / d) return n * x * x; if (x < 2 / d) return n * (x -= 1.5 / d) * x + 0.75; if (x < 2.5 / d) return n * (x -= 2.25 / d) * x + 0.9375; return n * (x -= 2.625 / d) * x + 0.984375; },
};
function hash(i) { let x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }
export function rnd(seed) { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

// ------------------------------------------------------------------------------------------------ poses
// Joints: torso, head, uaL faL uaR faR (upper arm, forearm), thL shL thR shR (thigh, shin). Forearm and shin angles
// are relative to their upper bone.
export const POSE = {
  STAND: { torso: 0, head: 0, uaL: 16, faL: 6, uaR: -16, faR: -6, thL: 9, shL: -3, thR: -9, shR: 3 },
  WAVE: { torso: 0, head: 4, uaL: 16, faL: 6, uaR: -150, faR: -20, thL: 9, shL: -3, thR: -9, shR: 3 },
  THINK: { torso: 0, head: 8, uaL: 150, faL: 118, uaR: -16, faR: -6, thL: 9, shL: -3, thR: -9, shR: 3 },
  CHEER: { torso: 0, head: 0, uaL: 105, faL: 35, uaR: -105, faR: -35, thL: 12, shL: -3, thR: -12, shR: 3 },
  SHRUG: { torso: 0, head: 0, uaL: 60, faL: -70, uaR: -60, faR: 70, thL: 9, shL: -3, thR: -9, shR: 3 },
  POINT_R: { torso: 0, head: 8, uaL: 16, faL: 6, uaR: -95, faR: -10, thL: 9, shL: -3, thR: -9, shR: 3 },
  POINT_L: { torso: 0, head: -8, uaL: 95, faL: 10, uaR: -16, faR: -6, thL: 9, shL: -3, thR: -9, shR: 3 },
  POINT_DOWN: { torso: 0, head: 10, uaL: 55, faL: 20, uaR: -16, faR: -6, thL: 9, shL: -3, thR: -9, shR: 3 },
  SCRATCH: { torso: -6, head: -8, uaL: 16, faL: 6, uaR: -160, faR: -120, thL: 9, shL: -3, thR: -9, shR: 3 },
  HOLD: { torso: 0, head: 0, uaL: 16, faL: 6, uaR: -40, faR: -110, thL: 9, shL: -3, thR: -9, shR: 3 },   // a cup, a phone at chest
  CHEST: { torso: 0, head: 0, uaL: 28, faL: -112, uaR: -28, faR: 112, thL: 9, shL: -3, thR: -9, shR: 3 },   // worried, hands at chest
  SIT: { torso: 10, head: 0, uaL: -55, faL: -45, uaR: -65, faR: -35, thL: -88, shL: 88, thR: -84, shR: 84 },  // facing right, at a desk
  SLUMP: { torso: 58, head: 22, uaL: -100, faL: -60, uaR: -110, faR: -50, thL: -88, shL: 88, thR: -84, shR: 84 }, // head down on the desk
  SAD: { torso: 30, head: 18, uaL: -10, faL: -20, uaR: -20, faR: -20, thL: 9, shL: -3, thR: -9, shR: 3 },
};
const KEYS = Object.keys(POSE.STAND);
export function mix(a, b, k) { const o = {}; for (const j of KEYS) o[j] = lerp(a[j] ?? 0, b[j] ?? 0, k); return o; }

// keys: [[t, pose, blendSeconds?], ...] in time order. Each key blends from the pose before it over blendSeconds (0.35).
export function poseAt(keys, t, ez = ease.inOut) {
  let p = keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    const [tk, pk, d = 0.35] = keys[i];
    if (t < tk) break;
    p = mix(p, pk, ez(seg(t, tk, tk + d)));
  }
  return p;
}
// A walk cycle layered on a pose: legs and arms swing, the body bobs. Returns {pose, bob}.
export function walk(base, t, from, to, step = 0.24) {
  if (t < from || t > to) return { pose: base, bob: 0 };
  const ph = (t - from) / step * Math.PI, s = Math.sin(ph);
  return { pose: { ...base, thL: base.thL + 22 * s, thR: base.thR - 22 * s, shL: 6, shR: -6, uaL: base.uaL - 20 * s, uaR: base.uaR - 20 * s }, bob: -8 * Math.abs(Math.sin(ph)) };
}
// keys: [[t, 'happy'], ...]. Returns {face, pop}: pop is a small scale-up just after a change (a swap, never a morph).
export function faceAt(keys, t) {
  let f = keys[0][1], since = 99;
  for (const [tk, fk] of keys) if (t >= tk) { f = fk; since = t - tk; }
  return { face: f, pop: since < 0.16 ? 1.06 - 0.06 * ease.out(since / 0.16) : 1 };
}
// the face to draw for a set: the asked one, else a close one that is switched on, else neutral, else any
const NEAR = { laughing: ['happy', 'excited'], happy: ['laughing', 'excited'], excited: ['happy', 'surprised'], wink: ['happy', 'laughing'],
  surprised: ['excited', 'fearful'], fearful: ['surprised', 'sad'], sad: ['tired', 'neutral'], tired: ['sad', 'neutral'],
  angry: ['disgusted', 'confused'], disgusted: ['angry', 'confused'], confused: ['neutral', 'tired'] };
function faceImg(name, e) {
  const set = FACES[name]; if (!set) return null;
  for (const c of [e, ...(NEAR[e] || []), 'neutral', ...set.expressions]) if (IMG[`${name}/${c}`]) return IMG[`${name}/${c}`];
  return null;
}

// ------------------------------------------------------------------------------------------------ the figure
const L = { torso: 170, ua: 86, fa: 94, th: 106, sh: 124 };
const R = (d) => d * Math.PI / 180;
function down(a) { return [-Math.sin(R(a)), Math.cos(R(a))]; }       // a bone hanging at angle a
function bone(g, x, y, a, len, w) { const [dx, dy] = down(a); g.beginPath(); g.moveTo(x, y); g.lineTo(x + dx * len, y + dy * len); g.stroke(); return [x + dx * len, y + dy * len]; }
// figure(g, 'HOST', {x, y, pose, face, pop, scale, headScale, flip, alpha}). (x, y) is the hip. Head width 250 px at scale 1.
export function figure(g, name, o) {
  const p = o.pose || POSE.STAND, s = o.scale || 1;
  g.save(); g.globalAlpha = o.alpha ?? 1; g.translate(o.x, o.y); g.scale(o.flip ? -s : s, s);
  const limbs = (shadow) => {
    g.strokeStyle = shadow ? 'rgba(34,28,23,.16)' : C.ink; g.lineWidth = 18; g.lineCap = 'round'; g.lineJoin = 'round';
    if (shadow) g.translate(4, 6);
    let [kx, ky] = bone(g, 0, 0, p.thL, L.th); bone(g, kx, ky, p.thL + p.shL, L.sh);
    [kx, ky] = bone(g, 0, 0, p.thR, L.th); bone(g, kx, ky, p.thR + p.shR, L.sh);
    const nx = Math.sin(R(p.torso)) * L.torso, ny = -Math.cos(R(p.torso)) * L.torso;
    g.beginPath(); g.moveTo(0, 0); g.lineTo(nx, ny); g.stroke();
    const sx = nx - Math.sin(R(p.torso)) * 20, sy = ny + Math.cos(R(p.torso)) * 20;   // shoulders a little under the neck
    let [ex, ey] = bone(g, sx, sy, p.torso + p.uaL, L.ua); bone(g, ex, ey, p.torso + p.uaL + p.faL, L.fa);
    [ex, ey] = bone(g, sx, sy, p.torso + p.uaR, L.ua); bone(g, ex, ey, p.torso + p.uaR + p.faR, L.fa);
    if (shadow) g.translate(-4, -6);
    return [nx, ny];
  };
  limbs(true);
  const [nx, ny] = limbs(false);
  const im = faceImg(name, o.face || 'neutral');
  if (im) {
    const hw = 250 * (o.headScale || 1) * (o.pop || 1), hh = hw * im.height / im.width;
    g.save(); g.translate(nx, ny + 8); g.rotate(R(p.torso + p.head));
    if (o.flip) g.scale(-1, 1);                       // keep the face the right way round when the body is flipped
    g.drawImage(im, -hw / 2, -hh * 0.94, hw, hh);
    g.restore();
  }
  g.restore();
}

// ------------------------------------------------------------------------------------------------ paper
export function table(g) { if (IMG.table) g.drawImage(IMG.table, -110, -190, 1300, 2300); else { g.fillStyle = C.paper; g.fillRect(0, 0, W, H); } }

// A torn sheet of flat colour with a pale fibre edge, a darker cut edge and a soft shadow. Same seed = same tear.
export function torn(g, o) {
  const { x, y, w, h, color = C.teal, seed = 1, rot = 0, shape = 'rect', alpha = 1 } = o;
  const r = rnd(seed), pts = [];
  const jag = (n) => (r() - 0.5) * n;
  if (shape === 'disc') {
    for (let i = 0; i < 90; i++) { const a = i / 90 * Math.PI * 2, rr = w / 2 + jag(5); pts.push([w / 2 + Math.cos(a) * rr, h / 2 + Math.sin(a) * rr]); }
  } else {
    const side = (x0, y0, x1, y1, n) => { for (let i = 0; i < n; i++) { const k = i / n; pts.push([lerp(x0, x1, k) + jag(7), lerp(y0, y1, k) + jag(7)]); } };
    side(0, 0, w, 0, Math.ceil(w / 14)); side(w, 0, w, h, Math.ceil(h / 14)); side(w, h, 0, h, Math.ceil(w / 14)); side(0, h, 0, 0, Math.ceil(h / 14));
  }
  const path = (dx, dy, grow) => { g.beginPath(); pts.forEach(([px, py], i) => { const gx = (px - w / 2) * grow + w / 2 + dx, gy = (py - h / 2) * grow + h / 2 + dy; i ? g.lineTo(gx, gy) : g.moveTo(gx, gy); }); g.closePath(); };
  g.save(); g.globalAlpha = alpha; g.translate(x + w / 2, y + h / 2); g.rotate(R(rot)); g.translate(-w / 2, -h / 2);
  g.save(); g.filter = 'blur(7px)'; g.fillStyle = 'rgba(34,28,23,.30)'; path(7, 10, 1); g.fill(); g.restore();
  g.fillStyle = C.cut; path(1, 2, 1); g.fill();
  g.fillStyle = C.fringe; path(0, 0, 1 + 6 / Math.max(w, h)); g.fill();
  g.fillStyle = color; path(0, 0, 1); g.fill();
  if (IMG.mottle) { g.save(); path(0, 0, 1); g.clip(); g.globalAlpha = 0.18 * alpha; g.globalCompositeOperation = 'overlay'; g.drawImage(IMG.mottle, 0, 0, Math.max(w, 512), Math.max(h, 512)); g.restore(); }
  g.restore();
}
// A torn sheet ripped in two along a jagged vertical line; k 0..1 pulls the halves apart (the night torn away).
export function rip(g, o, k) {
  const { x, y, w, h } = o;
  for (const side of [-1, 1]) {
    g.save();
    const dx = side * ease.in(k) * 900, rot = side * ease.in(k) * 14;
    g.translate(x + w / 2 + dx, y + h / 2); g.rotate(R(rot)); g.translate(-(x + w / 2), -(y + h / 2));
    g.beginPath(); const r = rnd(99);
    g.moveTo(side < 0 ? x - 40 : x + w + 40, y - 40);
    for (let i = 0; i <= 40; i++) g.lineTo(x + w / 2 + (r() - 0.5) * 26, y - 40 + i * (h + 80) / 40);
    g.lineTo(side < 0 ? x - 40 : x + w + 40, y + h + 40); g.closePath(); g.clip();
    torn(g, o);
    g.restore();
  }
}
// A paper slip with text, sized to the text. Malayalam and other scripts use the channel's fonts (fonts/).
export function slip(g, text, o) {
  const { x, y, rot = 0, bg = C.card, fg = C.ink, size = 44, font = 'Noto Serif Malayalam, Playfair Display, serif', weight = 700, pad = 26, alpha = 1, scale = 1, center = false } = o;
  g.save(); g.globalAlpha = alpha; g.font = `${weight} ${size}px ${font}`;
  const tw = g.measureText(text).width, bw = tw + pad * 2, bh = size * 1.55;
  g.translate(x + (center ? 0 : bw / 2), y + bh / 2); g.rotate(R(rot)); g.scale(scale, scale);
  g.fillStyle = 'rgba(34,28,23,.18)'; g.fillRect(-bw / 2 + 5, -bh / 2 + 8, bw, bh);
  g.fillStyle = bg; g.fillRect(-bw / 2, -bh / 2, bw, bh);
  g.fillStyle = fg; g.textBaseline = 'middle'; g.textAlign = 'center'; g.fillText(text, 0, size * 0.06);
  g.restore();
  return { w: bw, h: bh };
}
// Ransom letters: one slip per character, rotating faces, papers and angles; each slaps in `step` seconds after the
// last, from `at`. Returns the total width.
const RF = ['Playfair Display', 'Archivo', 'Oswald', 'Montserrat', 'Anton'];
const RP = [[C.mustard, C.ink], [C.card, C.ink], [C.ink, C.card], [C.ochre, C.card], [C.teal, C.card]];
export function ransom(g, text, o) {
  const { x, y, size = 150, seed = 0, t = 99, at = 0, step = 0.11, gap = 10 } = o;
  let cx = x, k = 0;
  for (const ch of text) {
    if (ch === ' ') { cx += size * 0.35; continue; }
    const narrow = ',.:'.includes(ch), w = size * (narrow ? 0.42 : 0.78), h = size * 1.05;
    const [bg, fg] = RP[(k * 2 + seed) % RP.length], rot = [-6, 4, -3, 7, -5, 3, -7, 5][(k + seed) % 8];
    const s = slap(t, at + k * step, rot);
    if (s.on) {
      g.save(); g.translate(cx + w / 2, y + h / 2 + (k % 2) * 10 + s.dy); g.rotate(R(s.rot)); g.scale(s.scale, s.scale);
      g.fillStyle = 'rgba(34,28,23,.2)'; g.fillRect(-w / 2 + 5, -h / 2 + 8, w, h);
      g.fillStyle = bg; g.fillRect(-w / 2, -h / 2, w, h);
      g.fillStyle = fg; g.font = `800 ${size * (narrow ? 0.5 : 0.82)}px ${RF[(k + seed) % RF.length]}`; g.textAlign = 'center'; g.textBaseline = 'middle';
      g.fillText(ch, 0, size * 0.04);
      g.restore();
    }
    cx += w + gap; k++;
  }
  return cx - x;
}
// A real picture printed with a white border, pinned flat: photo(g, K.img('x.jpg'), {x, y, w, rot}).
export function photo(g, im, o) {
  if (!im) return;
  const { x, y, w, rot = 0, border = 16, alpha = 1, scale = 1 } = o, h = o.h || w * im.height / im.width;
  g.save(); g.globalAlpha = alpha; g.translate(x + w / 2, y + h / 2); g.rotate(R(rot)); g.scale(scale, scale);
  g.save(); g.filter = 'blur(8px)'; g.fillStyle = 'rgba(34,28,23,.35)'; g.fillRect(-w / 2 - border + 7, -h / 2 - border + 10, w + 2 * border, h + 2 * border); g.restore();
  g.fillStyle = C.card; g.fillRect(-w / 2 - border, -h / 2 - border, w + 2 * border, h + 2 * border);
  const ar = im.width / im.height, br = w / h; let sw = im.width, sh = im.height, sx = 0, sy = 0;
  if (ar > br) { sw = im.height * br; sx = (im.width - sw) / 2; } else { sh = im.width / br; sy = (im.height - sh) / 2; }
  g.drawImage(im, sx, sy, sw, sh, -w / 2, -h / 2, w, h);
  g.restore();
}
// A drawn prop on a card (an SVG path in ink): card(g, ICON.book, {x, y, size, rot}).
export const ICON = {
  book: 'M50 14 C36 4 16 4 6 8 L6 72 C16 68 36 68 50 78 C64 68 84 68 94 72 L94 8 C84 4 64 4 50 14 Z M50 14 L50 78',
  pen: 'M20 80 L30 56 L72 14 L86 28 L44 70 Z M20 80 L44 70',
  mic: 'M34 22 a16 16 0 0 1 32 0 L66 46 a16 16 0 0 1 -32 0 Z M20 48 C20 70 34 78 50 78 C66 78 80 70 80 48 M50 78 L50 100 M34 100 L66 100',
  bulb: 'M30 4 C14 4 6 16 6 28 C6 40 16 46 18 58 L42 58 C44 46 54 40 54 28 C54 16 46 4 30 4 Z M19 66 L41 66 M21 76 L39 76',
  tick: 'M20 52 L42 74 L84 28', plane: 'M8 48 L92 10 L66 90 L48 60 Z M48 60 L92 10', clock: 'M50 10 a40 40 0 1 1 0 80 a40 40 0 1 1 0 -80 M50 26 L50 52 L66 60',
};
export function card(g, path, o) {
  const { x, y, size = 150, rot = 0, bg = C.card, ink = C.ink, scale = 1, alpha = 1 } = o;
  g.save(); g.globalAlpha = alpha; g.translate(x + size / 2, y + size / 2); g.rotate(R(rot)); g.scale(scale, scale);
  if (bg) { g.fillStyle = 'rgba(34,28,23,.2)'; g.fillRect(-size / 2 + 5, -size / 2 + 8, size, size); g.fillStyle = bg; g.fillRect(-size / 2, -size / 2, size, size); }
  g.translate(-size * 0.36, -size * 0.36); g.scale(size * 0.0072, size * 0.0072);
  g.strokeStyle = ink; g.lineWidth = 7; g.lineCap = 'round'; g.lineJoin = 'round'; g.stroke(new Path2D(path));
  g.restore();
}

// ------------------------------------------------------------------------------------------------ motion
// A paper piece slapped down at `at`: a bigger copy high up, then down with a little settle. Use its fields:
// {on, scale, dy, rot, alpha}. Before `at` the piece is not there (on = false).
export function slap(t, at, rot = 0) {
  if (t < at) return { on: false, scale: 1, dy: 0, rot, alpha: 0 };
  const k = seg(t, at, at + 0.16), e = ease.in(k), wob = t < at + 0.28 ? Math.sin(seg(t, at + 0.16, at + 0.28) * Math.PI) * 1.5 : 0;
  return { on: true, scale: lerp(1.5, 1, e), dy: lerp(-60, 0, e), rot: lerp(rot - 8, rot, e) + wob, alpha: clamp(k * 3) };
}
// Slow rostrum push over the whole scene: call before drawing, g.restore() after. ox, oy: the point it pushes toward.
export function camera(g, t, dur, o = {}) {
  const { from = 1, to = 1.06, ox = W / 2, oy = H * 0.45 } = o, k = lerp(from, to, ease.inOut(seg(t, 0, dur)));
  g.save(); g.translate(ox, oy); g.scale(k, k); g.translate(-ox, -oy);
}
