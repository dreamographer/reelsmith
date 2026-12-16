# Face-cut collage: the kit

House style `facecut`. The owner's own character (a face sheet cut by `tools/faces.py`) acts as an ink stick figure
with a real photo head, in a paper collage on a table. Read brand/ART-STYLE.md (Face-cut collage) for the look and
the rules; this file is how to draw it.

## Set up

`python reel.py faces kit <episode>` copies this folder into `storyboard/film/` and adds:

- `faces/<NAME>/<expression>.png` and `faces/index.json`: every face set the episode can use (the channel's, then the
  episode's own), only the faces the owner left switched on. `python reel.py faces list --episode <episode>` names them.
- `fonts/`: the shared and the channel's fonts, registered by `K.load()` under their names with spaces
  (NotoSerifMalayalam.ttf is `'Noto Serif Malayalam'`).
- `paper/table.jpg`, `paper/mottle.png`: the table and the paper grain.

Run it again after the owner changes faces; `kit.js` is always refreshed, `main.js` and `index.html` are kept
(`--force` resets them to the starter).

## Write the scenes

`main.js` holds one function per scene number; `t` runs 0..DUR. Keep the frame contract at its end (DUR, render,
READY after `K.load()`). Everything is drawn from `t` alone: no state kept between frames, no unseeded random.

| Call | What it draws |
|---|---|
| `K.table(g)` | the paper table, the background of every scene |
| `K.torn(g, {x, y, w, h, color, seed, rot, shape: 'disc'})` | a torn sheet of flat colour with fibre edge, cut edge and shadow; the world of a scene (night = `C.navy`, day = `C.teal`, morning = `C.mustard`); a disc for a sun or moon |
| `K.rip(g, sheetOptions, k)` | that sheet torn in two, halves pulled apart as k goes 0..1: a strong turn in the story |
| `K.figure(g, NAME, {x, y, pose, face, pop, scale, flip, alpha})` | the character, hip at (x, y), head 250 px wide at scale 1. Feet are 222 px below the hip, the top of the hair about 450 px above |
| `K.poseAt([[t, K.POSE.X, blend], ...], t)` | the pose at time t, blending between keys (STAND WAVE THINK CHEER SHRUG POINT_R POINT_L POINT_DOWN SCRATCH HOLD CHEST SIT SLUMP SAD) |
| `K.walk(pose, t, from, to)` | a walk cycle on top of a pose; returns `{pose, bob}`; move x yourself |
| `K.faceAt([[t, 'happy'], ...], t)` | the expression at t and a small `pop` on each change. A face that is switched off falls back to a close one |
| `K.slip(g, text, {x, y, rot, bg, fg, size, font})` | a paper slip with a word or a line (jobs, labels, a name) |
| `K.ransom(g, text, {x, y, size, t, at, step, seed})` | ransom letters, one slip per character, slapped one by one: the hero number or word of the episode |
| `K.photo(g, K.img(src), {x, y, w, rot})` | a real picture printed with a white border (load it first with `K.loadImages([...])` before READY) |
| `K.card(g, K.ICON.book, {x, y, size, rot, bg})` | a drawn prop on a card: book, pen, mic, bulb, tick, plane, clock, or your own SVG path in a 100 x 100 box |
| `K.slap(t, at, rot)` | how a paper piece arrives: `{on, scale, dy, rot}`; draw nothing while `on` is false |
| `K.camera(g, t, DUR, {from, to, ox, oy})` ... `g.restore()` | a slow rostrum push (or pull) over the scene |

## Directing

- One idea per scene. The figure is the subject: large, in the middle band (hip around y 830), never under 1/3 of the
  frame height. Nothing that must be read in the bottom 420 px: Reelsmith's captions go there.
- The face carries the emotion. Choose it from the narration line and change it on the word that turns it
  (`surprised` on the reveal, `sad` on the failure, `laughing` on the joke). At most one change a second.
- Act: anticipation, action, follow-through. A gesture blends in 0.25–0.4 s, then holds.
- Paper pieces arrive by `slap`, slide or drop, never by fading. Scenery stays still; the camera pushes slowly.
- Two or three colours of paper per scene, from `K.C`. Ink for the figure, mustard or ochre for the one thing that matters.
- Use the narration's own words on slips (in the channel's language and font) sparingly: a job, a number, a name.
- Check: `python reel.py storyboard <episode>` (stills) and `python reel.py film_scenes <episode> --sheet`. Look for a
  face cut off by the frame or covered by a slip, a pose that reads wrong, a scene with nothing happening.
