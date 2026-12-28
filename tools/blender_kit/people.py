"""People with real faces for the `blender` style. Scenes use it through the kit: `p = K.person(...)`, then tell p what to do.

    old = K.person((0, 1, 0), rot=15, sex="male", age=68, skin="brown", hair="long", beard="long", grey=.9,
                   clothes=[("wrap", white), ("shawl", saffron)], seed=4)
    old.act([(0, "stand"), (3, "pray")])                  # poses, by the second; moves are smooth in between
    old.feel([(0, "calm"), (4, "smile", .7)])             # his face
    old.look([(0, flame), (5, camera_point)])             # what he looks at: an object or a point; eyes lead, head follows
    old.talk(2, 4.5)                                      # the mouth moves as in speech
    old.walk([(0, (0, 1)), (6, (0, 7))])                  # walks the path, feet planted
    old.reach("r", [(1, None), (2, (.4, .3, 1.1))])       # a hand to a point in the set (None: as the pose has it)
    K.camera(…, focus=old.face)                           # old.face: a point between his eyes, to focus on or look at
    old.hold(bowl, "r")   old.wear(crown, "head")         # a thing that goes with a hand or the head

Blinks, breathing and small sways come by themselves. The body is made once by make_person.py (up to a minute) and kept in
.cache/blender-people/; the same words and seed always give the same person, so a character is one function in cast.py.
The faces are invented by a seed. Never build a likeness of a real person.
"""
import hashlib
import json
import math
import os
import pathlib
import random
import subprocess
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector, noise

import kit as K

HERE = pathlib.Path(__file__).resolve().parent
MPFB = K.ENGINE / "vendor" / "mpfb"
STORE = K.ENGINE / ".cache" / "blender-people"
everyone = []

FEATURES = {"south_asian": (.18, .62, .20), "european": (.05, .92, .03), "east_asian": (.92, .05, .03), "african": (.03, .07, .90),
            "middle_eastern": (.08, .82, .10), "mixed": (.33, .34, .33)}                                   # asian, caucasian, african shapes
SKIN = {"fair": ("caucasian", (1, 1, 1)), "light": ("caucasian", (.88, .80, .74)), "tan": ("caucasian", (.74, .60, .50)),
        "brown": ("caucasian", (.57, .44, .36)), "deep": ("african", (1.05, 1.18, 1.15)), "dark": ("african", (.66, .84, .84)),
        "golden": ("asian", (.92, .82, .70))}
HAIR = {"black": (.010, .008, .007), "dark_brown": (.030, .016, .010), "brown": (.075, .038, .020), "auburn": (.13, .040, .016),
        "blond": (.36, .22, .10), "grey": (.33, .32, .31), "white": (.72, .70, .67)}

FEEL = {
    "calm": {},
    "smile": {"mouthSmile": .55, "cheekSquint": .35, "eyeSquint": .22, "mouthDimple": .2},
    "laugh": {"mouthSmile": .85, "cheekSquint": .7, "eyeSquint": .5, "jawOpen": .28, "mouthUpperUp": .25, "browOuterUp": .15},
    "sad": {"browInnerUp": .75, "mouthFrown": .5, "mouthShrugLower": .3, "eyeSquint": .2, "eyeLookDown": .15},
    "cry": {"browInnerUp": .95, "browDown": .25, "mouthFrown": .75, "mouthStretch": .3, "eyeSquint": .65, "jawOpen": .08, "cheekSquint": .4},
    "angry": {"browDown": .9, "noseSneer": .4, "mouthPress": .5, "eyeSquint": .35, "mouthFrown": .25},
    "rage": {"browDown": 1, "noseSneer": .8, "jawOpen": .35, "mouthUpperUp": .4, "mouthLowerDown": .5, "mouthStretch": .4, "eyeWide": .3},
    "fear": {"browInnerUp": .85, "browOuterUp": .4, "eyeWide": .75, "mouthStretch": .4, "jawOpen": .10},
    "surprise": {"browInnerUp": .7, "browOuterUp": .75, "eyeWide": .7, "jawOpen": .28, "mouthFunnel": .15},
    "awe": {"browInnerUp": .5, "browOuterUp": .35, "eyeWide": .4, "jawOpen": .12, "mouthSmile": .12},
    "pain": {"browDown": .6, "browInnerUp": .5, "eyeSquint": .8, "eyeBlink": .35, "noseSneer": .45, "mouthStretch": .5, "jawOpen": .12},
    "think": {"browDown": .35, "browInnerUp": .15, "eyeSquint": .3, "mouthPress": .3, "mouthPucker": .15},
    "resolve": {"browDown": .45, "eyeSquint": .25, "mouthPress": .55, "jawForward": .15},
    "disgust": {"noseSneer": .8, "browDown": .4, "mouthUpperUp": .45, "mouthFrown": .4},
    "eyes_closed": {"eyeBlink": 1.0},
    "peace": {"eyeBlink": 1.0, "mouthSmile": .22, "browInnerUp": .12},
}
PAIRED = {"mouthSmile", "cheekSquint", "eyeSquint", "mouthDimple", "mouthUpperUp", "mouthLowerDown", "browOuterUp", "mouthFrown", "browDown",
          "mouthStretch", "mouthPress", "noseSneer", "eyeWide", "eyeBlink", "eyeLookDown", "eyeLookUp"}

# Poses, in body heights, for a person facing -Y whose left is +X; "l" and "r" are the person's own left and right.
# hand: where the wrist goes. elbow, knee: which way they point. palm, fingers: where the palm faces, the fingers point.
# lean (forward, to the left, twist to the left), nod (down, tilt, turn) in degrees. hips: moved from standing. fist 0 to 1.
STAND = {"hand_l": (.150, -.030, .515), "hand_r": (-.150, -.030, .515), "elbow_l": (.35, 1, -.1), "elbow_r": (-.35, 1, -.1),
         "palm_l": (-1, .15, 0), "palm_r": (1, .15, 0), "fingers_l": (.02, -.18, -1), "fingers_r": (-.02, -.18, -1),
         "hips": (0, 0, 0), "foot_l": (.070, .0, .043), "foot_r": (-.070, .0, .043), "knee_l": (.22, -1, 0), "knee_r": (-.22, -1, 0),
         "toes_l": (15, 0), "toes_r": (-15, 0), "lean": (0, 0, 0), "nod": (0, 0, 0), "fist_l": .22, "fist_r": .22}


def _both(**k):
    """The same for both sides, mirrored."""
    out = {}
    for name, v in k.items():
        out[name + "_l"] = v
        out[name + "_r"] = (-v[0], *v[1:]) if isinstance(v, tuple) else v
    return out


_LAP = dict(_both(foot=(-.075, -.150, .040), knee=(1, -.45, .12), toes=(75, 25)), hips=(0, .02, -.455))
POSES = {
    "stand": {},
    "pray": _both(hand=(.020, -.125, .690), elbow=(1, .3, -.75), palm=(-1, 0, 0), fingers=(0, -.22, 1), fist=.02),
    "clasp": _both(hand=(.045, -.125, .560), elbow=(1, .55, -.1), palm=(-.35, .9, 0), fingers=(-1, -.1, -.35), fist=.35),
    "behind": _both(hand=(.045, .100, .540), elbow=(1, .1, 0), palm=(0, 1, 0), fingers=(-1, .1, -.4), fist=.4),
    "point": {"hand_r": (-.20, -.330, .800), "elbow_r": (-.6, .3, -1), "palm_r": (.2, 0, -1), "fingers_r": (-.25, -1, .05), "fist_r": .12},
    "offer": _both(hand=(.055, -.235, .640), elbow=(.6, .5, -1), palm=(0, 0, 1), fingers=(-.35, -1, .05), fist=.15),
    "raise": {"hand_r": (-.17, -.120, .985), "elbow_r": (-1, .1, -.3), "palm_r": (.1, -1, 0), "fingers_r": (0, -.05, 1), "fist_r": .05},
    "bless": {"hand_r": (-.115, -.185, .800), "elbow_r": (-.8, .3, -1), "palm_r": (0, -1, 0), "fingers_r": (0, -.05, 1), "fist_r": .03},
    "arms_up": _both(hand=(.200, -.050, 1.090), elbow=(1, .2, -.2), palm=(-.3, -1, 0), fingers=(.1, -.1, 1), fist=.05),
    "chin": {"hand_r": (-.045, -.120, .770), "elbow_r": (-.5, -.1, -1), "palm_r": (.4, .9, .2), "fingers_r": (.35, 0, 1), "fist_r": .55,
             "hand_l": (-.030, -.120, .600), "elbow_l": (1, .2, -.4), "palm_l": (0, 1, 0), "fingers_l": (-1, 0, 0), "nod": (6, 0, 0)},
    "hips": _both(hand=(.120, -.030, .615), elbow=(1, .55, 0), palm=(-1, 0, 0), fingers=(-.3, -1, -.3), fist=.3),
    "bow": dict(_both(hand=(.020, -.250, .660), elbow=(1, .3, -.75), palm=(-1, 0, 0), fingers=(0, -.7, .7), fist=.02), lean=(38, 0, 0), nod=(18, 0, 0)),
    "slump": dict(lean=(16, 0, 0), nod=(26, 0, 0), **_both(hand=(.130, -.085, .505))),
    "sit": dict(_both(hand=(.150, -.140, .185), elbow=(1, .6, -.1), palm=(0, 0, -1), fingers=(.15, -1, -.35), fist=.25), **_LAP),
    "meditate": dict(_both(hand=(.050, -.130, .125), elbow=(1, .5, 0), palm=(0, 0, 1), fingers=(-1, -.2, 0), fist=.12), **_LAP),
    "sit_pray": dict(_both(hand=(.020, -.125, .240), elbow=(1, .3, -.75), palm=(-1, 0, 0), fingers=(0, -.22, 1), fist=.02), **_LAP),
    "chair": dict(_both(hand=(.085, -.205, .352), elbow=(1, .7, -.1), palm=(0, 0, -1), fingers=(0, -1, -.3), foot=(.070, -.255, .043), fist=.22), hips=(0, 0, -.250)),
    "kneel": dict(_both(hand=(.075, -.150, .300), elbow=(1, .7, -.1), palm=(0, 0, -1), fingers=(0, -1, -.35), foot=(.060, .225, .035), knee=(.15, -1, -.6),
                        toes=(0, -85), fist=.2), hips=(0, .02, -.275)),
    "one_knee": {"hips": (0, .02, -.265), "foot_l": (.070, -.180, .043), "foot_r": (-.060, .240, .050), "knee_r": (-.1, -1, -.6), "toes_r": (0, -60),
                 "hand_l": (.080, -.180, .330), "palm_l": (0, 0, -1), "fingers_l": (0, -1, -.3),
                 "hand_r": (-.150, -.040, .330), "elbow_r": (-1, .7, -.3), "palm_r": (1, 0, 0), "fingers_r": (0, -.3, -1)},
    "crouch": dict(_both(hand=(.070, -.190, .260), elbow=(1, .5, -.2), foot=(.075, -.040, .043), knee=(.5, -1, .1)), hips=(0, .07, -.330), lean=(28, 0, 0), nod=(-14, 0, 0)),
    "draw_bow": {"hand_l": (.33, -.180, .815), "elbow_l": (0, .2, -1), "palm_l": (0, -1, 0), "fingers_l": (.8, -.5, .5), "fist_l": .85, "lean": (0, 0, 35),
                 "hand_r": (-.080, -.100, .840), "elbow_r": (-1, .4, .1), "palm_r": (0, .9, 0), "fingers_r": (1, 0, 0), "fist_r": .8, "nod": (0, 0, 35),
                 "foot_l": (.115, -.03, .043), "foot_r": (-.110, .03, .043)},
}


def ready():
    return (MPFB / "ready").is_file()


# ---------------------------------------------------------------- making and loading the body
def _made(spec):
    h = hashlib.sha256((json.dumps(spec, sort_keys=True) + (HERE / "make_person.py").read_text(encoding="utf-8")).encode()).hexdigest()[:20]
    out = STORE / f"{h}.blend"
    if out.is_file():
        return out
    if not ready():
        raise RuntimeError("people are not set up on this computer, run:  python reel.py blender fetch")
    STORE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        job, tmp = pathlib.Path(td) / "person.json", STORE / f"{h}.{os.getpid()}.part.blend"
        job.write_text(json.dumps(spec), encoding="utf-8")
        r = subprocess.run([bpy.app.binary_path, "--background", "--python-exit-code", "1", "--python", str(HERE / "make_person.py"), "--", str(job), str(tmp)],
                           env=dict(os.environ, BLENDER_USER_RESOURCES=str(MPFB / "user")), capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
        if r.returncode or not tmp.is_file():
            lines = [x for x in (r.stdout + r.stderr).splitlines() if not x.startswith("[")]
            raise RuntimeError("could not make this person:\n" + "\n".join(lines[-14:]))
        tmp.replace(out)
    return out


def _on_body(mat):
    """The same material, with its pattern fixed to the cloth: otherwise it swims when the body moves."""
    m = mat.copy()
    nt = m.node_tree
    for n in [n for n in nt.nodes if n.type == "TEX_COORD"]:
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = "rest_position"
        for link in list(nt.links):
            if link.from_node == n and link.from_socket.name in ("Object", "Generated"):
                nt.links.new(a.outputs["Vector"], link.to_socket)
    return m


def _hair_material(color, grey):
    m = bpy.data.materials.new("hair")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    info = nt.nodes.new("ShaderNodeHairInfo")
    r = info.outputs["Random"]
    base = K._mix(nt, K._ramp(nt, r, 0, 1), tuple(c * .55 for c in color), tuple(min(1, c * 1.6) for c in color))
    if grey > 0:                                            # some strands white, not every strand grey
        base = K._mix(nt, K._ramp(nt, r, 1 - grey - .02, 1 - grey + .02) if grey < 1 else 1.0, base, (.62, .60, .57))
    nt.links.new(base, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .42
    b.inputs["Specular IOR Level"].default_value = .45
    if K.on("sss"):
        b.inputs["Subsurface Weight"].default_value = .0
    return m


def _scalp_material(color, grey):
    m = bpy.data.materials.new("scalp")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    c = tuple(x * (1 - grey) * .8 + .30 * grey for x in color)
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value = .8
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "hair"
    nt.links.new(K._ramp(nt, a.outputs["Fac"], 0, 1, 0, .82), b.inputs["Alpha"])
    m.surface_render_method = "DITHERED"
    return m


def _tint_skin(mats, tint):
    for g in {n.node_tree for m in mats for n in m.node_tree.nodes if n.type == "GROUP" and n.node_tree}:
        for n in list(g.nodes):
            if n.type == "BSDF_PRINCIPLED":
                link = next((l for l in g.links if l.to_node == n and l.to_socket.name == "Base Color"), None)
                if link:
                    src = link.from_socket
                    g.links.new(K._mix(g, 1.0, src, tint, "MULTIPLY"), n.inputs["Base Color"])
                # Light under the skin (pass 7) together with ray tracing hangs Intel graphics under Vulkan and every frame
                # comes out black (28 Dec 2026, the server). The skin pictures already carry most of that warmth.
                if not K.on("sss") or sys.platform.startswith("linux"):
                    for l in [l for l in g.links if l.to_node == n and l.to_socket.name == "Subsurface Weight"]:
                        g.links.remove(l)
                    n.inputs["Subsurface Weight"].default_value = 0


def person(loc=(0, 0, 0), rot=0, sex="male", age=35, height=None, build=.42, muscle=.5, features="south_asian", skin="brown", eyes="brown",
           hair="short", hair_color="black", hair_length=None, grey=None, recede=None, beard=None, clothes=None, seed=1, character=1.0, face=None, brows=None, name=None):
    """A whole person with a real-looking face. Returns a Person: see the top of tools/blender_kit/people.py for what it can do.
    rot: 0 faces the camera side (-Y), 90 faces +X. age in years, height in metres. build, muscle 0..1.
    features: south_asian, european, east_asian, african, middle_eastern, mixed. skin: fair, light, golden, tan, brown, deep, dark.
    hair: short, curly, long, bun (low knot), topknot, shaved, bald; hair_length in metres; recede 0..1; grey 0..1.
    beard: stubble, short, full, long, moustache. eyes: brown, brownlight, blue, green, grey.
    clothes: [(garment, material or (r, g, b)), …]: wrap, skirt, tunic, robe, shirt, blouse, trousers, shawl, veil, cut to the body (on the floor, sit / meditate /
             crouch, a wrap or a robe balloons over the knees: give that person trousers, which read as a cloth tied between the legs); or the
    name of a ready-made one (`python reel.py blender people` lists them; material None keeps its own look).
    seed: another number is another face; character: how far it is from the average; face: {"nose-hump-incr": .6, …} by hand."""
    if sex not in ("male", "female"):
        raise ValueError("sex: male or female")
    old = max(0.0, min(1.0, (age - 25) / 65))
    slider = age / 25 * .5 if age <= 25 else .5 + (age - 25) / 65 * .5
    base, tint = SKIN[skin]
    bucket = "young" if age < 38 else "middleage" if age < 58 else "old"
    a, c, f = FEATURES[features]
    grey = (0 if age < 42 else min(1, ((age - 42) / 30) ** 1.3)) if grey is None else grey
    recede = (max(0, min(1, (age - 35) / 50)) if sex == "male" else 0) if recede is None else recede
    clothes = [x if isinstance(x, (tuple, list)) else (x, None) for x in (clothes or [("tunic", (.45, .36, .26))])]
    worn = [str(x[0]) for x in clothes]
    lower = {"wrap", "skirt", "tunic", "robe", "trousers"}
    if not any(w in lower or "suit" in w or "dress" in w or "tunic" in w or "kimono" in w for w in worn):
        clothes.append(("wrap", clothes[0][1]))             # nobody is ever left half dressed
    upper = {"tunic", "robe", "shirt", "blouse"}
    if (sex == "female" or age < 16) and not any(w in upper or "suit" in w or "dress" in w or "tunic" in w or "shirt" in w or "kimono" in w or "sweater" in w for w in worn):
        clothes.append(("blouse", clothes[0][1]))
    brows = brows or ("mindfront_eyebrows_03" if sex == "female" else "mindfront_eyebrows_09")
    parts = [["eyes", "high-poly"], ["teeth", "teeth_base"], ["tongue", "tongue01"], ["eyelashes", "mindfront_eyelashes_01"], ["eyebrows", brows]]
    own = {"wrap", "skirt", "tunic", "robe", "shirt", "blouse", "trousers", "shawl", "veil"}
    if "veil" in worn and hair in ("long", "curly", "topknot"):
        hair = "bun"                                        # under the cloth
    parts += [["clothes", str(n)] for n, _ in clothes if n not in own]
    spec = {"macro": {"gender": 1.0 if sex == "male" else 0.0, "age": slider, "muscle": muscle, "weight": build, "proportions": .55, "height": .5,
                      "cupsize": .4, "firmness": .5 - .3 * old, "race": {"asian": a, "caucasian": c, "african": f}},
            "skin": f"{bucket}_{base}_{sex}", "eyes": eyes, "parts": parts, "seed": seed, "character": character, "face": face or {}, "hair": hair,
            "hair_length": hair_length, "recede": round(recede, 2), "beard": beard, "clothes": [n for n, _ in clothes if n in own]}
    with bpy.data.libraries.load(str(_made(spec))) as (src, dst):
        dst.objects = src.objects
    objs = [o for o in dst.objects if o]
    for o in objs:
        bpy.context.collection.objects.link(o)
    rig = next(o for o in objs if o.type == "ARMATURE")
    body = next(o for o in objs if o.get("part") == "body")
    p = Person(rig, body, objs, height or (1.70 if sex == "male" else 1.58) * (1 if age >= 17 else None or .42 + .034 * age), seed)
    rig.name = p.name = name or f"person{len(everyone) + 1}"
    p.root.name = p.name + " root"
    p.root.location, p.root.rotation_euler = loc, (0, 0, math.radians(rot))
    skins = [s.material for s in body.material_slots if s.material]
    _tint_skin(skins, tint)
    for m in skins:                                         # a light behind the head drew a white line along the lip
        if ".lips" in m.name:
            for n in m.node_tree.nodes:
                if n.type == "GROUP" and n.node_tree:
                    n.node_tree = n.node_tree.copy()
                    for q in n.node_tree.nodes:
                        if q.type == "BSDF_PRINCIPLED":
                            for name, value in (("Specular IOR Level", .06), ("Coat Weight", 0), ("Roughness", .55)):
                                for l in list(q.inputs[name].links):
                                    n.node_tree.links.remove(l)
                                q.inputs[name].default_value = value
    hc = HAIR.get(hair_color, hair_color)
    hm, sm = _hair_material(hc, grey), _scalp_material(hc, grey)
    look = {n: m for n, m in clothes}
    for o in objs:
        part = o.get("part")
        if o.type == "CURVES":
            o.data.materials.clear()
            o.data.materials.append(hm)
        elif o.name.startswith(("scalp", "knot_core")):
            o.data.materials.clear()
            o.data.materials.append(sm if o.name.startswith("scalp") else _solid(hc, grey))
        elif part == "eyebrows":
            for s in o.material_slots:
                _brow(s.material, hc, grey)
        elif part == "eyes":
            for s in o.material_slots:
                b = s.material.node_tree.nodes["Principled BSDF"]
                b.inputs["Roughness"].default_value, b.inputs["Coat Weight"].default_value, b.inputs["Coat Roughness"].default_value = .3, .25, .05
        elif o.get("garment"):
            m = look.get(o["garment"])
            if m is not None:
                if not hasattr(m, "node_tree"):
                    m = K.material("cloth", m, rough=.88, dirt=.22, bump=.22, scale=11)
                o.add_rest_position_attribute = True
                o.data.materials.clear()
                o.data.materials.append(_on_body(m))
    everyone.append(p)
    return p


def _solid(color, grey):
    c = tuple(x * (1 - grey) * .6 + .28 * grey for x in color)
    return K.material("knot", c, rough=.7, dirt=0, bump=.3, scale=30, ao=0)


def _brow(m, color, grey):
    if not m:
        return
    c = tuple(x * (1 - .8 * grey) + .30 * .8 * grey for x in color)
    trees = [m.node_tree] + [n.node_tree for n in m.node_tree.nodes if n.type == "GROUP" and n.node_tree]
    for t in trees:
        for n in t.nodes:
            if n.type == "BSDF_PRINCIPLED":
                for l in [l for l in t.links if l.to_node == n and l.to_socket.name == "Base Color"]:
                    t.links.remove(l)
                n.inputs["Base Color"].default_value = (*c, 1)
                n.inputs["Roughness"].default_value = .6


# ---------------------------------------------------------------- movement
def _smooth(track, t, blend):
    """The value of a track [(second, value), …] at t, eased between its entries. blend(a, b, f)."""
    if t <= track[0][0]:
        return track[0][1]
    for (t0, a), (t1, b) in zip(track, track[1:]):
        if t < t1:
            f = (t - t0) / max(1e-6, t1 - t0)
            return blend(a, b, f * f * f * (f * (f * 6 - 15) + 10))
    return track[-1][1]


def _lerp(a, b, f):
    if isinstance(a, (int, float)):
        return a + (b - a) * f
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _frame(d, side):
    """A rotation whose X is d and whose Z is as near to `side` as it can be."""
    x = Vector(d).normalized()
    z = Vector(side) - x * Vector(side).dot(x)
    z = z.normalized() if z.length > 1e-5 else x.orthogonal().normalized()
    y = z.cross(x)
    return Matrix((x, y, z)).transposed()


def _limb(a, target, l1, l2, pole):
    """Two bones from a to target: where the joint goes, and the target pulled in if it is out of reach."""
    v = target - a
    d = max(1e-4, min(v.length, (l1 + l2) * .998))
    x = v.normalized()
    pole = pole - x * pole.dot(x)
    pole = pole.normalized() if pole.length > 1e-4 else x.orthogonal().normalized()
    k = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    return a + x * k + pole * math.sqrt(max(0, l1 * l1 - k * k)), a + x * d


SPINE = ["spine05", "spine04", "spine03", "spine02", "spine01"]
NECK = ["neck01", "neck02", "neck03", "head"]
FINGERS = [f"finger{i}-{j}" for i in range(1, 6) for j in (1, 2, 3)]


class Person:
    def __init__(self, rig, body, objs, height, seed):
        self.rig, self.body, self.objs, self.height, self.seed = rig, body, objs, height, seed
        self.unit = rig["measures"]["top"]                  # the body's own size: poses are in fractions of it
        self.root = bpy.data.objects.new("root", None)
        bpy.context.collection.objects.link(self.root)
        rig.parent = self.root
        rig.scale = (height / self.unit,) * 3
        self.rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
        self.par = {b.name: b.parent.name if b.parent else None for b in rig.data.bones}
        self.order = [b.name for b in rig.data.bones]
        self.at = {n: m.translation.copy() for n, m in self.rest.items()}
        self.acts, self.feels, self.looks, self.talks, self.path, self.hands = [(0, dict(STAND))], [(0, {})], [], [], None, {}
        self.still = 1.0
        self._bones = set()
        self.face = bpy.data.objects.new("face", None)      # between the eyes: focus the camera on it, let others look at it
        bpy.context.collection.objects.link(self.face)
        self.face.empty_display_size = .02
        self.face.location = Vector(rig["measures"]["eye"]) + Vector((0, -.03, 0))
        self.wear(self.face, "head", keep=True)
        for o in objs:
            if o.get("on_bone"):
                self.wear(o, o["on_bone"], keep=True)

    # ---- what a scene says
    def act(self, track):
        """[(second, pose), …]: a name from POSES, or a dict of changes, or (name, dict). One pose alone holds all through."""
        track = track if isinstance(track, list) else [(0, track)]
        self.acts = []
        for t, p in track:
            name, more = p if isinstance(p, tuple) else (p, {}) if isinstance(p, str) else ("stand", p)
            if name not in POSES:
                raise ValueError(f"no pose {name!r}. There are: {', '.join(POSES)}")
            self.acts.append((t, {**STAND, **POSES[name], **more}))
        return self

    def feel(self, track, strength=1.0):
        """[(second, name), …] or (second, name, strength), names from FEEL; or a dict of face units (ARKit names, 0..1)."""
        track = track if isinstance(track, list) else [(0, track)]
        self.feels = []
        for x in track:
            f, k = x[1], x[2] if len(x) > 2 else strength
            if isinstance(f, str) and f not in FEEL:
                raise ValueError(f"no feeling {f!r}. There are: {', '.join(FEEL)}")
            units = {}
            for n, v in (FEEL[f] if isinstance(f, str) else f).items():
                for m in ((n + "Left", n + "Right") if n in PAIRED else (n,)):
                    units[m] = v * k
            self.feels.append((x[0], units))
        return self

    def look(self, track):
        """[(second, object or (x, y, z) or None), …]; None looks straight ahead."""
        self.looks = track if isinstance(track, list) else [(0, track)]
        return self

    def talk(self, start, end, strength=1.0):
        self.talks.append((start, end, strength))
        return self

    def walk(self, path, stride=.80):
        """[(second, (x, y)), …] along the ground, at an even pace between the points. stride: metres a step for a 1.7 m person."""
        self.path, self.stride = path, stride * self.height / 1.7
        return self

    def reach(self, side, track):
        """side "l" or "r"; [(second, (x, y, z) in the set, or an object, or None for the pose's own place), …]."""
        self.hands[side] = track
        return self

    def hold(self, obj, side="r", offset=(0, -.02, -.09)):
        """obj goes with the hand from now on. offset from the wrist in metres when the arm hangs down."""
        return self.wear(obj, "wrist." + side.upper(), offset)

    def wear(self, obj, bone="head", offset=(0, 0, 0), keep=False):
        """obj goes with a bone. On the head, offset is from the crown of the head, in metres."""
        r = self.rest[bone]
        if keep:
            local = r.inverted() @ obj.matrix_basis
        else:
            at = Vector((0, self.at["head"].y + .03, self.unit)) if bone == "head" else self.at[bone]
            s = self.unit / self.height
            local = r.inverted() @ Matrix.Translation(at + Vector(offset) * s) @ Matrix.Scale(s, 4) @ obj.matrix_basis.to_3x3().to_4x4()
        length = self.rig.data.bones[bone].length
        obj.parent, obj.parent_type, obj.parent_bone = self.rig, "BONE", bone
        obj.matrix_parent_inverse = Matrix.Translation((0, -length, 0))
        obj.matrix_basis = local
        return obj

    def head(self, up=0.0):
        """Where the eyes are in the set at the start: a point for the camera to look at. up in metres."""
        bpy.context.view_layer.update()
        e = Vector(self.rig["measures"]["eye"]) * (self.height / self.unit)
        now = self.acts[0][1]
        return tuple(self.root.matrix_world @ (e + Vector(now["hips"]) * self.height + Vector((0, 0, up))))

    # ---- the solver
    def _place(self, t):
        if not self.path:
            return None
        pts = [(a, Vector((*b[:2], 0))) for a, b in self.path]
        done, pos, head, moving = 0.0, pts[0][1], pts[1][1] - pts[0][1], False
        for (t0, a), (t1, b) in zip(pts, pts[1:]):
            f = max(0, min(1, (t - t0) / (t1 - t0)))
            done += (b - a).length * f
            if t >= t0:
                pos = a.lerp(b, f)
                if (b - a).length > .01:
                    head = b - a
                moving = 0 < f < 1 and (b - a).length > .01
        return pos, head, done, moving

    def _solve(self, t):
        """Rotation of every moved bone at second t, as the change from rest, in the body's own space."""
        u, at = self.unit, self.at
        s = _smooth(self.acts, t, lambda a, b, f: {k: _lerp(a[k], b[k], f) for k in a})
        s = dict(s)
        n = lambda k, sp=.35: noise.noise(Vector((t * sp, self.seed * 7.7 + k * 3.1, 0))) * self.still
        lean, nod, hips = Vector(s["lean"]), Vector(s["nod"]), Vector(s["hips"])
        lean += Vector((.8 * math.sin(t * 1.55) + 1.2 * n(1), 1.3 * n(2), 1.5 * n(3)))        # breath and balance
        nod += Vector((2.0 * n(4, .5), 1.6 * n(5, .4), 2.4 * n(6, .4)))
        hips += Vector((.006 * n(7, .25), 0, 0))
        place = self._place(t)
        if place:
            pos, head, dist, moving = place
            w = self._ease(t)
            half = self.stride / self.height                # one step, in body heights
            c = dist / (2 * self.stride)
            for side, off in (("l", 0.0), ("r", .5)):
                ph = (c + off) % 1.0
                if ph < .6:
                    fwd, up, pitch = half * .6 * (1 - 2 * ph / .6), 0, 0
                    pitch = 22 * max(0, 1 - ph / .1) - 30 * max(0, (ph - .42) / .18)
                    up = .030 * max(0, (ph - .42) / .18)
                else:
                    q = (ph - .6) / .4
                    e = q * q * (3 - 2 * q)
                    fwd, up, pitch = half * .6 * (2 * e - 1), .030 * (1 - q) + .055 * math.sin(math.pi * q), -30 * (1 - q) ** 2 + 22 * q ** 2
                sg = 1 if side == "l" else -1
                s["foot_" + side] = _lerp(s["foot_" + side], (sg * .045, -fwd, .043 + up), w)
                s["toes_" + side] = _lerp(s["toes_" + side], (sg * 7, pitch), w)
                swing = math.cos(2 * math.pi * (c + off))   # the arm goes against its own leg
                hx, hy, hz = s["hand_" + side]
                s["hand_" + side] = (hx, hy + .105 * swing * w, hz + .012 * abs(swing) * w)
            hips += Vector((0, 0, (-.022 + .010 * math.cos(4 * math.pi * c)) * w))
            lean += Vector((3 * w, 0, 7 * math.cos(2 * math.pi * c) * w))
        D, H = {}, {}
        rx = lambda a: Matrix.Rotation(math.radians(a), 3, "X")
        ry = lambda a: Matrix.Rotation(math.radians(a), 3, "Y")
        rz = lambda a: Matrix.Rotation(math.radians(a), 3, "Z")
        D["root"], H["root"] = Matrix.Identity(3), at["root"] + hips * u

        def go(b, turn=None):
            p = self.par[b]
            H[b] = H[p] + D[p] @ (at[b] - at[p])
            D[b] = turn if turn is not None else D[p]
        for i, b in enumerate(SPINE):
            f = (i + 1) / 5
            go(b, rz(lean.z * f) @ ry(lean.y * f) @ rx(lean.x * f))
        chest = D["spine01"]
        # head and eyes
        base = chest @ Matrix.Identity(3)
        aim = _smooth(self.looks, t, lambda a, b, f: (a, b, f)) if self.looks else None
        turn, up_ = Vector((0, 0, 0)), Vector((0, 0, 0))
        if aim is not None:
            inv = self.rig.matrix_world.inverted()

            def angles(x):
                if x is None:
                    return Vector((0, 0))
                x = x.face if isinstance(x, Person) else x              # another person: into the eyes
                p = x.matrix_world.translation if hasattr(x, "matrix_world") else Vector(x)
                eye = H["spine01"] + chest @ (Vector(self.rig["measures"]["eye"]) - at["spine01"])
                d = chest.inverted() @ ((inv @ p) - eye)
                return Vector((max(-75, min(75, math.degrees(math.atan2(d.x, -d.y)))), max(-45, min(45, math.degrees(math.atan2(d.z, math.hypot(d.x, d.y)))))))
            if isinstance(aim, tuple) and len(aim) == 3 and isinstance(aim[2], float) and not isinstance(aim[0], (int, float)):
                a, b, f = aim
                eyes, headw = min(1, f * 2.2), f             # the eyes get there first
                va, vb = angles(a), angles(b)
                want_e, want_h = va.lerp(vb, eyes), va.lerp(vb, headw)
            else:
                want_e = want_h = angles(aim)
            turn, up_ = want_h * .72, want_e
        yaw, pitch = turn[0] + nod.z, -turn[1] + nod.x
        for i, b in enumerate(NECK):
            f = (.14, .30, .48, 1)[i]
            go(b, base @ rz(yaw * f) @ rx(pitch * f) @ ry(nod.y * f))
        ey = Vector((0, 0)) if aim is None else Vector((up_[0] - turn[0], up_[1] - turn[1]))
        ey += Vector((1.6 * noise.cell(Vector((t * 1.3, self.seed, 0))) - .8, .8 * noise.cell(Vector((t * 1.1, self.seed, 5))) - .4)) * self.still
        self._gaze = Vector((max(-28, min(28, ey[0])), max(-20, min(20, ey[1]))))
        for b in ("eye.L", "eye.R"):
            D[b] = D["head"] @ rz(self._gaze[0]) @ rx(-self._gaze[1])
        # arms
        inv = self.rig.matrix_world.inverted()
        for side, S, sg in (("l", ".L", 1), ("r", ".R", -1)):
            target = Vector(s["hand_" + side]) * u
            if side in self.hands:
                own = target.copy()

                def where(x):
                    return own if x is None else inv @ (x.matrix_world.translation if hasattr(x, "matrix_world") else Vector(x))
                target = _smooth([(a, tuple(where(b))) for a, b in self.hands[side]], t, _lerp)
                target = Vector(target)
            target += Vector((.004 * n(11 + sg, .5), .004 * n(14 + sg, .5), .003 * math.sin(t * 1.55 - .4))) * u
            rise = max(0, min(1, (target.z / u - .72) / .3))
            go("clavicle" + S, chest @ ry(-sg * 16 * rise))
            go("shoulder01" + S)
            go("upperarm01" + S)
            a, e0, w0 = H["upperarm01" + S], at["lowerarm01" + S], at["wrist" + S]
            a0 = at["upperarm01" + S]
            joint, end = _limb(a, target, (e0 - a0).length, (w0 - e0).length, Vector(s["elbow_" + side]))
            bend0 = (e0 - a0).cross(w0 - e0)
            bend = (joint - a).cross(end - joint)
            if bend.length < 1e-6:
                bend = (joint - a).cross(Vector((0, -1, 0)))
            D["upperarm01" + S] = D["upperarm02" + S] = _frame(joint - a, bend) @ _frame(e0 - a0, bend0).transposed()
            fore = _frame(end - joint, bend) @ _frame(w0 - e0, bend0).transposed()
            f0 = (at["finger3-1" + S] - w0).normalized()
            p0 = (at["finger2-1" + S] - w0).cross(at["finger5-1" + S] - w0) * -sg      # out of the palm
            hand = _frame(Vector(s["fingers_" + side]), Vector(s["palm_" + side])) @ _frame(f0, p0).transposed()
            q = (fore.transposed() @ hand).to_quaternion()  # half of the twist belongs to the forearm, or the wrist wrings
            ax = (w0 - e0).normalized()
            tw = 2 * math.atan2(Vector((q.x, q.y, q.z)).dot(ax), q.w)
            tw = (tw + math.pi) % (2 * math.pi) - math.pi
            D["lowerarm01" + S] = fore @ Matrix.Rotation(tw * .25, 3, ax)
            D["lowerarm02" + S] = fore @ Matrix.Rotation(tw * .65, 3, ax)
            D["wrist" + S] = hand
            fist = s["fist_" + side] + .03 * n(20 + sg)
            across = f0.cross(p0).normalized()               # curling turns around the line of the knuckles
            for i in range(1, 6):
                go_ = hand
                for j in (1, 2, 3):
                    b = f"finger{i}-{j}{S}"
                    if i == 1:
                        go_ = go_ @ Matrix.Rotation(math.radians(fist * (10, 28, 40)[j - 1]), 3, across)
                    else:
                        go_ = go_ @ Matrix.Rotation(math.radians(fist * (74, 88, 60)[j - 1] * (.9 + .06 * i)), 3, across)
                    D[b] = go_
        # legs
        for side, S, sg in (("l", ".L", 1), ("r", ".R", -1)):
            go("pelvis" + S)
            go("upperleg01" + S)
            a, k0, f0 = H["upperleg01" + S], at["lowerleg01" + S], at["foot" + S]
            a0 = at["upperleg01" + S]
            joint, end = _limb(a, Vector(s["foot_" + side]) * u, (k0 - a0).length, (f0 - k0).length, Vector(s["knee_" + side]))
            bend0 = Vector((1, .2 * sg, 0))                  # the line the knee turns around
            bend = Vector(s["knee_" + side]).cross(end - a)
            bend = -bend if bend.x < 0 else bend
            if abs(bend.normalized().x) < .15:
                bend = Vector((.2, -sg, 0)) if bend.y * sg < 0 else Vector((.2, sg, 0))
            D["upperleg01" + S] = D["upperleg02" + S] = _frame(joint - a, bend) @ _frame(k0 - a0, bend0).transposed()
            D["lowerleg01" + S] = D["lowerleg02" + S] = _frame(end - joint, bend) @ _frame(f0 - k0, bend0).transposed()
            yaw_, pit = s["toes_" + side]
            D["foot" + S] = rz(yaw_ - 5 * sg) @ rx(-pit)
        return D, H["root"] - at["root"]

    def _ease(self, t):
        """0 standing, 1 in full stride, with soft starts and stops."""
        w = 0
        for (t0, a), (t1, b) in zip(self.path, self.path[1:]):
            if (Vector((*b[:2], 0)) - Vector((*a[:2], 0))).length > .01:
                w = max(w, min(1, max(0, (t - t0 + .15) / .45), max(0, (t1 + .15 - t) / .45)))
        return w

    def _face(self, t, blinks, units):
        out = {k: 0.0 for k in units}
        now = _smooth(self.feels, t, lambda a, b, f: {k: _lerp(a.get(k, 0.0), b.get(k, 0.0), f) for k in {*a, *b}})
        for k, v in now.items():
            out[k] = v * (1 + .10 * noise.noise(Vector((t * .8, self.seed, len(k)))))
        g = self._gaze[1]
        for side in ("Left", "Right"):                      # a resting face: lids a little lowered, not a stare
            wide = out.get("eyeWide" + side, 0)
            out["eyeBlink" + side] = out.get("eyeBlink" + side, 0) + .13 * max(0, 1 - 2 * wide)
            out["eyeSquint" + side] = out.get("eyeSquint" + side, 0) + .10 * max(0, 1 - 2 * wide)
            out["eyeLookDown" + side] = max(out.get("eyeLookDown" + side, 0), max(0, -g / 24))
            out["eyeLookUp" + side] = max(0, g / 30)
            for b in blinks:
                d = abs(t - b)
                if d < .11:
                    out["eyeBlink" + side] = max(out.get("eyeBlink" + side, 0), 1 - (d / .11) ** 2)
            out["eyeBlink" + side] = min(1, out.get("eyeBlink" + side, 0))
        for a, b, k in self.talks:
            if a <= t <= b:
                edge = min(1, (t - a) / .15, (b - t) / .2)
                f = lambda i, sp: max(0, .5 + .9 * noise.noise(Vector((t * sp, self.seed * 3.3, i * 5.0))))
                syll = abs(math.sin(math.pi * t * 4.1 + 2 * noise.noise(Vector((t * 1.7, 1, self.seed)))))
                out["jawOpen"] = out.get("jawOpen", 0) + .24 * syll * f(1, 2.1) * edge * k
                out["mouthFunnel"] = .35 * f(2, 2.9) * syll * edge * k
                out["mouthPucker"] = .25 * f(3, 2.3) * (1 - syll) * edge * k
                for m, v in (("mouthLowerDown", .30 * syll * f(4, 3.1)), ("mouthUpperUp", .16 * syll * f(5, 2.7)), ("mouthStretch", .14 * f(6, 2.0))):
                    for side in ("Left", "Right"):
                        out[m + side] = out.get(m + side, 0) + v * edge * k
        return out

    def lighten(self, scene):
        """Hair as fine as this shot can show. Every strand is drawn again for every light's shadow, so away from a close-up
        hair casts none and is fewer, thicker strands: the same picture in less than half the time (28 Dec 2026)."""
        cam, now, size = scene.camera, scene.frame_current, 0
        for f in {scene.frame_start, (scene.frame_start + scene.frame_end) // 2, scene.frame_end}:
            scene.frame_set(f)
            far = (cam.matrix_world.translation - self.face.matrix_world.translation).length
            size = max(size, .22 * cam.data.lens / (36 * max(far, .1)))     # the head's share of the picture's height
        scene.frame_set(now)
        if size > .30:
            return
        keep, thick = (3, 1.7) if size < .17 else (2, 1.4)
        for o in self.objs:
            for m in o.modifiers:                           # the finest smoothing shows only in a close-up and costs 0.7 GB for two
                if m.type == "SUBSURF" and o.get("part") != "eyes" and o.get("garment") not in ("shawl", "veil"):
                    m.show_render = False
            if o.type != "CURVES":
                continue
            o.visible_shadow = False
            d = o.data
            if len(d.curves) > 6000:
                d.remove_curves(indices=[i for i in range(len(d.curves)) if i % keep])
                r = np.empty(len(d.points), dtype=np.float32)
                d.attributes["radius"].data.foreach_get("value", r)
                d.attributes["radius"].data.foreach_set("value", r * thick)

    def finish(self, dur):
        """Write the keyframes. The kit calls this once, when the scene is built."""
        view = bpy.context.view_layer
        pb = self.rig.pose.bones
        times = [i / 10 for i in range(int(dur * 10) + 2)]
        quats, locs, faces = {}, [], []
        rnd = random.Random(self.seed * 31 + 7)
        blinks, b = [], rnd.uniform(.6, 2.2)
        while b < dur + 1:
            blinks.append(b)
            if rnd.random() < .18:
                blinks.append(b + .28)
            b += rnd.uniform(2.2, 5.0)
        if self.path:
            last = None
            for t in times:
                pos, head, _, _ = self._place(t)
                yaw = math.atan2(head.x, -head.y)
                if last is not None:
                    yaw = last + ((yaw - last + math.pi) % (2 * math.pi) - math.pi) * .45      # turns take a few steps
                last = yaw
                self.root.location = (pos.x, pos.y, self.root.location.z)
                self.root.rotation_euler = (0, 0, yaw)
                self.root.keyframe_insert("location", frame=1 + t * K.FPS)
                self.root.keyframe_insert("rotation_euler", frame=1 + t * K.FPS)
        gazes = []
        scene = bpy.context.scene
        moving = bool(self.path or self.hands or any(hasattr(x, "matrix_world") for _, x in self.looks) or self.root.animation_data)
        view.update()
        for t in times:
            if moving:
                scene.frame_set(int(1 + t * K.FPS))
            D, off = self._solve(t)
            gazes.append(self._gaze.copy())
            for n, d in D.items():
                p = self.par[n]
                while p and p not in D:
                    p = self.par[p]
                r = self.rest[n].to_3x3()
                q = (r.transposed() @ (D[p].transposed() if p else Matrix.Identity(3)) @ d @ r).to_quaternion()
                quats.setdefault(n, []).append(q)
            locs.append(self.rest["root"].to_3x3().transposed() @ off)
        for n, qs in quats.items():
            pb[n].rotation_mode = "QUATERNION"
            for a, b in zip(qs, qs[1:]):
                if a.dot(b) < 0:
                    b.negate()
            self._keys(self.rig, f'pose.bones["{n}"].rotation_quaternion', times, [tuple(q) for q in qs])
        self._keys(self.rig, 'pose.bones["root"].location', times, [tuple(v) for v in locs])
        # the face, in finer steps: a blink is over in six frames
        units = {k for _, f in self.feels for k in f}
        fine = [i / 15 for i in range(int(dur * 15) + 2)]
        for t in fine:
            self._gaze = gazes[min(len(gazes) - 1, int(t * 10))]
            faces.append(self._face(t, blinks, units))
        used = {k for f in faces for k, v in f.items() if v > .003}
        for o in self.objs:
            if o.type == "MESH" and o.data.shape_keys:
                kb = o.data.shape_keys.key_blocks
                for k in used:
                    if k in kb:
                        self._keys(o.data.shape_keys, f'key_blocks["{k}"].value', fine, [(max(0.0, min(1.0, f.get(k, 0.0))),) for f in faces])
        scene.frame_set(1)

    @staticmethod
    def _keys(holder, path, times, values):
        """Whole curves at once: hundreds of times quicker than keyframe_insert."""
        if not holder.animation_data:
            holder.animation_data_create()
        ad = holder.animation_data
        if not ad.action:
            ad.action = bpy.data.actions.new("act")
        for i in range(len(values[0])):
            fc = ad.action.fcurve_ensure_for_datablock(holder, path, index=i)
            fc.keyframe_points.clear()
            fc.keyframe_points.add(len(times))
            co = np.empty(len(times) * 2, dtype=np.float32)
            co[0::2], co[1::2] = [1 + t * K.FPS for t in times], [v[i] for v in values]
            fc.keyframe_points.foreach_set("co", co)
            fc.update()
