# ART-STYLE.md: the art styles

Fourteen house styles exist. An episode uses one, set by a one-word file `eNNN/storyboard/style.txt`. The owner chooses it in the dashboard (Storyboard tab, before the storyboard is made); the list, labels, costs and how each is produced live in `tools/art_style.py` (`STYLES`, `MODES`, `INFO`). Sample pictures for the picker: `brand/style-samples/`.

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
| `facecut` | face-cut collage: the owner's own character as an ink stick figure with real photo heads, in torn paper on a table | one web page, kit `brand/examples/facecut/` | rendered from the same page | no | 0 |
| `blender` | realistic 3D: real-looking sets, objects, light and camera | built in Blender, `tools/blender_scenes.py` | rendered from the same files | no | 0 |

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

The channel's respect rules (its `CHANNEL.md`) hold in every style, and so do these: no text in frames, characters stay as on the sheet. Each channel's picture context lives in its own `channels/<slug>/brand/picture.json` (`world`: where and when its stories are set; `rules`: added to every image and clip prompt; `people`: how its people are drawn; `sets`: what its places are made of). `tools/art_style.py` holds only looks, nothing about any one channel; with no channel file the neutral `brand/picture.json` is used. The owner changes a channel's file from its dashboard chat.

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

## `film-<slug>`: styles from the Lemo-Opuscar library

96 more all-code styles come from the Lemo-Opuscar library (github.com/lemomo-ai/lemo-opuscar, by Lemomo /
LemoLab; the same library the `lemo-opuscar` Claude plugin uses), fetched into `vendor/lemo-opuscar/` with
`python reel.py lemo fetch`. `python reel.py lemo list` shows them all.

- **Featured (14)**, next to the house styles in the picker, each with a topic sketch (below): shadow puppetry, red
  paper-cut, paper-cut lightbox, paper pop-up book, Chinese ink wash, ukiyo-e, woodcut, stained glass, gilded
  illumination, crayon picture book, watercolor, scratchboard long take, silhouette rhythm, vintage engraving collage.
  `PICKS` in `tools/lemo.py`.
- **More film styles (82)**, folded under the featured ones with a category filter: graphic & type, cartoons, sketch
  & board (whiteboard, chalkboard, stick-figure, sketchnote), line diagrams, data & maps, screens & interfaces, 3D &
  miniature, light & lines, film & tape, print, painting, games, and the material-based ones (edit & documentary,
  instruments & evidence: built from real archive film, photos, scans or imagery, each piece public domain, CC0 or CC
  BY and credited in the first comment). The picker shows the library's own poster for these.
- **Not offered (3)**: comic history cartoon, manga panels, text flash cuts. They draw with an image generator
  (`"needs": ["image-generation"]`), and the library forbids drawing their characters in code instead.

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
- If the style's `STYLE.md` names tools in `demo/tools/` (finding and logging footage, maps, scans),
  `python reel.py lemo demo <slug>` fetches them; copy them into `storyboard/film/` and run them there. Packages a
  `STYLE.md` lists go into `storyboard/film/` too, never into `vendor/`.
- Not tested yet on a full episode (19 Nov 2026): only the render path was tested, with a small starter scene. The
  82 styles added on 8 Dec 2026 use the same page contract and render path; none has been made into an episode yet.

## `facecut`: face-cut collage with the owner's own character (16 Dec 2026)

The owner uploads a face sheet: a grid of portraits of one person, one expression each, on a plain light background
(the dashboard's Characters panel shows a prompt to make one with any image tool). `tools/faces.py` cuts every face
along the jaw (face and hair only, no neck; owner, 17 Dec 2026), adds a torn off-white paper edge and puts all of them on one frame, so swapping
expressions never moves the head. The owner checks the faces and switches off any bad one (a watermark, a bad cut).

- **Where a set lives**: the owner chooses at upload. `channels/<slug>/brand/faces/<NAME>/` for every episode of the
  channel, `<episode>/storyboard/faces/<NAME>/` for one episode (it wins over a channel set of the same name).
  Channel faces never leave their channel.
- **The look**: a paper table seen from above; torn sheets of flat colour (navy night, teal day, mustard morning,
  ochre ground) with pale fibre edges, cut edges and soft shadows from a top-left light; characters in warm black ink
  with the photo head as a cut-out with a white paper margin; job slips, ransom letters, printed photos with white
  borders; a slow rostrum push. Palette and helpers in `brand/examples/facecut/kit.js` (`K.C`).
- **Acting**: the face is the performance. Pick the expression from each line's meaning and change it on the word
  that turns the line. Poses blend, then hold. Pieces slap, slide or drop; nothing fades in.
- **Making an episode**: `python reel.py faces kit <episode>`, then write the scenes in `storyboard/film/main.js`
  with the kit (its README), then `python reel.py storyboard <episode>` and `film_scenes --sheet` as for any film
  style. Rendering uses the film library's capture tools, so the library must be fetched (`python reel.py lemo fetch`).
- **No face set**: Claude stops and asks the owner to upload one. Full automation picks this style only when the
  channel has a face set of its own.
- **Tested** (16 Dec 2026): sheet cutting on the owner's 12-face sheet, the kit through `film_scenes` stills and a
  6 s clip, upload, on/off and remove in the dashboard. Not yet made into a full episode by the runner.

## `blender`: realistic 3D (28 Dec 2026)

Every scene is a small Python file that builds a set in Blender; stills and clips are rendered from it on this computer. The
goal is a picture that could be a photograph. Rules come from the `realistic-video` skill (`.claude/skills/realistic-video/`):
name the physical effect, never "make it realistic", and add the effects one pass at a time with a test frame after each.

| Pass | In the kit (`tools/blender_kit/kit.py`) |
|---|---|
| 1 textures, 2 relief, 3 roughness | `K.pbr("<id>")` photographed surfaces; `K.material(...)` worn surfaces made in code |
| 4 sun, 5 soft shadows | `K.golden_hour()`, `K.night()`, `K.window()`, `K.lamp()`, `K.hdri("<id>")` |
| 6 dark gaps | on by default (`ao=`) |
| 7 light through thin things | `K.leaf()`, `sss=` for skin, wax, cloth |
| 8 reflections | `K.pbr(..., wet=0.5)`, metal, glass, `coat=` |
| 9 fog, 10 bloom | `K.fog()` 0.005 to 0.02; `K.finish(bloom=0.18)`. Cut these two first when a picture looks overdone |
| 11 motion blur, 12 ACES colour | on by default |

- **Files**: `storyboard/blender/sNN.py` with `build(K, dur)`, shared things in `cast.py`. Example: `brand/examples/blender-scene/`
  (a lamp in a stone room, a traveller at sunrise). Seconds and metres.
- **Free scanned assets first**: `python reel.py blender find model|texture|hdri <words>`, then `get`. Poly Haven, all CC0, no
  credit needed. A scanned rock beats any rock made in code. Check that a model fits the story's place and time.
- **One light tells the scene**: one clear key (low sun, flame, window) and a weak fill. Golden hour, puddles and fog are one look,
  not a rule: use what the story's hour and place would have.
- **People have faces** (owner, 28 Dec 2026): show them, close-ups included. `K.person(...)` makes a whole person in Blender from
  words: sex, age, build, features, skin, hair, beard, clothes and a `seed` for the face (all in `tools/blender_kit/people.py`;
  `python reel.py blender people` lists poses, feelings and ready-made clothes). They act: `p.act()` poses, `p.feel()` the face,
  `p.look()`, `p.talk()`, `p.walk()`, `p.reach()`, `p.hold()`, `p.wear()`. Blinks and breath come by themselves.
  - One function per character in `cast.py`, always with the same words and seed: that keeps the face the same in every scene.
  - Close-up: `lens=65` to `85`, `focus=p.face`, a soft key from one side (`K.window`), a weaker rim from behind. Never flat light on a face.
  - Change the feeling with the story, small: strength .3 to .7 reads as real, 1 is for a shout. Eyes move first: give `look` a target.
  - Cloth from the story's time and place: the cut-to-the-body garments take any material; ready-made modern clothes only for modern stories.
  - At most three full people in a scene; crowds far off are `K.figure()`. Look at hands and cloth in every test frame and pose around what fails.
  - The face is invented. Never build a likeness of a real person, living or dead, or name one as the person in the picture; for a historical or holy
    figure follow the channel's respect rules, and show them from behind or in light where those rules ask for it.
- **Nothing is ever fully still**: a slow camera, `K.sway()` on trees, lamps and cloth, a flickering flame, moving fog light.
- **Check**: `python reel.py blender_scenes <episode> --passes --scene N` (one frame after each pass) and `--sheet` (a frame a second).
  Floats: shadows, dark gaps. Plastic: roughness, textures, relief. Flat: fog, one clear key light. Digital movement: motion blur.
- **Memory**: the server has room for one Blender with two people in it (about 5 GB). Previews, stills and clips take turns by themselves
  (`tools/blender_kit/turn.py`); never start Blender in another way, and never run two of these commands at once.
- **Time**: on the server (Intel laptop graphics) about 2 s a frame for a simple set and more for trees and wide views, at 30
  frames a second. A 60-second video takes three to seven hours on the server (28 Dec 2026: 8 s a frame for a close-up of a person, 13 s outdoors), one render at a time; a stopped clip continues where it was. Keep
  `seconds` in `scenes.json` just over the spoken line. The kit thins a heavy model out once (a tree of 2 million
  polygons made every frame six times slower) and refuses a scene above 4 million polygons, all copies counted.
- On Linux the light under the skin is off: with ray tracing it hangs the server's Intel graphics and every frame comes out black. A render that
  still loses the graphics chip goes on by itself in OpenGL.
- **Not tested yet** (28 Dec 2026) on a full episode: the example scenes, stills, clips and the live connection were.
