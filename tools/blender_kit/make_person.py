"""Makes one person for the `blender` style and saves it as a small .blend: body, face, eyes, teeth, hair, clothes, bones.

Runs inside a background Blender that has MPFB, the MakeHuman add-on (`python reel.py blender fetch` sets it up in
vendor/mpfb/). Started by people.py when a scene first asks for a person; the result is kept in .cache/blender-people/, so
scenes and renders only load it and never need the add-on. Nobody real: the face comes from sliders and a seed.

The add-on gives the body, skin, eyes, teeth and the 52 face movements. Hair and beard are grown here strand by strand
(the add-on's hair is flat cards, which look like plastic up close), and so are the plain clothes (wrap, tunic, shirt,
trousers, shawl, veil), cut from the add-on's own clothing shell so they bend with the body.
"""
import json
import math
import pathlib
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from bl_ext.user_default.mpfb.services.assetservice import AssetService
from bl_ext.user_default.mpfb.services.faceservice import FaceService
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
from bl_ext.user_default.mpfb.services.targetservice import TargetService


def find(kind, name, ext="mhclo"):
    listed = AssetService.list_mhclo_assets(kind) if ext == "mhclo" else AssetService.list_mhmat_assets(kind)
    for p in listed:
        if p.stem == name:
            return str(p)
    raise SystemExit(f"no {kind} called {name}. There are: {', '.join(sorted(p.stem for p in listed))}")


# ---------------------------------------------------------------- face
def random_face(seed, amount):
    """The same seed gives the same face. Picks some of the add-on's face sliders and pushes each a little."""
    rnd = random.Random(seed)
    root = pathlib.Path(LocationService.get_mpfb_data("targets"))
    pairs = []
    for d in ("head", "forehead", "eyebrows", "eyes", "nose", "mouth", "chin", "cheek", "ears"):
        names = {p.name[:-len(".target.gz")] for p in (root / d).glob("*.target.gz")}
        for a, b in (("decr", "incr"), ("down", "up"), ("in", "out"), ("backward", "forward"), ("concave", "convex")):
            for n in sorted(names):
                if n.endswith("-" + a) and n[:-len(a)] + b in names and not n.startswith("r-") and not n.startswith(("head-age", "head-trans", "nose-trans", "head-back", "mouth-lowerlip-ext", "mouth-lowerlip-mid", "mouth-lowerlip-h", "mouth-upperlip-ext", "mouth-upperlip-mid", "mouth-upperlip-h", "l-eye-height")):
                    pairs.append((n, n[:-len(a)] + b))
    out = {}
    for pair in rnd.sample(pairs, min(26, len(pairs))):
        w = max(-0.6, min(0.6, rnd.gauss(0, 0.33))) * amount
        n = pair[w > 0]
        for m in ((n, "r" + n[1:]) if n.startswith("l-") else (n,)):
            out[m] = abs(w)
    shape = rnd.choice(["head-oval", "head-round", "head-rectangular", "head-square", "head-triangular", "head-diamond"])
    out[shape] = rnd.uniform(0.1, 0.5) * amount
    return out


# ---------------------------------------------------------------- measures
class Head:
    """Where things are on this head: angles around it (0 = nose, 180 = back) and heights from the eyes (1 = the crown)."""

    def __init__(self, body, rig):
        me = body.data
        bones = rig.data.bones
        eye = (bones["eye.L"].head_local + bones["eye.R"].head_local) / 2
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        self.co = co = co.reshape(-1, 3)
        gi = {g.index: g.name for g in body.vertex_groups}
        self.isbody = np.array([any(gi[g.group] == "body" for g in v.groups) for v in me.vertices])
        slots = [s.name.split(".")[-1] if s.name else "" for s in body.material_slots]
        self.slot = np.full(len(co), "", dtype=object)
        for p in me.polygons:
            for v in p.vertices:
                if self.slot[v] in ("", "body"):
                    self.slot[v] = slots[p.material_index]
        self.top = co[self.isbody][:, 2].max()
        self.eye = eye
        up = self.isbody & (co[:, 2] > eye.z - 0.02)
        self.c = Vector((0, (co[up][:, 1].min() + co[up][:, 1].max()) / 2, eye.z))
        self.h = self.top - eye.z
        lips = co[(self.slot == "lips") & self.isbody]
        lips = lips[lips[:, 1] < lips[:, 1].min() + .014]   # the outer lips, not the inside of the mouth
        self.mouth, self.lip_top, self.lip_low = lips[:, 2].mean(), lips[:, 2].max(), lips[:, 2].min()
        self.lip_w, self.lip_y = np.abs(lips[:, 0]).max(), lips[:, 1].min()
        mid = co[self.isbody & (np.abs(co[:, 0]) < 0.008) & (co[:, 2] > self.lip_top) & (co[:, 2] < eye.z)]
        nose = mid[mid[:, 1].argmin()]
        self.nose = nose
        ears = co[(self.slot == "ears") & self.isbody]
        self.ear = Vector((np.abs(ears[:, 0]).max(), ears[:, 1].mean(), ears[:, 2].mean()))
        chin = co[self.isbody & (np.abs(co[:, 0]) < 0.01) & (co[:, 1] < self.c.y - 0.03) & (co[:, 2] < self.lip_low) & (co[:, 2] > self.lip_low - 0.07)]
        self.chin = chin[chin[:, 1].argmin()] if len(chin) else np.array([0, self.lip_y, self.lip_low - 0.03])

    def angle(self, p):
        return math.degrees(math.atan2(abs(p[0]), -(p[1] - self.c.y)))

    def level(self, p):
        return (p[2] - self.c.z) / self.h


def _curve(table, x):
    return float(np.interp(x, [t[0] for t in table], [t[1] for t in table]))


HAIRLINE = [(0, .64), (22, .62), (38, .60), (52, .40), (62, .14), (70, -.05), (82, -.12), (92, .22), (112, .20), (124, -.30), (145, -.62), (180, -.72)]


def on_scalp(h, p, recede=0.0):
    a = h.angle(p)
    line = _curve(HAIRLINE, a) + (recede * .30 * max(0, 1 - a / 75) if recede else 0)
    return h.level(p) - line + .035 * noise.noise(Vector(p) * 60)


def on_beard(h, p, kind):
    a, z = h.angle(p), p[2]
    n = .004 * noise.noise(Vector(p) * 90)
    lip = abs(p[0]) < h.lip_w + .003
    if kind in ("moustache", "full", "short", "long", "stubble"):
        if abs(p[0]) < h.lip_w + .006 and h.lip_top + .0015 - .22 * abs(p[0]) < z < h.nose[2] - .008 - .26 * abs(p[0]) and p[1] < h.c.y - .04:
            return .004 + n
    if kind == "moustache":
        return -1
    if lip and z > h.lip_low - .004 and p[1] < h.c.y - .04:
        return -1
    if a > 86 or z < h.chin[2] - .034 or p[1] > h.c.y + .02:
        return -1
    # the upper edge runs from the sideburn down to the corner of the mouth
    edge = _curve([(0, h.lip_low - .005), (20, h.mouth - .004), (32, h.mouth + .004), (55, h.mouth + .020), (72, h.c.z - .012), (86, h.c.z)], a)
    return edge - z + n


# ---------------------------------------------------------------- hair
def head_cage(body, keep):
    """An unseen copy of the head's surface that moves like the head; the strands stand on it."""
    o = copy_part(body, keep, "hair_root", shape_keys=True)
    o.add_rest_position_attribute = True
    o.hide_render = o.hide_viewport = False
    return o


def grow(name, cage, h, density, inside, length, comb, tree, points=8, radius=.00016, lift=.004, curl=0.0, gravity=0.0, seed=1, frizz=.12):
    """Strands from random points of the cage where inside(p) > 0. comb(p, normal, u) gives the direction of growth at the
    fraction u of the strand; the strand slides over the body instead of going through it."""
    rnd = random.Random(seed)
    me = cage.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    v = me.vertices
    strands, coords, tips = [], [], []
    area = sum(t.area for t in me.loop_triangles)
    want = density * area * 1e4
    for t in me.loop_triangles:
        n = t.area / area * want
        for _ in range(int(n) + (rnd.random() < n % 1)):
            r1, r2 = math.sqrt(rnd.random()), rnd.random()
            w = (1 - r1, r1 * (1 - r2), r1 * r2)
            p = sum((v[i].co * k for i, k in zip(t.vertices, w)), Vector())
            edge = inside(p)
            if edge <= 0:
                continue
            nrm = sum((v[i].normal * k for i, k in zip(t.vertices, w)), Vector()).normalized()
            long = length(p) * rnd.uniform(.55, 1.08)
            step = long / (points - 1)
            hold = lift * rnd.uniform(.15, 1.1)
            jit = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))) * frizz
            phase, line, q = rnd.uniform(0, .8), [p.copy()], p.copy()
            for k in range(1, points):
                u = k / (points - 1)
                d = (comb(q, nrm, u) + jit * (.4 + u)).normalized()
                d = (d + Vector((0, 0, -gravity * u))).normalized()
                q = q + d * step
                if curl:
                    a = phase + u * long * 260
                    q = q + Vector((math.cos(a), math.sin(a), 0)) * curl * min(1, u * 3) * .35
                hit, hn, _, dist = tree.find_nearest(q, .08)
                if hit is not None:
                    out = (q - hit).dot(hn)
                    need = hold * min(1, k / 2)
                    if out < need:
                        q = hit + hn * need
                        if name == "hair" and hn.z > .45 and q.z < h.chin[2]:
                            line += [q.copy()] * (points - len(line))       # it ends lying on the shoulder, never sticks out
                            break
                line.append(q.copy())
            if name == "hair" and any(x.z < h.chin[2] and abs(x.x) < h.lip_w * 2.2 and x.y < h.c.y - .02 for x in line):
                continue                                    # none under the chin: it reads as a beard
            strands.append(line)
            coords.append(sum((np.array(uv[i].uv) * k for i, k in zip(t.loops, w)), np.zeros(2)))
            tips.append(rnd.random())
    if not strands:
        return None
    cu = bpy.data.hair_curves.new(name)
    cu.add_curves([points] * len(strands))
    cu.attributes["position"].data.foreach_set("vector", np.array([q for s in strands for q in s], dtype=np.float32).ravel())
    rad = cu.attributes.get("radius") or cu.attributes.new("radius", "FLOAT", "POINT")
    taper = np.array([.45 if k == 0 else 1.0 if k < points * .6 else 1 - .75 * (k - points * .6) / (points * .4) for k in range(points)], dtype=np.float32)
    rad.data.foreach_set("value", np.tile(taper * radius, len(strands)))
    s = cu.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE")
    s.data.foreach_set("vector", np.array(coords, dtype=np.float32).ravel())
    o = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(o)
    cu.surface, cu.surface_uv_map = cage, me.uv_layers.active.name
    ng = bpy.data.node_groups.new("follow the head", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    i, d, e = ng.nodes.new("NodeGroupInput"), ng.nodes.new("GeometryNodeDeformCurvesOnSurface"), ng.nodes.new("NodeGroupOutput")
    ng.links.new(i.outputs[0], d.inputs[0])
    ng.links.new(d.outputs[0], e.inputs[0])
    o.modifiers.new("follow", "NODES").node_group = ng
    o.parent = cage.parent
    print("strands", name, len(strands))
    return o


def tangent(d, n):
    return (d - n * d.dot(n)).normalized()


def hair(style, h, cage, tree, seed, recede, length_m):
    c, top = h.c, Vector((0, h.c.y + .035, h.top))
    part = (random.Random(seed).choice([-.022, .022]) if style in ("short", "curly") else 0.0)
    inside = lambda p: on_scalp(h, p, recede)
    outward = lambda p: Vector((p.x, p.y - c.y, (p.z - c.z) * .7)).normalized()

    if style == "shaved":
        return [grow("hair", cage, h, 170, inside, lambda p: .0025, lambda p, n, u: n, tree, 3, .00009, .003, seed=seed)]
    if style in ("short", "curly"):
        ln = length_m or .05

        def comb(p, n, u):
            o = outward(p)
            away = Vector((1 if p.x > part else -1, 0, 0)) if p.z > c.z + h.h * .6 else Vector((0, 0, -1))
            front = Vector((0, -.5 if p.y < c.y else .5, 0))
            return tangent(away * .9 + front * .55 + Vector((0, 0, -.5)), o) + o * (.35 * (1 - u))
        full = lambda p: ln * (.45 + .55 * max(0, min(1, (h.level(p) + .3) / 1.0)))
        curly = style == "curly"
        return [grow("hair", cage, h, 40 if curly else 85, inside, (lambda p: full(p) * 1.5) if curly else full, comb, tree, 12 if curly else 7,
                     .00032 if curly else .00015, .016 if curly else .011, curl=.0045 if curly else 0, seed=seed, frizz=.35 if curly else .16)]
    if style == "long":
        ln = length_m or .42

        def comb(p, n, u):
            o = outward(p)
            side = Vector((1 if p.x >= 0 else -1, 0, 0))
            back = Vector((0, .9 if u > .04 else .4, 0))
            over = tangent(side * .75 + back + Vector((0, 0, -.35)), o) + Vector((0, 0, -.25))
            fall = max(0, min(1, (c.z + .045 - p.z) / .075))    # on the skull it follows the skull, lower it hangs
            return over * (1 - fall) + Vector((side.x * .03, .12, -1)) * fall
        return [grow("hair", cage, h, 60, inside, lambda p: ln * (.85 + .15 * h.level(p)), comb, tree, 13, .00022, .012, seed=seed, frizz=.05)]
    # combed back into a knot: low on the neck (bun), or high on the crown (topknot)
    high = style == "topknot"
    knot = Vector((0, c.y + .045, h.top + .012)) if high else Vector((0, max(h.co[h.isbody & (h.co[:, 2] > c.z - .02)][:, 1]) + .012, c.z + .005))

    def comb(p, n, u):
        return tangent(knot - p, outward(p)) + (knot - p).normalized() * .15
    gather = grow("hair", cage, h, 60, inside, lambda p: (knot - p).length * 1.28, comb, tree, 9, .00022, .006, seed=seed, frizz=.035)
    size = .030 if high else .036
    rnd, lines = random.Random(seed), []
    for _ in range(1300):                                   # the knot: strands wound around it
        a0, r = rnd.uniform(0, 2 * math.pi), size * rnd.uniform(.72, 1.0)
        lat, tilt = rnd.uniform(-1, 1), rnd.gauss(0, .12)
        line = []
        for k in range(10):
            a = a0 + k * .33
            z = (lat * .85 + tilt * math.sin(a)) * r * .8
            ring = r * math.sqrt(max(.05, 1 - (z / (r * 1.0)) ** 2))
            q = Vector((math.cos(a) * ring, math.sin(a) * ring, z))
            if not high:
                q = Vector((q.x, q.z * .8, q.y))
            line.append(knot + q)
        lines.append(line)
    cu = bpy.data.hair_curves.new("knot")
    cu.add_curves([10] * len(lines))
    cu.attributes["position"].data.foreach_set("vector", np.array([q for s in lines for q in s], dtype=np.float32).ravel())
    (cu.attributes.get("radius") or cu.attributes.new("radius", "FLOAT", "POINT")).data.foreach_set("value", np.full(len(lines) * 10, .00034, dtype=np.float32))
    o = bpy.data.objects.new("knot", cu)
    bpy.context.collection.objects.link(o)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=size * .8, location=knot)
    core = bpy.context.object
    core.name = "knot_core"
    core.scale = (1, 1, .85) if high else (1, .8, 1)
    for x in (o, core):
        x["on_bone"] = "head"
    return [gather, o, core]


def scalp_cap(cage, h, tests):
    """Hair-coloured skin right under the strands, so no bare scalp shows between them. A vertex value fades its edge."""
    o = cage.copy()
    o.data = cage.data.copy()
    o.name = "scalp"
    bpy.context.collection.objects.link(o)
    a = o.data.attributes.new("hair", "FLOAT", "POINT")
    vals = [max(max(0.0, min(1.0, t(v.co) * k)) for t, k in tests) for v in o.data.vertices]
    a.data.foreach_set("value", vals)
    m = o.modifiers.new("lift", "DISPLACE")
    m.strength, m.mid_level = .0006, 0
    return o


# ---------------------------------------------------------------- clothes from the body's own shell
def copy_part(body, keep, name, shape_keys=False, cuts=(), smooth=0, offset=0.0, detail=0):
    """A copy of the body mesh with only the vertices where keep(v, dominant bone) is true. cuts: planes (point, normal);
    what lies on the normal's side goes. Bone weights stay, so it bends with the body."""
    o = body.copy()
    o.data = body.data.copy()
    o.name = name
    bpy.context.collection.objects.link(o)
    for m in list(o.modifiers):
        if m.type != "ARMATURE":
            o.modifiers.remove(m)
    if not shape_keys and o.data.shape_keys:
        o.shape_key_clear()
    gi = {g.index: g.name for g in o.vertex_groups}
    bones = {b.name for b in body.parent.data.bones}
    bm = bmesh.new()
    bm.from_mesh(o.data)
    dl = bm.verts.layers.deform.active
    gone = []
    for v in bm.verts:
        groups = {gi[i]: w for i, w in v[dl].items()}
        best = max(((w, n) for n, w in groups.items() if n in bones), default=(0, ""))[1]
        if not keep(v.co, groups, best):
            gone.append(v)
    bmesh.ops.delete(bm, geom=gone, context="VERTS")
    for _ in range(smooth):
        bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if not v.is_boundary], factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    if detail:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=detail, use_grid_fill=True, smooth=.6)
    for point, normal in cuts:
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=point, plane_no=normal, clear_outer=True)
    if offset:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        for v, n in [(v, v.normal.copy()) for v in bm.verts]:
            v.co += n * offset
    for f in bm.faces:
        f.smooth = True
        if not shape_keys:
            f.material_index = 0
    bm.to_mesh(o.data)
    bm.free()
    if not shape_keys:
        o.data.materials.clear()
    return o


def folds(o, bottom, top, count, depth, seed):
    """Hanging cloth: vertical folds that deepen toward the hem."""
    rnd = random.Random(seed)
    p1, p2 = rnd.uniform(0, 6), rnd.uniform(0, 6)
    for v in o.data.vertices:
        f = max(0, min(1, (top - v.co.z) / (top - bottom)))
        a = math.atan2(v.co.y + .02, v.co.x)
        w = math.sin(a * count + p1 + 1.6 * math.sin(a * 2 + p2)) + .5 * math.sin(a * (count * 2 - 1) + p2)
        out = Vector((v.co.x, v.co.y + .02, 0)).normalized()
        v.co += out * depth * (w * f ** 1.2 + .6 * f)


def veil(body, rig, h):
    """Cloth laid over the head from the hairline, over the shoulders and down the back. Built as rows from the crown down,
    each pushed outside the body, open in front of the face."""
    b, vs = rig.data.bones, body.data.vertices
    gi = {g.index: g.name for g in body.vertex_groups}
    sho = b["upperarm01.L"].head_local
    end = b["spine04"].tail_local.z                         # the waist
    near = lambda v: h.isbody[v.index] and abs(v.co.x) < sho.x * 1.12 and v.co.z > end - .05
    ok = {v.index for v in vs if near(v)}
    tree = BVHTree.FromPolygons([v.co for v in vs], [tuple(p.vertices) for p in body.data.polygons if all(i in ok for i in p.vertices)])
    cols, dome, fall = 96, 16, 34
    c = Vector((0, h.c.y, h.eye[2] + .015))
    ring = []
    last = [0.0] * cols
    for k in range(1, dome + fall + 1):
        row = []
        for i in range(cols):
            a = 2 * math.pi * i / cols                      # 0 is straight back
            d = Vector((math.sin(a), math.cos(a), 0))
            if k <= dome:
                e = math.pi / 2 * (1 - k / dome)
                out = d * math.cos(e) + Vector((0, 0, math.sin(e)))
                hit = tree.ray_cast(c + out * .5, -out, .5)[0]
                q = c + out * (((hit - c).length if hit else .1) + .017)
                last[i] = math.hypot(q.x, q.y - c.y)
            else:
                z = c.z - (c.z - end) * (k - dome) / fall
                axis = Vector((0, c.y, z))
                hit = tree.ray_cast(axis + d * .6, -d, .6)[0]
                r = (hit - axis).length + .016 if hit else 0
                last[i] = max(last[i] + .0006, r)
                q = axis + d * last[i]
            row.append(q)
        ring.append(row)
    for _ in range(3):                                      # cloth bridges hollows: ears, nape
        for r in range(1, len(ring) - 1):
            n = [ring[r][i] * .5 + (ring[r - 1][i] + ring[r + 1][i] + ring[r][i - 1] + ring[r][(i + 1) % cols]) * .125 for i in range(cols)]
            ring[r] = n
    for r, row in enumerate(ring):
        low = max(0, (r - dome) / fall)
        for i, q in enumerate(row):
            a = 2 * math.pi * i / cols
            d = Vector((math.sin(a), math.cos(a), 0))
            q += d * (.010 * low + .009 * min(1, low * 2.5) * math.sin(a * 13 + 1.5 * math.sin(a * 3)) + .001 * math.sin(a * 9 + r * .35))
    pole = c + Vector((0, 0, (ring[0][0] - c).length + .001))
    verts = [pole] + [q for row in ring for q in row]
    at = lambda r, i: 1 + r * cols + i % cols
    faces = [(0, at(0, i), at(0, i + 1)) for i in range(cols)]
    hair_z = h.eye[2] + .068 * h.top / 1.6
    for r in range(len(ring) - 1):
        for i in range(cols):
            m = (ring[r][i] + ring[r + 1][(i + 1) % cols]) / 2
            side = abs((i + .5) / cols * 360 - 180)         # degrees from straight ahead
            brow = max(0, min(1, (hair_z - m.z) / .06))     # the opening: an arch over the brow, then down past the cheeks
            if side < 74 * math.sqrt(brow):
                continue
            if m.z < sho.z - .03 and side < 112:            # in front it ends on the shoulders
                continue
            faces.append((at(r, i), at(r + 1, i), at(r + 1, i + 1), at(r, i + 1)))
    me = bpy.data.meshes.new("veil")
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("veil", me)
    bpy.context.collection.objects.link(o)
    o.parent = rig
    kd = KDTree(len(ok))
    for i in ok:
        kd.insert(vs[i].co, i)
    kd.balance()
    chin = h.chin[2]
    for v in me.vertices:
        head = max(0, min(1, (v.co.z - (chin - .05)) / .07))
        w = {"head": head} if head else {}
        if head < 1:
            for g in vs[kd.find(v.co)[1]].groups:
                n = gi[g.group]
                if n in b:
                    n = "head" if any(x.name == "head" for x in b[n].parent_recursive) else n
                    w[n] = w.get(n, 0) + g.weight * (1 - head)
        for n, x in w.items():
            (o.vertex_groups.get(n) or o.vertex_groups.new(name=n)).add([v.index], x, "REPLACE")
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        f.smooth = True
        for l in f.loops:
            l[uv].uv = (math.atan2(l.vert.co.x, l.vert.co.y - c.y) / 3.2, l.vert.co.z)
    bm.to_mesh(me)
    bm.free()
    m = o.modifiers.new("Armature", "ARMATURE")
    m.object = rig
    return o


def garment(kind, body, rig, h, seed, over=False):
    b = rig.data.bones
    hip, knee, ankle = b["upperleg01.L"].head_local.z, b["lowerleg01.L"].head_local.z, b["foot.L"].head_local.z
    neck, waist = b["neck01"].head_local.z, b["spine04"].tail_local.z
    sho = b["upperarm01.L"].head_local
    tights = lambda g: "helper-tights" in g
    arm = lambda n, long: n.startswith(("clavicle", "shoulder", "upperarm")) or (long and n.startswith("lowerarm"))
    torso = lambda n: n.startswith(("spine", "breast", "clavicle", "shoulder", "root", "pelvis")) or n == ""
    up, down = Vector((0, 0, 1)), Vector((0, 0, -1))
    collar = (Vector((0, 0, neck - .012)), Vector((0, -.55, 1)))
    out = []
    if kind in ("wrap", "skirt"):                           # waist to ankle (a skirt: to the knee)
        low = ankle + .05 if kind == "wrap" else knee - .03
        o = copy_part(body, lambda c, g, n: "helper-skirt" in g, kind, cuts=[(Vector((0, 0, low)), down)], detail=2, offset=.004)
        folds(o, low, waist, 11, .011, seed)
        out.append(o)
    elif kind in ("tunic", "robe", "shirt", "blouse"):
        long = kind in ("robe", "shirt")
        floor = waist - .035 if kind in ("tunic", "robe") else hip - .02 if kind == "shirt" else waist + .06
        o = copy_part(body, lambda c, g, n: tights(g) and (torso(n) or arm(n, long)) and c.z > hip - .05, kind,
                      cuts=[collar, (Vector((0, 0, floor)), down)], smooth=5, detail=1, offset=.011 if kind == "blouse" else .016)
        out.append(o)
        if kind in ("tunic", "robe"):
            low = knee - .04 if kind == "tunic" else ankle + .04
            s = copy_part(body, lambda c, g, n: "helper-skirt" in g, kind + "_skirt", cuts=[(Vector((0, 0, low)), down)], detail=2, offset=.012)
            folds(s, low, waist, 9, .010, seed)
            belt = copy_part(body, lambda c, g, n: tights(g) and torso(n), "belt", smooth=4, detail=2, offset=.026,
                             cuts=[(Vector((0, 0, waist + .035)), up), (Vector((0, 0, waist - .012)), down)])
            out += [s, belt]
    elif kind == "trousers":
        o = copy_part(body, lambda c, g, n: tights(g) and (not over or c.z < knee + .10) and (n.startswith(("upperleg", "lowerleg", "pelvis", "root", "spine05", "spine04"))), kind,
                      cuts=[(Vector((0, 0, ankle + .03)), down), (Vector((0, 0, waist)), up)], smooth=6, detail=1, offset=.013)
        out.append(o)
    elif kind == "shawl":                                   # over the left shoulder, across the body to the right hip
        a, z = Vector((sho.x * .62, 0, sho.z)), Vector((-sho.x * .95, 0, waist - .02))
        d = (a - z).normalized()
        side = Vector((d.z, 0, -d.x))
        w = .075 * h.top / 1.6
        o = copy_part(body, lambda c, g, n: tights(g) and (torso(n) or n.startswith("upperarm01")) and c.z > hip - .02, kind, smooth=9, detail=2, offset=.024,
                      cuts=[(a + side * w, side), (a - side * w, -side), (Vector((0, 0, waist - .02)), down)])
        for v in o.data.vertices:                           # gathered cloth: folds along its length
            q = (v.co - a).dot(side)
            v.co += v.normal * (.0035 * math.sin(q * 190 + 1.2 * math.sin(v.co.z * 14)))
        out.append(o)
    elif kind == "veil":                                    # cloth over the head and down the back
        o = veil(body, rig, h)
        out.append(o)
    else:
        raise SystemExit(f"no garment {kind}")
    for o in out:
        o["garment"] = kind
        o.data.update()
        t = o.modifiers.new("thick", "SOLIDIFY")
        t.thickness, t.offset = .003, 1
        s = o.modifiers.new("round", "SUBSURF")
        s.levels, s.render_levels = 0, 1
    return out


OWN = ("wrap", "skirt", "tunic", "robe", "shirt", "blouse", "trousers", "shawl", "veil")


# ---------------------------------------------------------------- the person
def make(spec, out):
    bpy.ops.wm.read_homefile(use_empty=True)
    TS = TargetService
    body = HumanService.create_human(macro_detail_dict=spec["macro"])
    face = random_face(spec["seed"], spec["character"])
    face.update(spec["face"])
    for name, w in face.items():
        path = TS.target_full_path(name)
        if path is None:
            raise SystemExit(f"no face slider called {name} (they are the file names in {LocationService.get_mpfb_data('targets')})")
        TS.load_target(body, path, weight=w)
    TS.bake_targets(body)
    skin = body.vertex_groups["body"].index
    low = min(v.co.z for v in body.data.vertices if any(g.group == skin for g in v.groups))
    for v in body.data.vertices:
        v.co.z -= low
    rig = HumanService.add_builtin_rig(body, "default")
    HumanService.set_character_skin(find("skins", spec["skin"], "mhmat"), body, skin_type="ENHANCED_SSS")
    for kind, name in spec["parts"]:
        o = HumanService.add_mhclo_asset(find(kind, name), body, asset_type=kind.capitalize(), subdiv_levels=1 if kind in ("clothes", "eyes") else 0)
        o["part"] = kind
        if kind == "eyes":                                  # the iris: another picture on the same eye
            pic = pathlib.Path(find("eyes", spec["eyes"], "mhmat")).with_name(spec["eyes"] + "_eye.png")
            for n in o.data.materials[0].node_tree.nodes:
                if n.type == "TEX_IMAGE":
                    n.image = bpy.data.images.load(str(pic))
        if kind == "teeth":                                 # a little narrower and further back: they came through the corner of the lips
            mid = sum((v.co for v in o.data.vertices), Vector()) / len(o.data.vertices)
            for block in (o.data.shape_keys.key_blocks if o.data.shape_keys else [None]):
                for v in (block.data if block else o.data.vertices):
                    v.co.x = mid.x + (v.co.x - mid.x) * .88
                    v.co.y += .0035
        if kind == "clothes":
            o["garment"] = name
    FaceService.load_targets(body, load_microsoft_visemes=False, load_arkit_faceunits=True)
    FaceService.interpolate_targets(body)
    h = Head(body, rig)
    gi = {g.index: g.name for g in body.vertex_groups}

    # hair and beard
    grown = []
    beard, style = spec["beard"], spec["hair"]
    if style != "bald" or beard:
        def near(c, g, n):
            return "body" in g and c.z > h.chin[2] - .06 and n not in ("tongue00",) and not n.startswith(("tongue", "spine", "clavicle", "shoulder", "upperarm"))
        cage = head_cage(body, near)
        dg = bpy.context.evaluated_depsgraph_get()
        solid = [v.index for v in body.data.vertices if h.isbody[v.index]]
        keep = set(solid)
        polys = [tuple(p.vertices) for p in body.data.polygons if all(v in keep for v in p.vertices)]
        tree = BVHTree.FromPolygons([v.co for v in body.data.vertices], polys)
        tests = []
        eared = {i for i in range(len(h.co)) if h.slot[i] in ("ears", "lips")}
        ears = BVHTree.FromPolygons([v.co for v in body.data.vertices],
                                    [tuple(p.vertices) for p in body.data.polygons if all(v in eared for v in p.vertices)])

        def clear(p):                                       # never out of an ear or a lip
            return ears.find_nearest(p, .0025)[0] is None
        if style != "bald":
            grown += hair(style, h, cage, tree, spec["seed"], spec["recede"], spec["hair_length"])
            tests.append((lambda p: on_scalp(h, p, spec["recede"]), 9))
        if beard:
            ln = {"stubble": .003, "short": .012, "full": .032, "long": .11, "moustache": .012}[beard]

            def length(p):
                chin = max(0, 1 - abs(p.x) / .06) * max(0, min(1, (h.mouth - p.z) / .02))
                return ln * (.35 + .65 * chin) if p.z < h.lip_top else min(ln, .013 + .012 * min(1, abs(p.x) / h.lip_w))

            def comb(p, n, u):
                if p.z > h.lip_top and u < .2 or beard == "moustache":
                    return tangent(Vector((max(-1, min(1, p.x * 60)), 0, -.95)), n) + n * .12
                return Vector((p.x * 2.2, -.35, -1)) + n * (.55 if beard != "long" else .25) * (1 - u)
            test = lambda p: on_beard(h, p, beard)
            grown.append(grow("beard", cage, h, 200 if beard == "stubble" else 210 if beard != "long" else 150, lambda p: test(p) if clear(p) else -1, length, comb, tree,
                              4 if beard == "stubble" else 9, .00007 if beard == "stubble" else .00012, .0035, curl=.0016 if beard in ("full", "long") else 0,
                              gravity=.35, seed=spec["seed"] + 1, frizz=.22))
            tests.append((lambda p: test(p) * (.4 if beard == "stubble" else 1), 90))
        scalp_cap(cage, h, tests)
        cage.hide_render = True
        cage["part"] = "cage"

    for i, kind in enumerate(spec["clothes"]):
        if kind in OWN:
            garment(kind, body, rig, h, spec["seed"] + i, over=bool({"tunic", "robe", "wrap", "skirt"} & set(spec["clothes"])))
    # what clothes cover is left out, so skin never pokes through
    long_wrap = {"wrap", "robe"} & set(spec["clothes"])
    b = rig.data.bones
    hide = []
    for v in body.data.vertices:
        if not h.isbody[v.index]:
            continue
        best = max(((g.weight, gi[g.group]) for g in v.groups if gi[g.group] in b), default=(0, ""))[1]
        z = v.co.z
        if (long_wrap or "trousers" in spec["clothes"]) and b["foot.L"].head_local.z + .09 < z < b["spine04"].tail_local.z - .02 and best.startswith(("upperleg", "lowerleg", "pelvis", "root", "spine")):
            hide.append(v.index)
        elif {"tunic", "robe", "shirt"} & set(spec["clothes"]) and best.startswith(("spine", "breast")) and z < b["spine01"].head_local.z + .02:
            hide.append(v.index)
    if hide:
        g = body.vertex_groups.new(name="covered")
        g.add(hide, 1, "REPLACE")
        m = body.modifiers.new("covered", "MASK")
        m.vertex_group, m.invert_vertex_group = "covered", True
    s = body.modifiers.new("round", "SUBSURF")
    s.levels, s.render_levels = 0, 1
    body["part"] = "body"
    rig["measures"] = {"top": float(h.top), "eye": list(h.eye), "chin": [float(x) for x in h.chin], "mouth": float(h.mouth)}
    for o in bpy.data.objects:
        o.hide_viewport = False
    bpy.data.orphans_purge(do_recursive=True)
    bpy.ops.file.pack_all()
    bpy.data.libraries.write(str(out), set(bpy.data.objects), compress=True)
    print("@@ made", out)


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:]
    make(json.loads(pathlib.Path(a[0]).read_text(encoding="utf-8")), a[1])
