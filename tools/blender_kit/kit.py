"""Reelsmith's Blender kit: the realistic look of the `blender` art style, as functions an episode's scenes call.

Runs INSIDE Blender (5.1 or newer). Never imported by the other tools. An episode's scene is one file,
storyboard/blender/sNN.py, with one function:

    def build(K, dur):            # K = this module, dur = the scene's length in seconds
        ...                       # make the set, light it, animate it with K.key(), place K.camera()

tools/blender_scenes.py renders the storyboard still and the clip from it; `preview()` below renders one test frame from a
live Blender (the MCP connection). Same code in both, so what was tested is what gets rendered.

The look is the 12 realism passes of the realistic-video skill, in its order. Every helper asks `on("<pass>")` first, so a
test frame can be made with only the first few passes (`preview(..., upto=5)`, `blender_scenes --passes`) and a pass that
looks wrong is easy to spot. Units are metres and seconds, Z is up, the camera looks along +Y by habit.
"""
import importlib.util
import json
import math
import os
import pathlib
import random
import sys

import bpy
from mathutils import Vector, noise

ENGINE = pathlib.Path(__file__).resolve().parents[2]
ASSETS = ENGINE / ".cache" / "blender-assets"
PASSES = ["textures", "normal", "roughness", "sun", "soft_shadows", "ao", "sss", "reflections", "fog", "bloom",
          "motion_blur", "aces"]
FPS = 30
MODEL_POLYGONS = 250_000                                  # a downloaded model above this is thinned out to it
MAX_POLYGONS = 4_000_000                                  # all copies counted; more takes many seconds a frame
_on = set(PASSES)
_finish = {}


def on(name):
    return name in _on


# ---------------------------------------------------------------- materials (passes 1, 2, 3, 6, 7)
def _nt(mat):
    mat.use_nodes = True                       # the default from Blender 6; still needed on 5.x
    return mat.node_tree


def _noise(nt, scale, detail=8, rough=0.6, distortion=0.0):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    n.inputs["Distortion"].default_value = distortion
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    return n.outputs["Factor"]


def _ramp(nt, fac, lo, hi, a=0.0, b=1.0):
    r = nt.nodes.new("ShaderNodeMapRange")
    r.interpolation_type = "SMOOTHSTEP"
    for i, v in zip(("From Min", "From Max", "To Min", "To Max"), (lo, hi, a, b)):
        r.inputs[i].default_value = v
    nt.links.new(fac, r.inputs["Value"])
    return r.outputs["Result"]


def _mix(nt, fac, a, b, blend="MIX"):
    """Colour mix. a, b: a socket or an (r, g, b)."""
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type, m.blend_type = "RGBA", blend
    ins = [i for i in m.inputs if i.type == "RGBA"]
    for sock, v in zip(ins, (a, b)):
        if hasattr(v, "node"):
            nt.links.new(v, sock)
        else:
            sock.default_value = (*v[:3], 1)
    f = next(i for i in m.inputs if i.type == "VALUE")
    if hasattr(fac, "node"):
        nt.links.new(fac, f)
    else:
        f.default_value = fac
    return next(o for o in m.outputs if o.type == "RGBA")


def _occlude(nt, col, amount, distance):
    """Pass 6: extra darkening in gaps and at contact points, on top of what the ray tracing already gives."""
    if not on("ao") or amount <= 0:
        return col
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = distance
    ao.samples = 8
    inv = _ramp(nt, ao.outputs["AO"], 0.0, 0.9, amount, 0.0)
    return _mix(nt, inv, col, (0.02, 0.015, 0.01))


def material(name, color, rough=0.6, metal=0.0, dirt=0.35, dirt_color=(0.10, 0.07, 0.045), bump=0.25, scale=4.0,
             sss=0.0, sss_color=(1.0, 0.35, 0.15), glow=None, glow_strength=0.0, glass=0.0, coat=0.0, ao=0.5):
    """A worn, real-looking surface made in code.
    dirt 0..1 how much stain and wear; bump relief depth; scale of the detail (bigger = finer); sss > 0 for skin, wax,
    leaves, thin cloth; glow for flames and lamps; glass 0..1 see-through; coat for varnish or a wet film."""
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    b = nt.nodes["Principled BSDF"]
    col = color
    big = _noise(nt, scale * 0.6, 10, 0.65, 0.4)
    fine = _noise(nt, scale * 9, 6, 0.6)
    if on("textures"):
        shade = tuple(c * 0.62 for c in color[:3])
        col = _mix(nt, _ramp(nt, fine, 0.3, 0.75, 0.0, 0.7), color, shade)
        if dirt > 0:
            col = _mix(nt, _ramp(nt, big, 0.62 - dirt * 0.25, 0.78, 0.0, min(1.0, 0.35 + dirt)), col, dirt_color)
    col = _occlude(nt, col, ao, 0.25)
    if hasattr(col, "node"):
        nt.links.new(col, b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = (*col[:3], 1)
    if on("normal") and bump > 0:
        prev = None
        for src, dist, st in ((big, 0.03, bump), (fine, 0.006, bump * 0.9)):
            bn = nt.nodes.new("ShaderNodeBump")
            bn.inputs["Strength"].default_value = min(1.0, st)
            bn.inputs["Distance"].default_value = dist
            nt.links.new(src, bn.inputs["Height"])
            if prev:
                nt.links.new(prev, bn.inputs["Normal"])
            prev = bn.outputs["Normal"]
        nt.links.new(prev, b.inputs["Normal"])
    b.inputs["Roughness"].default_value = rough
    if on("roughness"):
        nt.links.new(_ramp(nt, big, 0.3, 0.7, max(0.03, rough - 0.2), min(1.0, rough + 0.22)), b.inputs["Roughness"])
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.08
    if sss > 0 and on("sss"):
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = sss_color
        b.inputs["Subsurface Scale"].default_value = 0.05
    if glass > 0:
        b.inputs["Transmission Weight"].default_value = glass
        b.inputs["Roughness"].default_value = min(rough, 0.15)
        mat.use_raytrace_refraction = True
    if glow:
        b.inputs["Emission Color"].default_value = (*glow[:3], 1)
        b.inputs["Emission Strength"].default_value = glow_strength
    return mat


def leaf(name, color, light=0.5):
    """Thin material the sun shines through (pass 7): leaves, petals, a sail, a curtain, paper."""
    mat = material(name, color, rough=0.55, dirt=0.15, bump=0.15, scale=14, ao=0.2)
    if on("sss"):
        nt = mat.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
        tr.inputs["Color"].default_value = (*[min(1, c * 1.7) for c in color[:3]], 1)
        mx = nt.nodes.new("ShaderNodeMixShader")
        mx.inputs[0].default_value = light
        nt.links.new(nt.nodes["Principled BSDF"].outputs[0], mx.inputs[1])
        nt.links.new(tr.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs["Surface"])
    mat.use_backface_culling = False
    return mat


def _asset(kind, aid):
    d = ASSETS / kind / aid
    if not (d / "asset.json").is_file():
        raise RuntimeError(f"asset not here yet, run:  python reel.py blender get {kind} {aid}")
    return d, json.loads((d / "asset.json").read_text(encoding="utf-8"))


def _img(path, data=False):
    im = bpy.data.images.load(str(path), check_existing=True)
    if data:
        im.colorspace_settings.name = "Non-Color"
    return im


def pbr(aid, size=2.0, wet=0.0, tint=None, bump=1.0, ao=0.4):
    """A photographed CC0 surface (`python reel.py blender find texture <words>`, then `get texture <id>`), laid on any
    shape without UVs. size = metres one repeat covers. wet 0..1 = puddles and a wet film (pass 8)."""
    d, info = _asset("texture", aid)
    mat = bpy.data.materials.new("pbr-" + aid)
    nt = _nt(mat)
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / size,) * 3
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def tex(key, data):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image, t.projection, t.projection_blend = _img(d / info["files"][key], data), "BOX", 0.25
        nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t.outputs["Color"]
    col = tex("diffuse", False) if on("textures") else (0.4, 0.38, 0.35)
    if tint:
        col = _mix(nt, 1.0, col, tint, "MULTIPLY")
    rough = None
    if "rough" in info["files"] and on("roughness"):
        rough = tex("rough", True)
    puddle = None
    if wet > 0 and on("reflections"):                       # soaked patches: darker, and mirror-smooth where water stands
        puddle = _ramp(nt, _noise(nt, 0.55, 5, 0.5), 0.62 - wet * 0.3, 0.70 - wet * 0.3)
        geo, sep = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geo.outputs["True Normal"], sep.inputs[0])
        flat = nt.nodes.new("ShaderNodeMath")               # water never lies on a slope or a wall
        flat.operation = "MULTIPLY"
        nt.links.new(puddle, flat.inputs[0])
        nt.links.new(_ramp(nt, sep.outputs["Z"], 0.988, 0.998), flat.inputs[1])
        puddle = flat.outputs[0]
        col = _mix(nt, puddle, col, _mix(nt, 1.0, col, (0.35, 0.33, 0.32), "MULTIPLY"))
        r = _mix(nt, puddle, rough or (0.7,) * 3, (0.02,) * 3)
        rough = r
    col = _occlude(nt, col, ao, 0.3)
    if hasattr(col, "node"):
        nt.links.new(col, b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = (*col[:3], 1)
    if rough:
        nt.links.new(rough, b.inputs["Roughness"])
    if "normal" in info["files"] and on("normal"):
        # height from the photo's own relief map: works with box projection, where a tangent normal map would not
        h = tex("disp", True) if "disp" in info["files"] else tex("rough", True)
        bn = nt.nodes.new("ShaderNodeBump")
        bn.inputs["Distance"].default_value = 0.02 * size
        bn.inputs["Strength"].default_value = min(1.0, 0.7 * bump)
        nt.links.new(h, bn.inputs["Height"])
        if puddle:                                          # standing water is flat
            nt.links.new(_ramp(nt, puddle, 0, 1, min(1.0, 0.7 * bump), 0.0), bn.inputs["Strength"])
        nt.links.new(bn.outputs["Normal"], b.inputs["Normal"])
    return mat


# ---------------------------------------------------------------- shapes
def _done(o, name, mat, smooth):
    o.name = name or o.name
    if mat:
        o.data.materials.clear()
        o.data.materials.append(mat)
    if smooth and o.type == "MESH":
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def shape(kind, loc=(0, 0, 0), size=(1, 1, 1), rot=(0, 0, 0), mat=None, name=None, bevel=0.02, smooth=None, parent=None):
    """kind: box, ball, cylinder, cone, torus, plane. size = full width, depth, height in metres; rot in degrees.
    Real edges are never razor sharp: bevel (metres) rounds them so they catch the light."""
    ops = bpy.ops.mesh
    {"box": lambda: ops.primitive_cube_add(size=1), "ball": lambda: ops.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.5),
     "cylinder": lambda: ops.primitive_cylinder_add(vertices=48, radius=0.5, depth=1),
     "cone": lambda: ops.primitive_cone_add(vertices=48, radius1=0.5, radius2=0, depth=1),
     "torus": lambda: ops.primitive_torus_add(major_radius=0.4, minor_radius=0.1, major_segments=64, minor_segments=20),
     "plane": lambda: ops.primitive_plane_add(size=1)}[kind]()
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.location, o.rotation_euler = loc, [math.radians(a) for a in rot]
    if bevel and kind in ("box", "cylinder"):
        m = o.modifiers.new("bevel", "BEVEL")
        m.width, m.segments, m.limit_method = min(bevel, min(size) * 0.3), 3, "ANGLE"
    if parent:
        o.parent = parent
    return _done(o, name, mat, kind != "plane" if smooth is None and kind != "box" else bool(smooth))


def lathe(profile, loc=(0, 0, 0), mat=None, name=None, steps=64, parent=None):
    """A turned object (pot, lamp, pillar, bell, bowl) from its outline: [(radius, height), …] bottom to top."""
    verts, faces, n = [], [], len(profile)
    for i in range(steps):
        a = 2 * math.pi * i / steps
        verts += [(r * math.cos(a), r * math.sin(a), z) for r, z in profile]
    for i in range(steps):
        j = (i + 1) % steps
        faces += [(i * n + k, j * n + k, j * n + k + 1, i * n + k + 1) for k in range(n - 1)]
    me = bpy.data.meshes.new(name or "lathe")
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new(name or "lathe", me)
    bpy.context.collection.objects.link(o)
    o.location = loc
    if parent:
        o.parent = parent
    s = o.modifiers.new("sub", "SUBSURF")
    s.levels = s.render_levels = 2
    return _done(o, name, mat, True)


def terrain(size=60, height=0.6, scale=0.15, mat=None, seed=1, flat_radius=4.0, loc=(0, 0, 0), detail=160):
    """Uneven ground. Stays level within flat_radius of the middle, where the action stands."""
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=detail, y_subdivisions=detail, size=size, location=loc)
    o = bpy.context.object
    for v in o.data.vertices:
        d = math.hypot(v.co.x, v.co.y)
        k = min(1.0, max(0.0, (d - flat_radius) / max(flat_radius, 1)))
        v.co.z = height * k * noise.fractal(Vector((v.co.x * scale + seed * 17, v.co.y * scale, 0)), 1.0, 2.0, 5)
    return _done(o, "ground", mat, True)


def scatter(make, n, area, seed=1, avoid=1.5, scale=(0.7, 1.3), z=0.0):
    """n copies of one object (or of a list) over area ((x0, x1), (y0, y1)), each turned and sized differently.
    Copies share their mesh, so hundreds are cheap. Nothing lands within `avoid` metres of the middle."""
    rnd = random.Random(seed)
    src = make if isinstance(make, (list, tuple)) else [make]
    out = []
    while len(out) < n:
        x, y = rnd.uniform(*area[0]), rnd.uniform(*area[1])
        if math.hypot(x, y) < avoid:
            continue
        o = rnd.choice(src)
        c = _copy(o)
        c.location = (x, y, z + o.location.z)
        c.rotation_euler.z += rnd.uniform(0, 6.283)
        k = rnd.uniform(*scale)
        c.scale = [s * k for s in o.scale]
        out.append(c)
    return out


def _copy(o):
    c = o.copy()
    bpy.context.collection.objects.link(c)
    for ch in o.children:
        d = _copy(ch)
        d.parent = c
    return c


def model(aid, loc=(0, 0, 0), rot=0, scale=1.0, name=None):
    """A scanned or hand-made CC0 model (`python reel.py blender find model <words>`, then `get model <id>`).
    Returns an empty that holds it: move, turn and animate that."""
    d, info = _asset("model", aid)
    before = set(bpy.data.objects)
    light = d / "light.blend"
    if light.is_file():
        with bpy.data.libraries.load(str(light)) as (src, dst):
            dst.objects = src.objects
        for o in dst.objects:
            bpy.context.collection.objects.link(o)
    else:
        bpy.ops.import_scene.gltf(filepath=str(d / info["files"]["gltf"]))
    new = [o for o in bpy.data.objects if o not in before]
    total = sum(len(o.data.polygons) for o in new if o.type == "MESH")
    if total > MODEL_POLYGONS and not light.is_file():      # once per model: thin it out and keep the light copy
        dg = bpy.context.evaluated_depsgraph_get
        for o in new:
            if o.type == "MESH":
                m = o.modifiers.new("light", "DECIMATE")
                m.ratio = MODEL_POLYGONS / total
                me = bpy.data.meshes.new_from_object(o.evaluated_get(dg()))
                o.modifiers.remove(m)
                o.data = me
        bpy.data.libraries.write(str(light), set(new), compress=True)
    for m in {s.material for o in new for s in o.material_slots if s.material}:
        if m.surface_render_method == "BLENDED":            # leaves: sorted transparency is slow and casts no proper shadow
            m.surface_render_method = "DITHERED"
    root = bpy.data.objects.new(name or aid, None)
    bpy.context.collection.objects.link(root)
    for o in new:
        if o.parent is None:
            o.parent = root
    root.location, root.rotation_euler, root.scale = loc, (0, 0, math.radians(rot)), (scale,) * 3
    return root


# Joints of a standing person 1.0 tall, facing -Y (toward the usual camera): (x, y, z) and thickness.
BODY = {"hip": ((0, 0, .53), .078), "belly": ((0, 0, .62), .074), "chest": ((0, 0, .74), .088), "neck": ((0, 0, .835), .036), "nape": ((0, -.004, .885), .032),
        "l_sho": ((.098, 0, .80), .040), "l_elb": ((.125, .01, .645), .028), "l_wri": ((.135, -.03, .50), .020), "l_han": ((.135, -.045, .45), .023),
        "r_sho": ((-.098, 0, .80), .040), "r_elb": ((-.125, .01, .645), .028), "r_wri": ((-.135, -.03, .50), .020), "r_han": ((-.135, -.045, .45), .023),
        "l_leg": ((.050, 0, .49), .060), "l_kne": ((.055, -.01, .28), .040), "l_ank": ((.055, .01, .038), .026), "l_toe": ((.06, -.075, .016), .020),
        "r_leg": ((-.050, 0, .49), .060), "r_kne": ((-.055, -.01, .28), .040), "r_ank": ((-.055, .01, .038), .026), "r_toe": ((-.06, -.075, .016), .020)}
BONES = [("hip", "belly"), ("belly", "chest"), ("chest", "neck"), ("neck", "nape"),
         ("chest", "l_sho"), ("l_sho", "l_elb"), ("l_elb", "l_wri"), ("l_wri", "l_han"),
         ("chest", "r_sho"), ("r_sho", "r_elb"), ("r_elb", "r_wri"), ("r_wri", "r_han"),
         ("hip", "l_leg"), ("l_leg", "l_kne"), ("l_kne", "l_ank"), ("l_ank", "l_toe"),
         ("hip", "r_leg"), ("r_leg", "r_kne"), ("r_kne", "r_ank"), ("r_ank", "r_toe")]


def person(*a, **k):
    """A whole person with a real-looking face, who can act, feel, look, talk and walk: everything is in people.py."""
    import people
    return people.person(*a, **k)


def figure(loc=(0, 0, 0), height=1.7, rot=0, mat=None, poses=None, name="figure", skin=None, hair=None, robe=None):
    """A plain human form with no face: carved statues, and crowds far away. Anyone the viewer meets is a person().
    mat: the upper clothes; skin, hair: materials for the head; robe: a cloth wrapped from the waist to the shins.
    poses: [(second, {joint: (x, y, z), …}), …], joints from BODY at height 1.0; joints left out stay standing."""
    names = list(BODY)
    me = bpy.data.meshes.new(name)
    me.from_pydata([BODY[j][0] for j in names], [(names.index(a), names.index(b)) for a, b in BONES], [])
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    o.modifiers.new("skin", "SKIN").use_smooth_shade = True
    for i, j in enumerate(names):
        me.skin_vertices[0].data[i].radius = (BODY[j][1],) * 2
    me.skin_vertices[0].data[0].use_root = True
    s = o.modifiers.new("sub", "SUBSURF")
    s.levels = s.render_levels = 2
    # Bake the body once. Left live, the skin modifier rebuilds its faces every frame and the body shatters in motion blur.
    baked = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    o.modifiers.clear()
    o.data = baked
    for p in baked.polygons:
        p.use_smooth = True
    if poses:
        import numpy as np
        rest = np.array([BODY[j][0] for j in names])
        v = np.empty(len(baked.vertices) * 3)
        baked.vertices.foreach_get("co", v)
        v = v.reshape(-1, 3)
        near, along = [], []                                # how much each bone moves each point, and where along the bone
        for x, y in BONES:
            pa, pb = rest[names.index(x)], rest[names.index(y)]
            u = np.clip((v - pa) @ (pb - pa) / ((pb - pa) @ (pb - pa)), 0, 1)
            near.append(1 / (np.linalg.norm(v - (pa + u[:, None] * (pb - pa)), axis=1) + 0.004) ** 5)
            along.append(u)
        near = np.array(near) / np.sum(near, axis=0)
        o.shape_key_add(name="stand")
        ts = [q[0] for q in poses]
        for k, (t, p) in enumerate(poses):
            move = np.array([p.get(j, BODY[j][0]) for j in names]) - rest
            co = v.copy()
            for (x, y), w, u in zip(BONES, near, along):
                co += w[:, None] * ((1 - u)[:, None] * move[names.index(x)] + u[:, None] * move[names.index(y)])
            sk = o.shape_key_add(name=f"pose{k}")
            sk.data.foreach_set("co", co.ravel())
            track = [(ts[k - 1], 0.0)] if k else []
            track.append((t, 1.0))
            if k + 1 < len(ts):
                track.append((ts[k + 1], 0.0))
            key(sk, "value", track)
    o.location, o.rotation_euler, o.scale = loc, (0, 0, math.radians(rot)), (height,) * 3
    if mat:
        o.data.materials.append(mat)
    skin = skin or material("skin", (.27, .13, .075), rough=.5, dirt=0, bump=.1, scale=20, sss=.25)
    hair = hair or material("hair", (.012, .009, .007), rough=.55, dirt=0, bump=.7, scale=22)
    shape("ball", (0, -.010, .934), (.090, .112, .134), mat=skin, name="head", parent=o)
    shape("ball", (0, .008, .946), (.100, .114, .122), (14, 0, 0), hair, "hair", parent=o)
    for side in (-1, 1):
        shape("ball", (side * .046, -.004, .928), (.012, .026, .036), (0, side * 12, 0), skin, "ear", parent=o)
    if robe:
        rows, around = 14, 96
        vs = []
        for i in range(rows + 1):
            f = i / rows
            z, w = .585 - f * .475, .098 + .040 * f ** .8
            for k in range(around):
                a = 2 * math.pi * k / around
                fold = 1 + f * (.055 * math.sin(a * 9 + 1.7 * math.sin(a * 2)) + .03 * math.sin(a * 17 + 2))
                vs.append((w * fold * math.cos(a), w * (.80 + .45 * f) * fold * math.sin(a), z))
        fs = [(i * around + k, i * around + (k + 1) % around, (i + 1) * around + (k + 1) % around, (i + 1) * around + k)
              for i in range(rows) for k in range(around)]
        rm = bpy.data.meshes.new("robe")
        rm.from_pydata(vs, [], fs)
        r = bpy.data.objects.new("robe", rm)
        bpy.context.collection.objects.link(r)
        r.parent = o
        r.modifiers.new("thick", "SOLIDIFY").thickness = .004
        _done(r, "robe", robe, True)
    return o


# ---------------------------------------------------------------- light (passes 4, 5, 8, 9)
def kelvin(k):
    """Colour of a light by its temperature: flame 1900, lamp 2700, low sun 3500, noon 5600, shade 8000, moon 9500."""
    t = k / 100
    r = 255 if t <= 66 else 329.7 * (t - 60) ** -0.1332
    g = 99.47 * math.log(t) - 161.12 if t <= 66 else 288.12 * (t - 60) ** -0.0755
    b = 255 if t >= 66 else 0 if t <= 19 else 138.52 * math.log(t - 10) - 305.04
    return tuple((min(255, max(0, c)) / 255) ** 2.2 for c in (r, g, b))


def _world():
    w = bpy.data.worlds.new("sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    w.use_sun_shadow = False                              # K.sun() is the shadow-casting sun; never two
    return w.node_tree


def sun(elevation=9, direction=60, strength=4.0, temp=3300, softness=1.5):
    """Passes 4 and 5: the one key light. elevation in degrees above the horizon; direction it comes FROM, seen from the
    camera: 0 behind the subject (backlight), 90 from the right, -90 from the left, 180 from behind the camera."""
    if not on("sun"):
        elevation, strength, temp = 55, 2.5, 5600
    li = bpy.data.lights.new("sun", "SUN")
    li.energy, li.color = strength, kelvin(temp)
    li.angle = math.radians(softness if on("soft_shadows") else 0.0)
    o = bpy.data.objects.new("sun", li)
    bpy.context.collection.objects.link(o)
    e, a = math.radians(elevation), math.radians(direction)
    frm = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    o.rotation_euler = frm.to_track_quat("Z", "Y").to_euler()
    return o


def sky(elevation=9, direction=60, strength=0.12, dust=2.0):
    """A physical daylight sky that matches sun() (give both the same elevation and direction)."""
    nt = _world()
    s = nt.nodes.new("ShaderNodeTexSky")
    s.sky_type = "MULTIPLE_SCATTERING"
    s.sun_disc = False
    s.sun_elevation, s.sun_rotation = math.radians(elevation), math.radians(direction)
    s.aerosol_density = dust
    bg = nt.nodes["Background"]
    bg.inputs["Strength"].default_value = strength
    nt.links.new(s.outputs[0], bg.inputs["Color"])


def golden_hour(direction=50, elevation=8, sun_strength=4.5, sky_strength=0.10, dust=2.5):
    """Low warm sun and its sky. The default light for outdoor day scenes."""
    sky(elevation, direction, sky_strength, dust)
    return sun(elevation, direction, sun_strength)


def night(direction=-40, elevation=38, moon=0.35, sky_color=(0.010, 0.016, 0.035)):
    """Moonlight and a dark blue sky. Add the scene's real light with lamp(): flame, window, street lamp."""
    ambient(sky_color, 1.0)
    return sun(elevation, direction, moon, 8500, 0.6) if on("sun") else None


def ambient(color=(0.05, 0.05, 0.055), strength=1.0):
    """Plain fill for rooms and overcast days."""
    bg = _world().nodes["Background"]
    bg.inputs["Color"].default_value = (*color, 1)
    bg.inputs["Strength"].default_value = strength


def hdri(aid, strength=0.6, turn=0):
    """A photographed CC0 sky or room as light and reflections (`python reel.py blender find hdri <words>`, `get hdri <id>`)."""
    d, info = _asset("hdri", aid)
    nt = _world()
    tc, mp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value[2] = math.radians(turn)
    t = nt.nodes.new("ShaderNodeTexEnvironment")
    t.image = _img(d / info["files"]["hdr"])
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
    nt.links.new(t.outputs["Color"], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = strength


def lamp(loc, power=80, temp=1900, size=0.06, flicker=0.0, dur=10, seed=1, parent=None):
    """A real light source in the picture. power in Blender watts: 60 to 150 for a
    flame that lights a room corner, more than a real one, or the film curve swallows it. flicker 0..1 for flames (0.25 is a calm oil lamp)."""
    li = bpy.data.lights.new("lamp", "POINT")
    li.energy, li.color, li.shadow_soft_size = power, kelvin(temp), size if on("soft_shadows") else 0.0
    o = bpy.data.objects.new("lamp", li)
    bpy.context.collection.objects.link(o)
    o.location = loc
    if parent:
        o.parent = parent
    if flicker:
        key(li, "energy", [(i / 10, power * (1 + flicker * noise.noise(Vector((i * 0.37, seed * 9.1, 0)))))
                           for i in range(int(dur * 10) + 1)], ease="LINEAR")
    return o


def window(loc, size=(1.2, 1.8), aim=(0, 0, 1), power=300, temp=5200):
    """Daylight through a window or door: a large soft light that points at `aim`."""
    li = bpy.data.lights.new("window", "AREA")
    li.shape, li.size, li.size_y = "RECTANGLE", size[0], size[1]
    li.energy, li.color = power, kelvin(temp)
    o = bpy.data.objects.new("window", li)
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def fog(density=0.012, color=(1, 0.93, 0.84), size=(80, 80, 14), loc=(0, 20, 0), top=0.85):
    """Pass 9: haze that thins out upward, for depth and light shafts. Keep it low: 0.005 clear, 0.02 misty, 0.06 smoke."""
    if not on("fog") or density <= 0:
        return None
    bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0], loc[1], loc[2] + size[2] / 2 - 0.5))
    o = bpy.context.object
    o.name, o.scale = "fog", size
    mat = bpy.data.materials.new("fog")
    nt = _nt(mat)
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*color, 1)
    v.inputs["Anisotropy"].default_value = 0.45
    tc, sep = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(_ramp(nt, sep.outputs["Z"], 0.0, top, density, 0.0), v.inputs["Density"])
    nt.links.new(v.outputs[0], next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL").inputs["Volume"])
    o.data.materials.append(mat)
    o.visible_shadow = False
    return o


# ---------------------------------------------------------------- movement and camera (pass 11)
def _curves(id_):
    ad = id_.animation_data
    act, slot = ad.action, ad.action_slot
    for layer in act.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot)
            if bag:
                yield from bag.fcurves


def key(target, prop, track, ease="BEZIER"):
    """Animate a value: track = [(second, value), …]. prop: "location", "rotation" (degrees), "scale", "energy", …
    ease: BEZIER starts and stops softly (people, cameras), LINEAR is steady (wheels, rivers), "BOUNCE", "BACK", …"""
    rot = prop == "rotation"
    prop = "rotation_euler" if rot else prop
    for t, v in track:
        if rot:
            v = [math.radians(a) for a in v]
        elif prop == "scale" and isinstance(v, (int, float)):
            v = (v, v, v)
        setattr(target, prop, v)
        target.keyframe_insert(prop, frame=1 + t * FPS)
    holder = target.id_data
    path = target.path_from_id(prop) if target != holder else prop
    for fc in _curves(holder):
        if fc.data_path == path:
            for kp in fc.keyframe_points:
                kp.interpolation = ease
    return target


def sway(obj, axis="x", degrees=2.0, period=4.0, dur=10, phase=0.0):
    """Endless gentle movement for trees, hanging lamps, cloth, boats: never leave a set completely still."""
    base = [math.degrees(a) for a in obj.rotation_euler]
    i = "xyz".index(axis)
    track = []
    for k in range(int(dur * 6) + 2):
        r, t = list(base), k / 6
        r[i] += degrees * (math.sin(2 * math.pi * t / period + phase) + 0.35 * math.sin(2 * math.pi * t / (period * 0.43) + phase * 2))
        track.append((t, r))
    return key(obj, "rotation", track)


def camera(path, look, lens=35, fstop=4.0, focus=None, shake=0.35, dur=10, seed=3):
    """The one camera. path = [(second, (x, y, z)), …] or one position; look the same, for the point it looks at.
    lens in mm (24 wide, 35 natural, 50 to 85 for detail). focus: an object to keep sharp (default: the look point).
    shake 0..1: the small unsteadiness of a real operator; 0 for a tripod."""
    path = path if isinstance(path, list) else [(0, path)]
    look = look if isinstance(look, list) else [(0, look)]
    cam = bpy.data.cameras.new("camera")
    o = bpy.data.objects.new("camera", cam)
    aim = bpy.data.objects.new("look", None)
    for x in (o, aim):
        bpy.context.collection.objects.link(x)
    bpy.context.scene.camera = o
    key(o, "location", path)
    key(aim, "location", look)
    c = o.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = aim, "TRACK_NEGATIVE_Z", "UP_Y"
    cam.lens, cam.sensor_fit, cam.sensor_height = lens, "VERTICAL", 36
    cam.clip_start, cam.clip_end = 0.03, 600
    cam.dof.use_dof = fstop > 0
    cam.dof.aperture_fstop = fstop or 8
    cam.dof.focus_object = focus or aim
    if shake:
        n = lambda t, k: noise.noise(Vector((t * 0.55, seed * 5.3 + k * 11.7, 0)))
        key(o, "delta_location", [(i / 5, [shake * 0.03 * n(i / 5, k) for k in range(3)]) for i in range(int(dur * 5) + 2)])
    return o


# ---------------------------------------------------------------- finish (passes 6, 8, 10, 11, 12)
def finish(bloom=0.18, exposure=0.0, view="ACES 2.0"):
    """Optional, once per scene, to change the defaults: bloom strength, exposure in stops, colour transform
    ("ACES 2.0" filmic and rich, "AgX" softer in very bright scenes)."""
    _finish.update(bloom=bloom, exposure=exposure, view=view)


def _apply_finish(samples):
    s = bpy.context.scene
    r, e = s.render, s.eevee
    r.engine = "BLENDER_EEVEE"
    e.taa_render_samples = samples
    e.shadow_resolution_scale = 0.35                        # looks the same and renders a third faster
    e.use_raytracing = on("reflections") or on("ao")
    e.ray_tracing_options.resolution_scale = "2"
    e.ray_tracing_options.trace_max_roughness = 0.5
    e.use_fast_gi = on("ao")
    e.fast_gi_method = "GLOBAL_ILLUMINATION"
    e.fast_gi_distance = 3.0
    e.use_shadow_jitter_viewport = False
    e.volumetric_tile_size = "8"
    e.volumetric_samples = 48
    e.use_volumetric_shadows = True
    e.volumetric_shadow_samples = 8
    e.use_volume_custom_range = False
    r.use_motion_blur = on("motion_blur")
    r.motion_blur_shutter = 0.5                             # 180-degree shutter
    r.film_transparent = False
    v = s.view_settings
    want = _finish["view"] if on("aces") else "Standard"
    try:
        v.view_transform = want
    except TypeError:                                       # a Blender build without ACES
        v.view_transform = "AgX"
    v.exposure = _finish["exposure"]
    if on("bloom") and _finish["bloom"] > 0:
        t = bpy.data.node_groups.new("finish", "CompositorNodeTree")
        t.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl, g, out = (t.nodes.new(k) for k in ("CompositorNodeRLayers", "CompositorNodeGlare", "NodeGroupOutput"))
        g.inputs["Type"].default_value = "Bloom"
        g.inputs["Quality"].default_value = "Medium"
        g.inputs["Threshold"].default_value = 1.2
        g.inputs["Strength"].default_value = _finish["bloom"]
        g.inputs["Size"].default_value = 0.55
        t.links.new(rl.outputs["Image"], g.inputs["Image"])
        t.links.new(g.outputs["Image"], out.inputs[0])
        s.compositing_node_group = t
        r.use_compositing = True
    else:
        s.compositing_node_group = None


# ---------------------------------------------------------------- building and rendering
def clear():
    """Empty the open file (without reloading it, which would drop the MCP connection)."""
    s = bpy.context.scene
    s.compositing_node_group = None
    s.world = None
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = m
    spec.loader.exec_module(m)
    return m


def build(folder, n, dur=10.0, upto=None, samples=32, size=(1080, 1920)):
    """Build scene n of storyboard/blender/ into the open Blender, from the files as they are now."""
    global _on
    folder = pathlib.Path(folder).resolve()
    _on = set(PASSES[:upto] if upto is not None else PASSES)
    _finish.clear()
    finish()
    clear()
    random.seed(n)
    s = bpy.context.scene
    s.render.fps, s.render.fps_base = FPS, 1
    s.frame_start, s.frame_end = 1, max(1, round(dur * FPS))
    s.render.resolution_x, s.render.resolution_y = size
    s.render.resolution_percentage = 100
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    for p in sorted(folder.glob("*.py")):                   # cast.py and other shared files, fresh each time
        if not (p.stem[:1] == "s" and p.stem[1:].isdigit()):
            _load(p)
    people = sys.modules.get("people")
    if people:
        people.everyone.clear()
    _load(folder / f"s{n:02d}.py").build(sys.modules[__name__], dur)
    for p in getattr(sys.modules.get("people"), "everyone", ()):
        p.finish(dur)                                       # poses, looks and faces become keyframes
    if s.camera is None:
        raise RuntimeError(f"s{n:02d}.py made no camera: call K.camera(...)")
    heavy = sorted(((len(o.data.polygons), o.name) for o in bpy.data.objects if o.type == "MESH"), reverse=True)
    if sum(h[0] for h in heavy) > MAX_POLYGONS:
        raise RuntimeError(f"s{n:02d}.py is too heavy to render in reasonable time: {sum(h[0] for h in heavy) / 1e6:.1f} million polygons, "
                           f"at most {MAX_POLYGONS / 1e6:g}. Use lighter models or fewer copies. Heaviest: {heavy[:4]}")
    for p in getattr(sys.modules.get("people"), "everyone", ()):
        p.lighten(s)
    if s.world is None:
        ambient()
    _apply_finish(samples)
    return s


def shot(t, out):
    """Render the built scene at second t to a PNG."""
    s = bpy.context.scene
    s.frame_set(min(s.frame_end, 1 + round(t * FPS)))
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.image_settings.compression = 10
    s.render.filepath = os.path.abspath(str(out))
    bpy.ops.render.render(write_still=True)


def preview(folder, n, t=None, dur=10.0, upto=None, out=None):
    """One quick test frame (540x960), for the live connection. Returns the picture's path: look at it. It renders in a Blender
    of its own that closes afterwards: an open scene with people would keep gigabytes that the next render needs."""
    import json
    import subprocess
    import tempfile
    import turn
    sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
    import blender as tool
    folder = pathlib.Path(folder).resolve()
    out = pathlib.Path(out) if out else folder / "check" / f"s{n:02d}-preview.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td, turn.turn(patience=100):
        job = pathlib.Path(td) / "job.json"
        job.write_text(json.dumps({"folder": str(folder), "scene": n, "dur": dur, "size": (540, 960), "samples": 12, "short": True,
                                   "frames": [{"t": dur * 0.4 if t is None else t, "out": str(out), "upto": upto}]}))
        r = subprocess.run([bpy.app.binary_path, "--background", "--factory-startup", *tool.gpu_args(), "--python-exit-code", "1", "--python",
                            str(pathlib.Path(__file__).with_name("run.py")), "--", str(job)],
                           capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
    if r.returncode:
        text = r.stdout + r.stderr
        raise RuntimeError("Blender ran out of memory: fewer people or lighter models in this scene" if r.returncode == -9 else
                           text[text.rfind("Traceback"):][-3000:] if "Traceback" in text else text[-1500:])
    im = bpy.data.images.load(str(out))
    dark = max(im.pixels[1::404]) < 0.012
    bpy.data.images.remove(im)
    if dark:
        raise RuntimeError("the picture is all black: no light reaches the set, or the graphics chip stopped (then use "
                           "python reel.py blender_scenes <episode> --stills --scene N,  which recovers by itself)")
    return str(out)
