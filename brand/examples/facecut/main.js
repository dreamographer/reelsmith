// Starter for a `facecut` episode. `python reel.py faces kit <episode>` copies this folder to storyboard/film/ with the
// episode's faces, fonts and paper. Replace the scenes below with the episode's own; keep the frame contract at the end.
// One page serves every scene: index.html?scene=<n>&dur=<seconds>. Read README.md (the kit) first.
import * as K from './kit.js';

const q = new URLSearchParams(location.search);
const SCENE = +(q.get('scene') || 1);
const DUR = +(q.get('dur') || 8);
const cv = document.getElementById('c');
cv.width = K.W; cv.height = K.H;
const g = cv.getContext('2d');
const WHO = Object.keys(K.faces())[0] || 'HOST';        // the face set to use; name them explicitly in a real episode

// One function per scene; t runs 0..DUR. Times below are seconds into the scene: put the beats on the words of the
// scene's narration line (read storyboard/scenes.json "vo" and say it aloud with a timer, or use data/words.json).
const scenes = {
  // 1: on a teal sheet he walks in, waves, then has three ideas.
  1(t) {
    K.camera(g, t, DUR, { from: 1.04, to: 1.0 });
    K.table(g);
    K.torn(g, { x: 20, y: 240, w: 1040, h: 1180, color: K.C.teal, seed: 3 });
    K.torn(g, { x: -20, y: 1035, w: 1120, h: 80, color: K.C.ochre, seed: 4 });
    const w = K.walk(K.POSE.STAND, t, 0, 1.0);
    const pose = K.poseAt([[0, w.pose], [1.0, K.POSE.STAND, 0.2], [1.4, K.POSE.WAVE], [2.8, K.POSE.THINK, 0.4], [4.4, K.POSE.CHEER, 0.25]], t);
    const x = K.lerp(900, 540, K.ease.inOut(K.seg(t, 0, 1.0)));
    const f = K.faceAt([[0, 'neutral'], [1.4, 'happy'], [2.8, 'confused'], [4.0, 'surprised'], [4.4, 'excited']], t);
    const jump = t > 4.5 && t < 4.86 ? -70 * Math.sin(K.seg(t, 4.5, 4.86) * Math.PI) : 0;
    K.figure(g, WHO, { x, y: 830 + w.bob + jump, pose, face: f.face, pop: f.pop });
    [[330, 250, 4.0], [498, 205, 4.2], [666, 250, 4.4]].forEach(([bx, by, at], i) => {
      const s = K.slap(t, at, [-8, 0, 8][i]);
      if (s.on) K.card(g, K.ICON.bulb, { x: bx, y: by + s.dy, size: 120, rot: s.rot, scale: s.scale, bg: K.C.mustard });
    });
    g.restore();
  },
  // 2: the long night. He sits at a desk; job slips slap onto him one per word; a big ransom number.
  2(t) {
    K.camera(g, t, DUR, { from: 1.0, to: 1.08, ox: 480, oy: 820 });
    K.table(g);
    K.torn(g, { x: 20, y: 210, w: 1040, h: 1280, color: K.C.navy, seed: 7 });
    K.torn(g, { x: 820, y: 290, w: 190, h: 190, color: K.C.card, seed: 8, shape: 'disc' });
    K.torn(g, { x: 520, y: 790, w: 470, h: 60, color: K.C.ochre, seed: 9 });
    g.fillStyle = K.C.card; g.fillRect(700, 640, 210, 150); g.strokeStyle = K.C.ink; g.lineWidth = 10; g.strokeRect(700, 640, 210, 150);
    const pose = K.poseAt([[0, K.POSE.SIT], [4.6, K.POSE.SLUMP, 0.5]], t);
    const typing = t < 4.6 ? Math.sin(t * 18) * 12 : 0;
    K.figure(g, WHO, { x: 430, y: 870, pose: { ...pose, faL: pose.faL + typing, faR: pose.faR - typing },
      face: K.faceAt([[0, 'neutral'], [2.4, 'tired'], [4.6, 'sad']], t).face });
    const jobs = [['Research', K.C.blue, 220, 560, -6, 0.6], ['Script', K.C.peach, 430, 520, 5, 1.1], ['Voice', K.C.mint, 120, 470, 8, 1.6], ['Edit', K.C.rose, 380, 430, -4, 2.1]];
    for (const [txt, bg, x, y, rot, at] of jobs) {
      const s = K.slap(t, at, rot);
      if (s.on) K.slip(g, txt, { x, y: y + s.dy, rot: s.rot, scale: s.scale, bg, font: 'Montserrat', size: 44 });
    }
    K.ransom(g, '3 AM', { x: 120, y: 300, size: 120, t, at: 3.0, seed: 2 });
    g.restore();
  },
};

// ---- the frame contract (vendor/lemo-opuscar/core/README.md): DUR, render(t), READY. Keep this part.
window.DUR = DUR;
window.render = (t) => {
  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, K.W, K.H);
  (scenes[SCENE] || scenes[1])(K.clamp(t, 0, DUR));
};
K.load().then(() => { window.render(0); window.READY = true; });
