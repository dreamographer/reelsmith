# ART-STYLE.md: the art styles

Twelve styles exist. An episode uses one, set by a one-word file `eNNN/storyboard/style.txt`. The owner chooses it in the dashboard (Storyboard tab, before the storyboard is made); the list, labels, costs and how each is produced live in `tools/art_style.py` (`STYLES`, `MODES`, `INFO`). Sample pictures for the picker: `brand/style-samples/`.

| Style | Look | Frames | Clips | Needs Moda | Episode cost (10 scenes) |
|---|---|---|---|---|---|
| `flat` | flat graphic gouache, lineless cut shapes, limited palette | image model | AI image-to-video | yes | about 1,100 credits |
| `flat-coded` | the same flat frames | image model | coded motion, `tools/code_clips.py` | yes (frames) | about 110 |
| `code` | paper puppet: flat gouache cut-outs, every part its own layer | drawn in code, `tools/puppet.py` | rendered from the same code | no | 0 |
| `shadow` | shadow play: dark puppet silhouettes on a lamp-lit cloth screen | drawn in code | same | no | 0 |
| `blockprint` | hand-pulled print: four inks on cream paper, halftone mid-tones | drawn in code | same | no | 0 |
| `papercraft` | stacked cardstock: cut edges show thickness, every sheet casts a shadow | drawn in code | same | no | 0 |
| `stopmotion` | handmade paper stop-motion: torn edges, pale fibre rims, 12 pictures a second, jitter | drawn in code | same | no | 0 |
| `collage` | mixed-media collage: newsprint, black-and-white photo pieces, patterned colour paper | drawn in code | same | no | 0 |
| `origami` | folded paper: soft pastels, straight creases that catch the light | drawn in code | same | no | 0 |
| `clay` | plasticine: rounded shapes, thumb marks, soft sheen, 12 pictures a second | drawn in code | same | no | 0 |
| `caricature` | oil-paint look, exaggerated characters, real acting | image model | AI image-to-video | yes | about 1,100 |
| `storybook` | warm painterly storybook, soft cel shading | image model | AI image-to-video | yes | about 1,100 |

The dashboard lists the Moda styles only while the Moda CLI is installed and logged in; the three code styles are always there.

Tested so far (18 Nov 2026): `storybook` and `flat` on posted episodes; `flat-coded`, `caricature`, `code`, `shadow` and `blockprint` on one test scene each. Treat the untested ones as experiments: try them on a real episode and keep what performs.

`python reel.py storyboard` and `python reel.py clips` read the style and hand over to the right tool, so the dashboard buttons and the production job work the same for every style.

## Why `flat`

The first channel's owner found the storybook frames "look like plain AI dump". Soft gradients, glossy light and over-detailed faces are what every image model does by default, so the feed looks like everyone else's. A flat graphic style reads as designed, and it animates better: flat shapes hold together in image-to-video, where soft shading smears and faces drift.

Two reference images the owner shared set the direction (a chariot scene in teal and saffron, and two figures before chariots in ochre and red). They are other people's work: **direction only**. Never trace, copy a composition, or feed them to a model as a reference image.

## The `flat` rules

**Shape**
- Lineless. No outlines. A form is a flat colour shape with a crisp cut edge.
- Two or three flat tones per object, as hard angular facets. No gradients, no airbrush, no glow, no gloss, no 3D.
- Big readable silhouettes first. A scene must read as a thumbnail in black and white shapes.
- Cloth folds are flat planes. Hands and feet are simple shapes, not anatomy studies.

**Faces**
- Large almond eyes with one dark upper-lid stroke, small angular nose, tiny mouth.
- Flat skin with one shadow shape. No pores, no blush gradients, no eyelash detail.
- Expression comes from eye shape, brow angle and head tilt.

**Colour**
- Five or six colours per frame: one dominant family, one bright accent, cream and a dark for contrast.
- Light is shown with colour shapes (a sun disc, a rim shape, a lit plane), not with soft falloff.
- Depth by flat value steps: far things are one hazy tone.

Mood palettes (starting points, not a lock):

| Mood | Dominant | Accent | Neutrals |
|---|---|---|---|
| Dawn, devotion | cream `#F3E3BC`, teal `#2C6A6C` | saffron `#E8642A` | gold `#E2A531`, ink `#17242F` |
| Battle, fire | ochre `#D9A441`, maroon `#7A2A22` | vermilion `#D9431E` | cream `#F6EBD0`, brown `#3A2A24` |
| Night, forest | deep teal `#16303C`, moss `#3F6B4A` | lamp orange `#F08A2C` | moon cream `#EFE6C8` |
| Sorrow, waiting | grey-mauve `#8F8A93`, dusty blue `#6E8AA0` | one warm ochre `#D9A441` | cream `#EFE3C8` |
| Court, palace | maroon `#7A2A22`, gold `#E2A531` | peacock blue `#1F5FA8` | cream, ink |

**Texture**
- Dry-brush grain and paper speckle over the flat shapes. Slightly rough, hand-cut edges.
- Small gold pattern trims on cloth borders. Jewellery as plain gold shapes.

**Composition (9:16)**
- One strong diagonal (a flag, a path, a bow, a slope).
- One large foreground shape, characters in the middle band.
- Calm space at the top for a title, quiet bottom fifth for captions.
- Background in big masses: flat textured sky, clouds as large rounded cut shapes, crowds as silhouettes.

**Motion (clips)**
- Limited, cut-paper movement. Whole flat shapes drift: cloth, hair, flags, smoke. Blink, slow breath, dust, embers.
- Slow steady camera. The clip must not add shading, depth or detail the frame does not have.

## Writing a scene prompt for `flat`

The style block is added automatically. The scene prompt in `scenes.json` says only **what is in the frame**:

- Who (by sheet name), doing what, where, time of day.
- The one diagonal and the foreground shape, if you want to steer them.
- The mood palette in words ("teal and cream with a saffron accent").

Leave out, because they fight the style: "cinematic lighting", "golden rim light", "glow", "sparkle", "magical", "detailed", "realistic", "soft", "8k". Say "a pale sun disc behind him" instead of "backlit with golden glow".

## What does not change

The channel's respect rules (its `CHANNEL.md`) hold in every style, and so do these: no text in frames, characters stay as on the sheet. The shared prompt blocks also say "respectful and devotional" and "never show a deity idol", which suit the first channel; a channel with other needs edits `RULES` in `tools/art_style.py`.

## Direct clips (no storyboard frames)

A frame per scene is not compulsory. `tools/clips.py` makes a clip straight from the scene text when the scene's frame does not exist (`--direct` forces it), using the style's `video` block and `storyboard/characters.png` as a reference image so faces hold. Keep the sheet: without it every shot draws a new face.

- Write the scene `prompt` as an action with two or three beats; four do not fit in 6 s.
- Cost measured 18 Nov 2026: `seedance-2.0-fast`, 6 s, 720p, one reference = **329 credits** (image-to-video on `hailuo-2.3-fast-pro` is 99). Cheaper models (`minimax-h3-max`, `seedance-2.0-mini`) are untested.

## Test results, 18 Nov 2026

- `flat`: first test came out closer to clean vector than hand-painted, with stiff poses and a blank band at the bottom. `FLAT_LOOK` was tightened (brush texture, faceted shadows, lively poses, fill the frame) and a full ten-frame episode then held the look. Lesson from that episode: passing the cast sheet to a scene with no cast member makes the model walk the cast into it, so the tool now sends the sheet only to scenes whose prompt says "reference sheet".
- `caricature` sheet + direct clip: real acting and a camera move, face held, painterly light. Proportions are near-real, not a strong caricature; the sheet came with name labels despite "no labels".

## `flat-coded`: coded motion on image frames

After the frames exist, each scene gets `storyboard/motion/sNN.json`: what sways, breathes, flickers and drifts, with positions read off that frame (keys in `tools/code_clips.py`, full example `brand/examples/motion-s03.json`). No file = a slow camera push only. Look at the frame before writing its file; a wrong box warps the wrong thing.

- Good for: hanging leaves, vines, flags, cloth ends, flames, lamp light, mist, water, dust, a foreground shape for parallax, a slow push-in.
- Keep amplitudes small (4 to 9 px sway, 1 to 2 px breath). The picture must not look rubbery.
- It cannot act: no walk, no turned head, no moving hand. A scene that needs that must be told through a still pose.

## `code`, `shadow`, `blockprint`: drawn in code, no image model

Every scene is a Python module `storyboard/code/sNN.py` built on `tools/puppet.py`; pattern and helpers are in `brand/examples/code-scene-s03.py`. `storyboard` renders the stills, `clips` the clips (default 10 s a scene, `seconds` in `scenes.json`). The three styles share the drawing and differ in the **look**, which re-inks every layer:

| Style | Look | What it does to the drawing |
|---|---|---|
| `code` | `paper` | nothing: full-colour gouache cut-outs as written |
| `shadow` | `shadow` | every layer becomes a dark silhouette, denser the nearer it is; pale areas let the lamp-lit screen glow through, like perforated leather puppets; full-frame backdrops are dropped so the screen shows; layers marked `light=True` (a flame, a pool of light) stay bright |
| `blockprint` | `blockprint` | colours collapse to four inks (cream paper, ochre, red, indigo); mid-tones become a halftone dot screen |
| `papercraft` | `papercraft` | each layer is lit from the top left so its cut edge shows as paper thickness, and casts a soft shadow on what is behind it (nearer layers cast longer ones); 15 pictures a second |
| `stopmotion` | `stopmotion` | each layer's outline is torn and gets a pale fibre rim; heavy grain; 12 pictures a second and every piece lands a pixel or so off each time, as if put down by hand |
| `collage` | `collage` | low-colour areas become newsprint with columns of text, skin tones become black-and-white halftone photo pieces, strong colours become striped pattern paper; scissor-cut pale border; 12 pictures a second |
| `origami` | `origami` | colours go pastel; three or four straight folds cross each piece, one side of a fold lighter than the other; gentle shadows; 15 pictures a second |
| `clay` | `clay` | each layer is rounded like a pressed slab of plasticine, lit from the top left with a satin highlight, with patches of thumb-print ridges; soft edges; 12 pictures a second |

The five handmade looks follow the paper and clay style guides the owner supplied (what makes a thing read as paper: texture, cast shadows, imperfect edges, flat-plane motion, stepped timing; as clay: making-marks, soft sheen, handmade geometry, stop-motion cadence). They are a coded reading of those looks, not a photograph of real paper or clay.

Try a drawing in any look: `python reel.py code_scenes --file <scene.py> --out x.png --look shadow`.

- **Cast once.** Put the characters in `storyboard/code/cast.py`: one function per character that draws them in local coordinates, with pose arguments (standing, seated, kneeling, arm angle, head tilt, facing) and returns their layers (body, head, arms). Every scene imports them, so a face never changes. No `characters.txt`, no character sheet.
- **Layers.** One cut-out per thing that moves or sits at its own depth: far background, mid set, props, each figure part, foreground. Depth 0 (far) to 1 (near); nearer layers slide more with the camera. Mark flames and light patches `light=True`.
- **Shape language.** The `flat` rules: lineless, two or three tones per object, big silhouettes, limited palette (`C` in `tools/puppet.py`, extend per mood). Faces: cream almond eye with a dark iris and one lid stroke, slanted brow, small angular nose, tiny mouth.
- **Draw for the look.** `shadow` reads by outline alone: give every figure a clear profile, keep limbs away from the body, use light-coloured areas (cloth, jewellery, eyes) as the "cut-outs" that glow. `blockprint` reads by big flat areas: avoid many close mid-tones side by side, they turn into the same ink. `papercraft` and `clay` reward many separate layers at different depths (each one gets its own edge and shadow): put a figure's arm, head and body on their own layers. `stopmotion` and `collage` add a pale rim around every layer, so keep thin things (strings, grass blades) inside a bigger layer or they become mostly rim. `origami` wants straight-edged shapes (`poly`, not `blob`) and light colours. In all five keep motion planar: slide, pivot, swing. No stretching, except a little squash in `clay`.
- **Motion.** Small and held: swing from a pivot, a breath, a head tilt, a raised hand that sways, a looped tear or falling leaf, flame flicker, dust. One clear idea per scene.
- **Look before you stop.** Render the still, look at it, fix what reads wrong (overlaps, a limb in the wrong place, a face that looks off), render again. The first draw is never right.
- An owner's note on a frame cannot be applied by the Redo button in these styles: change the scene code, then `python reel.py storyboard <ep> --scene N` renders it again.
- Honest limit: figures come out simple and toy-like next to an image model's. Scenery and motion are the strong side, and `shadow` hides the weakness best.

## More styles that can be built in code (not wired yet)

Each would be a new entry in `tools/art_style.py` plus a renderer or a look. Listed so nobody has to rediscover them:

| Idea | How | Effort |
|---|---|---|
| Brush-painted (dry brush, watercolour wash) | p5.brush in a headless browser, frames captured to video | new renderer |
| Low-poly / faceted | triangulated shapes with flat shading, as another look or a mesh renderer | new look or renderer |
| Map and archive collage | satellite tiles, public-domain photos in medallions, slow camera moves | exists in old explainer form, needs a story template |
| Kinetic type | the narration itself animated as large type with small pictograms | new renderer (HTML to video) |
| Line drawing that draws itself | SVG strokes revealed along their length, chalk or ink on a board | new renderer |
| Stained glass / mosaic | Voronoi cells coloured from the drawing, dark leading | new look |
| Pixel art | the drawing rendered at low resolution with a fixed palette | new look |
| Constellation | figures as star points joined by thin lines on a night sky | new look |

## Open points

- First episode in each code style: judge it against a `flat` episode on the same numbers before making a second.
- `flat-coded` and `caricature` have no episode yet.
- Test a cheaper model for direct clips before running a whole episode that way.
- If the model keeps adding outlines or gradients, tighten `FLAT_LOOK` in `tools/art_style.py`, or generate one approved frame of our own and pass it as a second style reference.
- Later: layered frames (background plate and characters generated separately) for real parallax and code animation.

## Style previews from the topic

When the runner picks a topic and waits for the art style, Claude draws one picture of that topic's key moment
(`storyboard/code/preview.py`, a normal `tools/puppet.py` scene) and `python reel.py style_preview <episode>` shows it
in every puppet look (`storyboard/preview/<style>.jpg`). The style picker shows these in place of the stock samples,
marked "this topic". It costs no credits: one short drawing by Claude, eight free renders. Switch it off with
`"style_previews": false` under `runner` in `settings.json`. The image-model styles keep their stock samples (a
preview would cost credits). If a puppet style is chosen, the storyboard reuses the preview's figures.

The `film-<slug>` styles get a topic picture from the same drawing, with no extra drawing by Claude: the command
exports the shapes of `preview.py` and `brand/examples/film-preview/looks.js` re-makes them once per film style
(`storyboard/preview/film-<slug>.jpg`, marked "this topic, sketch"). Each renderer there is a short sketch of the
look, written for Reelsmith from the style guide's materials and colour sections. It shows the owner what the style
does to their story; it is not the full style. A film-style episode is still written as its own page from the whole
guide. A new slug in `PICKS` (`tools/lemo.py`) needs a renderer in `looks.js`, in the same order.

The same command then renders that scene as a short moving clip in each puppet look (`storyboard/preview/<style>.mp4`,
4 seconds, 540x960, silent), in the background, about five minutes for all eight. The picker shows the picture first
and plays the clip on hover or tap once it is there, so the owner sees how each style moves and not only how it
looks. The film-style sketches stay pictures. `--stills-only` skips the clips, `--wait` waits for them.

## `film-<slug>`: styles from the Lemo-Opuscar library

Fourteen more all-code styles come from the Lemo-Opuscar library (github.com/lemomo-ai/lemo-opuscar, by Lemomo /
LemoLab), fetched into `vendor/lemo-opuscar/` with `python reel.py lemo fetch`: shadow puppetry, red paper-cut,
paper-cut lightbox, paper pop-up book, Chinese ink wash, ukiyo-e, woodcut, stained glass, gilded illumination, crayon
picture book, watercolor, scratchboard long take, silhouette rhythm, vintage engraving collage. The library has 100;
`python reel.py lemo list` shows all, and `PICKS` in `tools/lemo.py` decides which the picker offers.

How they differ from the `tools/puppet.py` styles:

| | puppet styles (`code`, `shadow`, `clay`…) | film styles (`film-…`) |
|---|---|---|
| Drawn with | Python shapes, one module per scene | one web page for the episode: canvas, WebGL, three.js |
| Look | one drawing, re-inked by a "look" | written for the style from its guide: real light, texture, jointed figures |
| Render | about 85 s for a 6 s clip | about 18 s for a 6 s clip |
| Effort for Claude | small | large: the style guide is long and the page is real animation code |

Rules for a film-style episode:

- The look comes from `vendor/lemo-opuscar/styles/<slug>/STYLE.md`. Follow its materials, colour, motion, camera and
  pitfalls sections. Its sound section does not apply: Reelsmith's own voice, sound effects and mix are used.
- Those guides were written for wide 1920x1080 films. A reel is 1080x1920: compose upright, subject at least a third
  of the frame height, nothing important in the bottom 420 px (captions).
- A style's demo film is an example of technique. Never reuse its story, characters, drawings or text.
- The channel's respect rules for pictures still apply (CHANNEL.md).
- Check your own work before the owner sees it: `python reel.py film_scenes <episode> --sheet` gives one picture a
  second per scene; look for a subject that is too small, stiff poses, blank frames, same-colour overlaps.
- Not tested yet on a full episode (19 Nov 2026): only the render path was tested, with a small starter scene.
