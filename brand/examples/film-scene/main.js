// Starter for a film-style episode: one page, every scene. Opened as index.html?scene=<n>&dur=<seconds> at 1080x1920.
// The contract (vendor/lemo-opuscar/core/README.md): window.DUR, window.render(t), window.READY.
// Deterministic: no Date.now(), no unseeded Math.random(), nothing remembered between frames.
import { clamp, lerp, ss, eio, mulberry, vnoise, TAU } from '/core/lib.js';

const q = new URLSearchParams(location.search);
const SCENE = +(q.get('scene') || 1);
const DUR = +(q.get('dur') || 10);

const cv = document.getElementById('c');
const W = cv.width = innerWidth, H = cv.height = innerHeight;      // lay out from the window: 1080x1920 for a reel
const g = cv.getContext('2d');

// ---- shared pieces: draw the cast and props once here, with pose arguments, and reuse them in every scene ----
function lamp(x, y, t) {
  const f = 1 + 0.06 * Math.sin(t * 9.1) + 0.04 * vnoise(t * 7);     // flicker
  const r = g.createRadialGradient(x, y, 4, x, y, 520 * f);
  r.addColorStop(0, 'rgba(255,214,140,.95)'); r.addColorStop(.25, 'rgba(240,150,60,.45)'); r.addColorStop(1, 'rgba(60,20,8,0)');
  g.fillStyle = r; g.fillRect(0, 0, W, H);
  g.fillStyle = '#fff1c9'; g.beginPath(); g.ellipse(x, y - 14 * f, 9, 22 * f, 0, 0, TAU); g.fill();
}
function figure(x, y, lean, arm) {                                  // a seated figure; arm = raised amount 0..1
  g.save(); g.translate(x, y); g.rotate(lean);
  g.fillStyle = '#1a0e08';
  g.beginPath(); g.ellipse(0, 0, 150, 70, 0, 0, TAU); g.fill();     // crossed legs
  g.beginPath(); g.moveTo(-70, -10); g.quadraticCurveTo(-90, -210, 0, -250); g.quadraticCurveTo(90, -210, 70, -10); g.fill();
  g.beginPath(); g.arc(0, -300, 58, 0, TAU); g.fill();              // head
  g.save(); g.translate(62, -200); g.rotate(lerp(1.2, -0.9, arm));  // arm pivots at the shoulder
  g.fillRect(-16, 0, 32, 150); g.beginPath(); g.arc(0, 160, 26, 0, TAU); g.fill(); g.restore();
  g.restore();
}

// ---- scenes: one function per scene number; t runs 0..DUR ----
const scenes = {
  1(t) {
    const p = ss(t / DUR);                                          // slow push in
    g.save(); g.translate(W / 2, H * 0.62); g.scale(1 + 0.08 * p, 1 + 0.08 * p); g.translate(-W / 2, -H * 0.62);
    g.fillStyle = '#2a120a'; g.fillRect(0, 0, W, H);
    lamp(W * 0.5, H * 0.66, t);
    const raise = eio(clamp((t - DUR * 0.25) / 1.2));               // anticipation, then the arm rises
    figure(W * 0.32, H * 0.72, 0.03 * Math.sin(t * 1.3), 0);
    figure(W * 0.68, H * 0.72, -0.02 * Math.sin(t * 1.1 + 1), raise);
    g.restore();
  },
};

window.DUR = DUR;
window.render = (t) => {
  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H);
  (scenes[SCENE] || scenes[1])(clamp(t, 0, DUR));
};
window.READY = true;
