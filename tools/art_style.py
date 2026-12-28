"""House art styles. One place for the prompt blocks used by storyboard.py and clips.py.

An episode picks its style with a one-word file: eNNN/storyboard/style.txt (one of STYLES below; the dashboard
writes it from the style picker).
No file = "storybook" (the look of e012/e013), so older episodes keep rendering the same.
`storyboard.py eNNN --style flat` writes the file. The style is described for humans in brand/ART-STYLE.md.
"""
import json
import pathlib

try:
    from _paths import brand
except ImportError:                                    # imported from outside tools/ (the dashboard adds tools/ first)
    brand = None

DEFAULT = "storybook"


# What the pictures of THIS channel must respect: its world (where and when stories are set), its picture rules and
# notes on how its people are drawn. Each channel keeps them in channels/<slug>/brand/picture.json, written from its
# CHANNEL.md and changed from the dashboard chat; brand/picture.json holds the neutral default. Nothing about one
# channel lives in this file (owner, 8 Dec 2026: no channel's rules may reach another channel's pictures).
def _picture():
    out = {"world": "", "rules": "No text, no letters, no watermark, no signature. "
                                 "Keep the characters exactly as in the reference sheet.", "people": "", "sets": ""}
    try:
        path = brand("picture.json") if brand else pathlib.Path(__file__).resolve().parent.parent / "brand" / "picture.json"
        d = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        out.update({k: str(d[k]).strip() for k in out if isinstance(d.get(k), str)})
    except (OSError, ValueError):
        pass
    return {k: (v + " ") if v else "" for k, v in out.items()}


PICTURE = _picture()
WORLD, RULES, PEOPLE = PICTURE["world"], PICTURE["rules"], PICTURE["people"]
SETS = PICTURE["sets"].strip()

FLAT_LOOK = (
    "Flat graphic gouache illustration in the manner of mid-century picture books and screenprinted posters. "
    "Lineless: no outlines, every form is a clean flat colour shape with a crisp cut edge. "
    "Shading is only two or three flat tones per object, as hard-edged angular facets; no gradients, no airbrush, "
    "no soft glow, no 3D render, no photorealism, no glossy highlights. "
    "Bold simplified silhouettes, geometric cloth folds drawn as flat planes, hands and feet as simple shapes. "
    "Faces are stylised and minimal: large almond eyes with one dark upper-lid stroke, a small angular nose, "
    "a tiny mouth, flat skin with one shadow shape. "
    "Limited palette of five or six colours per image, one dominant colour family and one bright accent. "
    "Dry-brush grain and paper speckle over the flat shapes, slightly rough hand-cut edges. "
    "Background in big simple masses: flat textured sky, clouds as large rounded cut shapes, distant things as "
    "single-tone hazy silhouettes. Small gold pattern trims on cloth borders, jewellery as plain gold shapes. "
    "Hand-painted feel, not vector art: visible gouache brush texture inside the shapes, angular faceted shadow "
    "planes on skin and cloth, lively asymmetric poses with wind in hair and cloth. Not corporate flat design, "
    "not clip art, not an infographic. "
)

PAINT_LOOK = (
    "Painterly 2D animated short film, oil-paint texture with visible brush strokes, warm natural light with "
    "clear sun shafts and soft dust in the air, rich earthy colours. Characters are strong caricatures with "
    "exaggerated proportions: long limbs, big expressive hands, a bold nose and brow, one memorable feature each; "
    "readable silhouettes, dignified and never mocking. " + PEOPLE + "Sets are solid and lived-in"
    + (": " + SETS.rstrip(".") + ". " if SETS else ". ")
)

# What a clip must do when it is made straight from text (no start frame): one clear acted action per shot.
ACTING = ("One continuous shot, {seconds} seconds. Real character acting with weight and timing: a clear action "
          "with a start, a middle and an end, expressive face and hands, natural follow-through in cloth and hair. "
          "Camera: {motion}. Vertical 9:16, the main action in the middle band, calm top for a title. "
          "No text, no letters, no subtitles, no watermark, no morphing, no extra characters, faces stay the same. "
          "If a reference sheet is given, keep every character exactly as drawn there. " + RULES + "Shot: ")

STYLES = {
    "storybook": {
        "scene": ("Warm painterly 2D storybook illustration, soft cel shading, textured brushwork, rich cinematic "
                  "lighting, Pixar and Studio Ghibli inspired. " + WORLD + "Vertical 9:16 composition with space at "
                  "the top for a title. " + RULES + "Scene: "),
        "sheet": ("Character reference sheet, warm painterly 2D storybook illustration (soft cel shading, gentle "
                  "textured brushwork, Pixar and Studio Ghibli inspired). " + WORLD + "Plain warm cream "
                  "background, characters standing side by side, full body, front view, consistent design, no text, "
                  "no labels: "),
        "motion": ("Gentle cinematic storybook animation, keep the painterly style and characters exactly. {motion}. "
                   "Subtle natural movement only: breathing, blinking, cloth and leaves moving, light flicker. Slow "
                   "camera. No fast motion, no morphing, no new characters, faces stay the same."),
        "video": ("Warm painterly 2D storybook animation, soft cel shading, textured brushwork. " + WORLD
                  + ACTING),
    },
    "caricature": {
        "scene": (PAINT_LOOK + WORLD + "Vertical 9:16 composition with space at the top for a title. " + RULES + "Scene: "),
        "sheet": ("Character reference sheet. " + PAINT_LOOK +
                  "Plain warm cream background, characters standing side by side, full body, front view, "
                  "consistent design, no text, no labels: "),
        "motion": ("Painterly 2D character animation, keep the oil-paint look and the characters exactly. {motion}. "
                   "Real acting: one clear action with weight and timing, expressive face and hands. No morphing, "
                   "no new characters, faces stay the same."),
        "video": PAINT_LOOK + ACTING,
    },
    "flat": {
        "scene": (FLAT_LOOK +
                  WORLD + "Vertical 9:16 composition built on one strong "
                  "diagonal, one large foreground shape, the characters in the middle band, calm space at the top for "
                  "a title; keep the lowest fifth simple (ground or a foreground shape, no faces or key details there). "
                  "The picture fills the whole frame edge to edge: no border, no blank band, no margin. " + RULES + "Scene: "),
        "sheet": ("Character reference sheet. " + FLAT_LOOK +
                  "Plain warm cream paper background, characters standing side by side, full body, front view, "
                  "the same flat shape language and palette for all of them, consistent design, no text, no labels: "),
        "motion": ("Limited cut-paper style animation of a flat graphic illustration. Keep every shape flat with its "
                   "crisp edge and the same few colours; add no shading, no gradients, no 3D depth, no new detail. "
                   "{motion}. Movement is small and held: cloth, hair, flags and smoke drift as whole flat shapes, "
                   "an eye blink, a slow breath, dust and embers floating. Slow steady camera. No fast motion, no "
                   "morphing, no new characters, faces stay the same."),
        "video": (FLAT_LOOK + "Limited cut-paper animation: shapes stay flat with crisp edges. " + ACTING),
    },
}

# `flat-coded` reuses the flat prompt blocks (Moda flat frames, motion coded by tools/code_clips.py).
# `code`, `shadow` and `blockprint` use nothing from an image model: scenes are drawn and animated with tools/puppet.py
# and differ only in the "look" that re-inks the drawing. They work with no Moda account.
STYLES["flat-coded"] = STYLES["flat"]
CODE_LOOKS = {"code": "paper", "shadow": "shadow", "blockprint": "blockprint", "papercraft": "papercraft",
              "stopmotion": "stopmotion", "collage": "collage", "origami": "origami", "clay": "clay"}
for _code_style in CODE_LOOKS:                            # drawn in code: the prompt blocks are unused
    STYLES[_code_style] = STYLES["flat"]
# `facecut`: the owner's own character (a face sheet cut by tools/faces.py) as an ink stick figure with photo heads, in a
# paper collage. Drawn as one web page per episode with Reelsmith's kit (brand/examples/facecut/), captured like a film
# style. No image model.
STYLES["facecut"] = STYLES["flat"]
# `blender`: realistic 3D. Every scene is a Python file that builds a set in Blender with Reelsmith's realism kit
# (tools/blender_kit/kit.py) and is rendered on this computer. No image model.
STYLES["blender"] = STYLES["flat"]

# How each style is produced. frames: "moda" (tools/storyboard.py) | "code" (tools/code_scenes.py --stills).
# clips: "ai" (image-to-video, tools/clips.py) | "coded" (tools/code_clips.py) | "code" (tools/code_scenes.py --clips).
# frames and clips "film": tools/film_scenes.py; "blender": tools/blender_scenes.py.
# A style needs Moda when its frames are "moda" or its clips are "ai"; the dashboard hides those until Moda is connected.
MODES = {
    "storybook": {"frames": "moda", "clips": "ai"},
    "flat": {"frames": "moda", "clips": "ai"},
    "flat-coded": {"frames": "moda", "clips": "coded"},
    "caricature": {"frames": "moda", "clips": "ai"},
    "code": {"frames": "code", "clips": "code", "look": "paper"},
    "shadow": {"frames": "code", "clips": "code", "look": "shadow"},
    "blockprint": {"frames": "code", "clips": "code", "look": "blockprint"},
    "papercraft": {"frames": "code", "clips": "code", "look": "papercraft"},
    "stopmotion": {"frames": "code", "clips": "code", "look": "stopmotion"},
    "collage": {"frames": "code", "clips": "code", "look": "collage"},
    "origami": {"frames": "code", "clips": "code", "look": "origami"},
    "clay": {"frames": "code", "clips": "code", "look": "clay"},
    "facecut": {"frames": "film", "clips": "film", "kit": "facecut"},
    "blender": {"frames": "blender", "clips": "blender"},
}

# What the dashboard shows on the style picker (order = display order). Costs are for a 10-scene episode, measured
# 18 Nov 2026: a frame about 10 Moda credits, an AI clip about 99.
INFO = [
    {"id": "flat", "label": "Flat gouache", "cost": "about 1,100 credits",
     "about": "Flat graphic shapes, no outlines, limited palette. Frames from the image model, AI motion clips."},
    {"id": "flat-coded", "label": "Flat gouache, coded motion", "cost": "about 110 credits",
     "about": "The same flat frames, moved in code: sway, flame, dust, parallax, camera. Picture never smears. No acting."},
    {"id": "code", "label": "Paper puppet (all code)", "cost": "0 credits",
     "about": "Every scene drawn and animated in code, no image model. Simple geometric figures, real moving parts."},
    {"id": "shadow", "label": "Shadow play (all code)", "cost": "0 credits",
     "about": "Dark puppet silhouettes on a lamp-lit cloth screen, pale parts glowing through. Drawn and moved in code."},
    {"id": "blockprint", "label": "Block print (all code)", "cost": "0 credits",
     "about": "Four inks on cream paper with halftone mid-tones, like a hand-pulled poster. Drawn and moved in code."},
    {"id": "papercraft", "label": "Layered papercraft (all code)", "cost": "0 credits",
     "about": "Stacked cardstock: every cut edge shows its thickness and each sheet casts a shadow on the one behind."},
    {"id": "stopmotion", "label": "Paper stop-motion (all code)", "cost": "0 credits",
     "about": "Torn paper pieces with pale fibre edges, moved by hand: 12 pictures a second, a little jitter."},
    {"id": "collage", "label": "Paper collage (all code)", "cost": "0 credits",
     "about": "Newsprint, black-and-white photo pieces and patterned colour paper, cut with scissors and stacked."},
    {"id": "origami", "label": "Origami (all code)", "cost": "0 credits",
     "about": "Soft pastel papers with straight folds that catch the light. Calm and gentle."},
    {"id": "clay", "label": "Clay (all code)", "cost": "0 credits",
     "about": "Rounded plasticine shapes with thumb marks and a soft sheen, 12 pictures a second like stop-motion."},
    {"id": "facecut", "label": "Face-cut collage (your character, all code)", "cost": "0 credits",
     "about": "Your own character from a face sheet you upload: an ink stick figure with real photo heads that change "
              "expression with the story, in a torn-paper collage on a table. Upload the sheet under Characters."},
    {"id": "blender", "label": "Realistic 3D (Blender)", "cost": "0 credits",
     "about": "Real-looking sets, objects, light and camera, built and rendered in Blender: worn surfaces, low sun, fog, "
              "reflections, and people with real-looking faces who act and show feeling. A one-minute video takes three to seven hours to render."},
    {"id": "caricature", "label": "Oil-paint caricature", "cost": "about 1,100 credits",
     "about": "Painterly light, exaggerated characters, more acting in the clips. Everyone stays dignified."},
    {"id": "storybook", "label": "Storybook", "cost": "about 1,100 credits",
     "about": "Warm painterly storybook with soft shading: the first look of the channel."},
]


# `film-<slug>`: styles from the Lemo-Opuscar library (tools/lemo.py). Each scene is drawn as a web page (canvas, WebGL)
# and captured frame by frame (tools/film_scenes.py). No image model. Listed only while the library is fetched.
def _film_styles():
    try:
        import lemo
    except ImportError:
        return
    if not lemo.ready():
        return
    at = next((i for i, it in enumerate(INFO) if it["id"] == "caricature"), len(INFO))
    for meta in lemo.offered():
        slug = meta["slug"]
        sid = "film-" + slug
        featured = slug in lemo.PICKS
        STYLES[sid] = STYLES["flat"]
        MODES[sid] = {"frames": "film", "clips": "film", "slug": slug}
        uses = ", ".join(meta.get("uses", [])[:3])
        cat = meta.get("category_en", "")
        about = "Drawn in the browser and captured frame by frame. " + (f"Suits: {uses}. " if uses else "")
        about += ("Built from real material (archive film, photos, scans) that Claude finds under free licences. "
                  if cat in lemo.MATERIAL else "")
        about += "Richer light and jointed figures; takes Claude longer to write." if featured else "Takes Claude longer to write."
        item = {"id": sid, "label": f"{meta.get('en', slug)} (film, all code)", "cost": "0 credits", "poster": slug,
                "category": cat, "featured": featured, "about": about}
        if featured:                                   # featured: next to the house styles; the rest at the end
            INFO.insert(at, item)
            at += 1
        else:
            INFO.append(item)


_film_styles()


def style_of(storyboard_dir, override=None):
    """Return (name, blocks) for an episode's storyboard folder. `override` also saves the choice."""
    p = pathlib.Path(storyboard_dir) / "style.txt"
    if override:
        if override not in STYLES:
            raise SystemExit(f"unknown style {override!r}; choose from {', '.join(STYLES)}")
        p.write_text(override + "\n")
    name = p.read_text().strip() if p.exists() else DEFAULT
    if name not in STYLES:
        raise SystemExit(f"{p}: unknown style {name!r}; choose from {', '.join(STYLES)}")
    return name, STYLES[name]
