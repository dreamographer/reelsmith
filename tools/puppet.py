"""Paper-puppet engine for the `code` art style: scenes drawn and animated entirely in code (no image model, no credits).

A scene is a small Python module (eNNN/storyboard/code/sNN.py, example: brand/examples/code-scene-s03.py) that does
`from puppet import *` and defines:

    build()        -> dict name -> Layer, in draw order (back to front). Each Layer is one flat cut-out shape group.
    motion(L, t)   -> dict name -> (3x3 matrix, alpha) for the layers that move at time t seconds   (optional)
    CAMERA         = dict(zoom=0.09, pan=(-36, 40), focus=(540, 1190))                              (optional)
    MOTES          = dict(box=(x0, y0, x1, y1), n=30, color=(255, 214, 150))                       (optional)
    PARENT         = {"head": "body"}   a layer that rides on another layer's motion               (optional)

Drawing is in scene pixels, 1080x1920, rasterised at 2x. Grain is baked into each layer so it travels with the object.
Each frame moves the layers, then a camera with per-layer depth (0 = far, 1 = near) gives real parallax.
tools/code_scenes.py renders the storyboard stills and the clips from these modules.
"""
import math
import subprocess

import numpy as np
from PIL import Image, ImageDraw

W, H, SS, FPS = 1080, 1920, 2, 30
rng = np.random.default_rng(11)

# A "look" re-inks the same drawing, so one scene module serves several art styles (tools/art_style.py picks it):
#   paper       full-colour gouache cut-outs (the drawing as written)
#   shadow      shadow play: dark leather-puppet silhouettes on a lamp-lit cloth screen; pale parts glow through
#   blockprint  hand-pulled print: four inks on cream paper, halftone mid-tones, plates slightly out of register
LOOK = "paper"
LOOKS = ("paper", "shadow", "blockprint")
INKS = {"paper": (239, 226, 196), "ochre": (213, 154, 58), "red": (200, 67, 43), "indigo": (28, 36, 64)}
SCREEN = ((255, 226, 160), (232, 142, 52), (88, 38, 16))       # shadow screen: centre, mid, edge


def set_look(name):
    global LOOK
    if name not in LOOKS:
        raise SystemExit(f"unknown look {name!r}; choose from {', '.join(LOOKS)}")
    LOOK = name


def _relook(a, depth, light, off):
    """a: float RGBA array of one layer. Returns it re-inked for the current look."""
    if LOOK == "paper":
        return a
    rgb_, al = a[..., :3], a[..., 3:4]
    lum = (0.299 * rgb_[..., 0] + 0.587 * rgb_[..., 1] + 0.114 * rgb_[..., 2])[..., None] / 255
    if LOOK == "shadow":
        if light:                                           # a flame or a pool of light: stays bright, soft
            return np.concatenate([np.clip(rgb_ * 0.5 + 128, 0, 255), al * 0.55], -1)
        if al.mean() > 0.82 * 255:                          # a full-frame backdrop would hide the screen: drop it
            return np.concatenate([rgb_, al * 0], -1)
        ink = np.array([26, 14, 8], np.float32) * (0.6 + 0.4 * depth) + np.array(SCREEN[2], np.float32) * 0.4 * (1 - depth)
        dens = (0.30 + 0.70 * min(1.0, depth / 0.5) ** 0.8) * (1 - 0.62 * lum ** 1.5)   # near = dense; pale areas let light through
        return np.concatenate([np.broadcast_to(ink, rgb_.shape) + rgb_ * 0.10 * lum, al * dens], -1)
    # blockprint
    r, g, b = rgb_[..., 0], rgb_[..., 1], rgb_[..., 2]
    sat = (rgb_.max(-1) - rgb_.min(-1)) / (rgb_.max(-1) + 1)
    l = lum[..., 0]
    warm = (r > b * 1.25) & (sat > 0.35)
    out = np.empty_like(rgb_)
    out[...] = INKS["indigo"]
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    dots = (((xx + off[0]) * 0.7071 + (yy + off[1]) * 0.7071) % 9 < 4.2) & (((xx + off[0]) * 0.7071 - (yy + off[1]) * 0.7071) % 9 < 4.2)
    mid = (l > 0.20) & (l <= 0.50) & ~warm
    out[mid & dots] = INKS["paper"]                         # halftone: mid-tones are indigo with paper dots
    out[(l > 0.50) & ~warm] = INKS["paper"]
    out[warm & (l <= 0.62) & (r > g * 1.35)] = INKS["red"]
    out[warm & ~((l <= 0.62) & (r > g * 1.35))] = INKS["ochre"]
    out[warm & (l < 0.22)] = INKS["indigo"]
    out[(l > 0.80)] = INKS["paper"]
    return np.concatenate([out, al], -1)


# Starting palette (flat gouache, ART-STYLE.md mood palettes). A scene may add or override: C.update(name="#hex").
C = dict(
    night="#0d2329", teal0="#123238", teal1="#19434a", wall="#1f5057", wall2="#2a6468", crack="#163c42",
    shadow="#143a41", thatch0="#17251f", thatch1="#2c3a27", thatch2="#5c5b2d", thatch3="#a98639",
    straw="#c8943d", straw2="#9a6a2a", straw3="#e0b45a", earth="#4a2f20", earth2="#38231a",
    lit="#c8702f", lit2="#e89546", lit3="#f3b560", cream="#f1e5c6", cream2="#d8c59b", ochre="#d39c35",
    saffron="#e7792b", saffron2="#c2551d", dhoti="#d6481e", dhoti2="#ab3817", maroon="#7a2a22",
    skin_m="#a9653b", skin_m2="#7e4526", palm="#c98a5a", skin_s="#9c5c36", skin_s2="#733f20",
    blue="#2f4a7a", blue2="#1f3358", hair="#17141a", white="#efe9dc", white2="#cdc5b3", gold="#e2a531",
    clay="#b4703a", clay2="#864c25", bead="#4a2a1c", leaf_o="#d2622a", leaf_o2="#a5431d", leaf_g="#6f7a35",
    leaf_g2="#4c5a29", leaf_y="#c59a3a", leaf_y2="#96702a", moss="#3f6b4a", vine="#8a6a2f", fg="#0f2a27",
    fg2="#17403a", red="#b3261e", tear="#bfe3ea", flame="#f6c453", flame2="#fff1c9", sky="#f3e3bc",
    sky2="#e9c98a", sun="#f6ebd0", mist="#dfe6d2",
)


def rgb(h, a=255):
    h = C.get(h, h).lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def spline(pts, n=14):
    """Closed Catmull-Rom curve through pts."""
    p = np.asarray(pts, float)
    out = []
    for i in range(len(p)):
        p0, p1, p2, p3 = p[i - 1], p[i], p[(i + 1) % len(p)], p[(i + 2) % len(p)]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return [tuple(q) for q in out]


class Art:
    """Drawing surface in scene pixels. Art(ox, oy) shifts the origin so a figure can be drawn in local coordinates."""

    def __init__(self, ox=0, oy=0):
        self.im = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.ox, self.oy = ox, oy

    def _p(self, pts):
        return [((x + self.ox) * SS, (y + self.oy) * SS) for x, y in pts]

    def poly(self, pts, col, a=255):
        """Straight-edged flat shape."""
        self.d.polygon(self._p(pts), fill=rgb(col, a))

    def blob(self, pts, col, a=255):
        """Smooth organic shape through the points."""
        self.d.polygon(self._p(spline(pts)), fill=rgb(col, a))

    def oval(self, cx, cy, rx, ry, col, a=255):
        (x0, y0), (x1, y1) = self._p([(cx - rx, cy - ry), (cx + rx, cy + ry)])
        self.d.ellipse((x0, y0, x1, y1), fill=rgb(col, a))

    def line(self, pts, col, w, a=255):
        """Round-capped stroke; use sparingly (the style is lineless), for strings, cracks, lids, brows."""
        self.d.line(self._p(pts), fill=rgb(col, a), width=int(w * SS), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.oval(x, y, w / 2, w / 2, col, a)


class Layer:
    """One cut-out. depth 0 (far) .. 1 (near, moves most with the camera). pivot = point it swings about."""

    def __init__(self, art, depth, pivot=None, grain=0.07, light=False):
        """light=True marks a flame or a patch of light (the shadow look keeps it bright)."""
        box = art.im.getbbox() or (0, 0, SS, SS)
        box = (box[0] // SS * SS, box[1] // SS * SS, min(-(-box[2] // SS) * SS, W * SS), min(-(-box[3] // SS) * SS, H * SS))
        im = art.im.crop(box)
        im = im.resize((max(1, im.width // SS), max(1, im.height // SS)), Image.LANCZOS)
        a = _relook(np.asarray(im).astype(np.float32), depth, light, (box[0] // SS, box[1] // SS))
        h, w = a.shape[:2]
        if grain or LOOK != "paper":
            grain = grain or 0.07
            n = rng.normal(0, 1, (h // 2 + 1, w // 2 + 1)).astype(np.float32)           # soft paper mottling
            n = np.asarray(Image.fromarray(n).resize((w, h), Image.BILINEAR))
            speck = (rng.random((h, w)) > 0.985).astype(np.float32) * rng.choice([-1, 1], (h, w)) * 3.0  # dry-brush specks
            a[..., :3] = np.clip(a[..., :3] * (1 + grain * (n + speck))[..., None], 0, 255)
        self.im = Image.fromarray(a.astype(np.uint8))
        self.off = (box[0] / SS, box[1] / SS)
        self.depth = depth
        self.pivot = pivot


# ------------------------------------------------------------------------------------------------- small props
def leaf(art, x, y, L, w, c1, c2, lobes=3):
    """Hanging leaf, stem at (x, y), tip below. Two flat tones, notched edge."""
    left, right = [(x, y + 8)], [(x, y + 8)]
    for i in range(1, lobes + 1):
        f = i / (lobes + 0.6)
        ww = w * math.sin(f * math.pi * 0.95) + 4
        left += [(x - ww, y + L * f), (x - ww * 0.55, y + L * f + L * 0.07)]
        right += [(x + ww, y + L * f), (x + ww * 0.55, y + L * f + L * 0.07)]
    art.poly(left + [(x, y + L)], c1)
    art.poly(right + [(x, y + L)], c2)
    art.line([(x, y - 14), (x, y + L * 0.8)], c2, 2.5)


def vine(art, x, top, length, col="leaf_g", col2="leaf_g2"):
    """Hanging creeper with alternating leaves."""
    art.line([(x, top), (x + 6, top + length * 0.5), (x, top + length)], col2, 4)
    for i in range(int(length / 46)):
        y = top + 30 + i * 46
        s = 1 if i % 2 else -1
        art.poly([(x, y), (x + s * 36, y - 4), (x + s * 62, y + 30), (x + s * 26, y + 34)], col if i % 3 else col2)
    art.blob([(x - 12, top + length - 6), (x + 12, top + length - 6), (x, top + length + 54)], col)


def plant(art, bx, by, s=1.0, col="fg"):
    """Fan of big dark leaves, for a foreground corner."""
    for ang in (-70, -35, 0, 35, 70):
        r = math.radians(ang - 90)
        tx, ty = bx + math.cos(r) * 250 * s, by + math.sin(r) * 250 * s
        nx, ny = -math.sin(r) * 38 * s, math.cos(r) * 38 * s
        art.blob([(bx, by), ((bx + tx) / 2 + nx, (by + ty) / 2 + ny), (tx, ty), ((bx + tx) / 2 - nx, (by + ty) / 2 - ny)], col)


# ------------------------------------------------------------------------------------------------- motion helpers
def T(x, y):
    """Shift."""
    return np.array([[1, 0, x], [0, 1, y], [0, 0, 1.0]])


def R(deg, px, py, sx=1.0, sy=1.0):
    """Rotate (and optionally stretch) about the point (px, py)."""
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return T(px, py) @ np.array([[c * sx, -s * sy, 0], [s * sx, c * sy, 0], [0, 0, 1.0]]) @ T(-px, -py)


def sway(t, w, ph=0.0):
    """Loose pendulum value, about -1.3..1.3: multiply by degrees. w = speed in rad/s."""
    return math.sin(w * t + ph) + 0.35 * math.sin(2.3 * w * t + ph * 1.7)


def flick(t, seed=1.0):
    """Flame flicker value, about -1..1."""
    return (math.sin(t * 9.1 + seed) + 0.6 * math.sin(t * 14.7 + seed * 2.3) + 0.4 * math.sin(t * 23.3 + seed * 4.1)) / 2


def breath(t, w=1.25, ph=0.0):
    """0..1, slow."""
    return 0.5 + 0.5 * math.sin(w * t + ph)


def loop(t, period):
    """0..1 sawtooth, for things that repeat (a tear, a falling leaf)."""
    return (t / period) % 1.0


def fade(p, fin=0.15, fout=0.3):
    """Alpha for a looped thing: in over the first `fin`, out over the last `fout` of its 0..1 run."""
    return max(0.0, min(1.0, p / fin, (1 - p) / fout))


# ------------------------------------------------------------------------------------------------- render
def _motes(spec):
    if not spec:
        return []
    x0, y0, x1, y1 = spec["box"]
    r = np.random.default_rng(spec.get("seed", 7))
    return [dict(x=r.uniform(x0, x1), y=r.uniform(y0, y1), r=r.uniform(1.6, 3.4), v=r.uniform(10, 26),
                 sw=r.uniform(5, 14), ph=r.uniform(0, 6.28), a=r.uniform(0.3, 0.7)) for _ in range(spec.get("n", 30))]


def render(scene, L, t, seconds):
    """One frame of a scene module at time t."""
    cam = getattr(scene, "CAMERA", {}) or {}
    p = min(1.0, t / seconds)
    p = p * p * (3 - 2 * p)
    zoom = 1 + cam.get("zoom", 0.08) * p
    panx, pany = (v * p for v in cam.get("pan", (0, 0)))
    fx, fy = cam.get("focus", (W / 2, H * 0.6))
    local = scene.motion(L, t) if hasattr(scene, "motion") else {}
    parent = getattr(scene, "PARENT", {}) or {}
    out = _backdrop(scene)
    for name, ly in L.items():
        m, alpha = local.get(name, (np.eye(3), 1))
        par = parent.get(name)
        while par:                                        # ride on the parent's motion (head on body, tear on head)
            m = local.get(par, (np.eye(3), 1))[0] @ m
            par = parent.get(par)
        k = 0.55 + 0.75 * ly.depth                        # nearer layers grow and slide more
        z = 1 + (zoom - 1) * k
        camm = T(fx + panx * k, fy + pany * k) @ np.diag([z, z, 1.0]) @ T(-fx, -fy)
        inv = np.linalg.inv(camm @ m @ T(*ly.off))
        im = ly.im.transform((W, H), Image.AFFINE, tuple(inv[:2].ravel()), Image.BICUBIC)
        if alpha < 1:
            im.putalpha(im.getchannel("A").point(lambda v, a=alpha: int(v * a)))
        out.alpha_composite(im)
    spec = getattr(scene, "MOTES", None)
    if spec:
        if not hasattr(scene, "_motes"):
            scene._motes = _motes(spec)
        x0, y0, x1, y1 = spec["box"]
        col = spec.get("color", (255, 214, 150))
        d = ImageDraw.Draw(out, "RGBA")
        for mo in scene._motes:
            y = y1 - ((y1 - mo["y"]) + mo["v"] * t) % (y1 - y0)
            x = mo["x"] + mo["sw"] * math.sin(0.8 * t + mo["ph"])
            f = max(0.0, min(1, (y1 - y) / 90, (y - y0) / 90))
            xs, ys = fx + panx + (x - fx) * zoom, fy + pany + (y - fy) * zoom
            d.ellipse((xs - mo["r"], ys - mo["r"], xs + mo["r"], ys + mo["r"]), fill=(*col, int(255 * mo["a"] * f)))
    return out.convert("RGB")


_BACK = {}


def _backdrop(scene):
    """What is behind every layer: the scene's flat colour, the lamp-lit cloth screen, or printing paper."""
    if LOOK not in _BACK:
        if LOOK == "shadow":
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            d = np.clip(np.hypot((xx - W * 0.5) / (W * 0.85), (yy - H * 0.62) / (H * 0.62)), 0, 1)[..., None]
            c0, c1, c2 = (np.array(c, np.float32) for c in SCREEN)
            g = np.where(d < 0.5, c0 + (c1 - c0) * (d / 0.5), c1 + (c2 - c1) * ((d - 0.5) / 0.5))
            weave = 1 + 0.035 * (np.sin(xx * 1.9) * np.sin(yy * 1.9))[..., None] + rng.normal(0, 0.012, (H, W, 1))
            _BACK[LOOK] = Image.fromarray(np.clip(g * weave, 0, 255).astype(np.uint8)).convert("RGBA")
        elif LOOK == "blockprint":
            n = rng.normal(0, 3.0, (H, W, 1))
            _BACK[LOOK] = Image.fromarray(np.clip(np.array(INKS["paper"], np.float32) + n, 0, 255).astype(np.uint8)).convert("RGBA")
        else:
            _BACK[LOOK] = None
    if _BACK[LOOK] is None:
        return Image.new("RGBA", (W, H), rgb(getattr(scene, "BACKGROUND", "night")))
    return _BACK[LOOK].copy()


def write_video(frames, out):
    """frames: iterable of 1080x1920 RGB images -> silent h264 mp4."""
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for im in frames:
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    if ff.wait():
        raise SystemExit("ffmpeg failed")
