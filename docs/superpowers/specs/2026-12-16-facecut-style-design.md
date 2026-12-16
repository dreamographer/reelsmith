# Face-cut collage: a house art style built from the owner's face sheet

Date: 16 Dec 2026. Asked by the owner after the Malayalam promo reel (marketing/promo-ml/film2).

## Intent

Owners upload an expression sheet of their own character (an AI portrait or a photo set). Episodes in the new style show
that character as an ink stick figure with the real face as a cut-out paper head, acting in a paper collage on a table:
torn colour sheets, slips, ransom letters, printed photos, paper shadows, rostrum-camera pushes, grain, 24 fps feel.
The face changes with the narration (happy, sad, surprised...). It must slot into the normal flow: storyboard gate,
clips, voice, build, review, posting, restyle.

Goals: one-upload setup; faces chosen by name in the script; works with no image model and no credits; same commands
and buttons as every other style.
Non-goals: generating the face sheet (the owner brings it; the dashboard gives a prompt to make one); lip sync.
Anti-goals: a face that looks pasted (chin-cut, square bottom); a watermark cut into a face; one channel's faces
reaching another channel.

## Approaches considered

- **A. A Reelsmith film-page kit (chosen).** The style uses the existing `frames: film` route: Claude writes one page
  per episode in `storyboard/film/`, `tools/film_scenes.py` captures it with the film library's render tools. Reelsmith
  ships its own kit for the look. Everything after the storyboard is unchanged.
- B. HyperFrames, as the promo was made: would bypass Reelsmith's captions, mix, sync checks and per-scene clips, and
  add a program to every machine.
- C. Python drawing like the code styles (`tools/puppet.py`): no Node, but photo heads, paper shadows and camera
  moves are much weaker in PIL stills.

## Decisions

- **Scope of a face set: the owner decides at upload.** Channel sets live in `channels/<slug>/brand/faces/<NAME>/`,
  episode sets in `<episode>/storyboard/faces/<NAME>/`. An episode sees the channel's sets plus its own; its own win
  on a name clash. Channel faces never leave the channel (rule of 8 Dec 2026).
- **Sheet format:** a grid of expression portraits on a plain light background, labelled underneath (the layout of the
  owner's sheet: 12 expressions, 6x2). Cells are found automatically; names come from the standard order
  NEUTRAL HAPPY LAUGHING SAD ANGRY SURPRISED / CONFUSED EXCITED FEARFUL DISGUSTED TIRED WINK, or from `--names`.
- **Cutting:** colour key against each cell's own plain background (numpy, scipy, Pillow: already required), largest
  component, holes filled; then a cut along the jaw: face and hair only, no neck (owner, 17 Dec 2026; first version kept the neck); a torn
  off-white paper margin; all expressions cropped to one shared frame so swaps never jump. No new program.
- **Review:** the dashboard shows every cut face; the owner can switch any face off (a watermark, a bad crop).
  `face.json` keeps `off`. A face that is off is never used; the kit falls back to the nearest one (neutral last).
- **Kit:** `brand/examples/facecut/` (index.html, main.js starter, kit.js). `python reel.py faces kit <episode>` copies
  it into `storyboard/film/`, bakes the paper (table, torn sheets, discs, tear halves) and copies the episode's faces
  and fonts. The kit draws on a canvas, deterministic, on the page contract (`window.render(t)`).
- **Style entry:** `facecut` in `tools/art_style.py` (`frames: film`, `clips: film`, `kit: facecut`), picker card
  "Face-cut collage (your character, all code)", sample still and clip from the promo.
- **Runner prompt:** a `kit` branch in `style_prompt()`: read brand/ART-STYLE.md (facecut section) and the kit's
  README; if no face set is available, stop and tell the owner to upload one.
- **Dashboard:** a Characters panel (on the Storyboard tab when the style is facecut, and at `#/faces` for the channel):
  upload (image file, a name, "for this channel / only this episode"), the cut faces with on/off, remove (to trash).
  API: `GET /api/faces?ep=`, `POST /api/faces/upload`, `POST /api/faces/toggle`, `POST /api/faces/remove`. Upload
  bodies are base64 JSON up to 15 MB.

## Left to the builder

Exact kit API names, paper colours (the collage palette of the promo), the order of cells when a sheet is not 6x2.
