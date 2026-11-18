"""Coded motion for image frames (art style `flat-coded`): animates each storyboard frame in code instead of paying
for an AI image-to-video clip. No credits. The picture stays exactly as approved: no smear, no face drift.

usage: python tools/code_clips.py eNNN-slug               # every scene that has no clip yet
       python tools/code_clips.py eNNN-slug --scene 7     # redo one clip (old one goes to the Trash)

Reads storyboard/scenes.json, the frame of each scene, and storyboard/motion/sNN.json (what moves; positions in the
frame's own pixels, read off the frame by eye). No motion file = a slow camera push only. Example with every key:
brand/examples/motion-s03.json. Scene length: "seconds" in scenes.json, default 10.

  sway        things that hang: {"box": [x0, y0, x1, y1], "anchor_y": y, "length": px, "amp": px, "speed": rad/s, "phase": r}
  breath      {"ellipse": [cx, cy, rx, ry], "lift": px, "speed": rad/s, "phase": r}
  flames      {"base": [x, y], "size": [rx, ry]}            flicker, stretching up from the base
  light       {"ellipse": [cx, cy, rx, ry], "strength": 0.07}  warm pulse around a lamp or fire
  drift       mist, smoke, clouds, water: {"box": [...], "dx": px, "dy": px, "speed": rad/s}  slow back-and-forth
  foreground  {"poly": [[x, y], ...], "shift": px}           slides as the camera moves in (parallax)
  motes       {"box": [x0, y0, x1, y1], "n": 30, "color": [255, 214, 150]}  dust, embers, pollen drifting up
  camera      {"zoom": 0.10, "focus": [x, y], "rise": px}    push in towards focus; rise > 0 drifts the view up
What it cannot do: acting (a walk, a turned head, a hand that moves). Use an AI clip for those scenes.
"""
import argparse
import datetime as dt
import json
import pathlib
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import map_coordinates

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
FPS, OW, OH = 30, 1080, 1920


def noise(t, seed):
    return (np.sin(t * 9.1 + seed) + 0.6 * np.sin(t * 14.7 + seed * 2.3) + 0.4 * np.sin(t * 23.3 + seed * 4.1)) / 2


def animate(frame_path, spec, out, seconds):
    img = Image.open(frame_path).convert("RGB")
    W, H = img.size
    src = np.asarray(img).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    def mask(kind, v, blur):
        m = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(m)
        if kind == "box":
            d.rectangle(tuple(v), fill=255)
        elif kind == "ellipse":
            cx, cy, rx, ry = v
            d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
        else:
            d.polygon([tuple(p) for p in v], fill=255)
        return np.asarray(m.filter(ImageFilter.GaussianBlur(blur))).astype(np.float32) / 255

    sways = [(mask("box", s["box"], 10), s.get("anchor_y", s["box"][1]), s.get("length", s["box"][3] - s["box"][1]),
              s.get("amp", 6), s.get("speed", 1.4), s.get("phase", i * 1.3)) for i, s in enumerate(spec.get("sway", []))]
    breaths = [(mask("ellipse", b["ellipse"], 40), b.get("lift", 1.5), b.get("speed", 1.3), b.get("phase", i * 1.0))
               for i, b in enumerate(spec.get("breath", []))]
    flames = [(mask("ellipse", [f["base"][0], f["base"][1] - f["size"][1] * 0.8, *f["size"]], 4), f["base"], i * 2.1)
              for i, f in enumerate(spec.get("flames", []))]
    drifts = [(mask("box", d["box"], 30), d.get("dx", 6), d.get("dy", 0), d.get("speed", 0.5), i * 1.7)
              for i, d in enumerate(spec.get("drift", []))]
    light = spec.get("light")
    lmask = mask("ellipse", light["ellipse"], max(40, light["ellipse"][2] // 3)) if light else None
    fg = spec.get("foreground")
    fmask = mask("poly", fg["poly"], 10) if fg else None
    mo = spec.get("motes")
    motes = []
    if mo:
        r = np.random.default_rng(7)
        x0, y0, x1, y1 = mo["box"]
        motes = [dict(x=r.uniform(x0, x1), y=r.uniform(y0, y1), r=r.uniform(1.2, 2.6), v=r.uniform(8, 22),
                      sw=r.uniform(4, 12), ph=r.uniform(0, 6.28), a=r.uniform(0.25, 0.6)) for _ in range(mo.get("n", 30))]
    cam = spec.get("camera", {})
    fx, fy = cam.get("focus", (W / 2, H * 0.6))

    def frame(t):
        p = t / seconds
        p = p * p * (3 - 2 * p)
        dx = np.zeros((H, W), np.float32)
        dy = np.zeros((H, W), np.float32)
        for m, y0, L, A, w, ph in sways:                         # pendulum: still at the anchor, most at the tip
            k = np.clip((yy - y0) / max(L, 1), 0, 1) ** 1.4
            dx += m * k * A * (np.sin(w * t + ph) + 0.35 * np.sin(2.3 * w * t + ph * 1.7))
        for m, lift, w, ph in breaths:
            dy += m * lift * (0.5 + 0.5 * np.sin(w * t + ph))
        for m, base, seed in flames:
            dy += m * (yy - base[1]) * (-0.16 * noise(t, 1.0 + seed))
            dx += m * ((base[1] - yy) / 30) * 3.0 * noise(t, 4.0 + seed)
        for m, ax, ay, w, ph in drifts:
            dx += m * ax * np.sin(w * t + ph)
            dy += m * ay * np.sin(w * t + ph + 1.0)
        if fg:
            dx += fmask * fg.get("shift", 14) * p
        o = np.stack([map_coordinates(src[..., c], [yy + dy, xx + dx], order=1, mode="nearest") for c in range(3)], -1)
        if light:
            g = 1 + lmask * light.get("strength", 0.07) * noise(t * 0.6, 2.0)
            o *= np.stack([g, 1 + (g - 1) * 0.8, 1 + (g - 1) * 0.4], -1)
        im = Image.fromarray(np.clip(o, 0, 255).astype(np.uint8))
        if motes:
            x0, y0, x1, y1 = mo["box"]
            col = tuple(mo.get("color", (255, 214, 150)))
            d = ImageDraw.Draw(im, "RGBA")
            for q in motes:
                y = y1 - ((y1 - q["y"]) + q["v"] * t) % (y1 - y0)
                x = q["x"] + q["sw"] * np.sin(0.8 * t + q["ph"])
                f = max(0.0, min(1, (y1 - y) / 80, (y - y0) / 80))
                d.ellipse((x - q["r"], y - q["r"], x + q["r"], y + q["r"]), fill=(*col, int(255 * q["a"] * f)))
        z = 1.0 + cam.get("zoom", 0.08) * p
        cw = min(W, H * OW / OH) / z
        ch = cw * OH / OW
        cx = np.clip(W / 2 + (fx - W / 2) * 0.5 * p, cw / 2, W - cw / 2)
        cy = np.clip(H / 2 + (fy - H / 2) * 0.3 * p - cam.get("rise", 0) * p, ch / 2, H - ch / 2)
        return im.resize((OW, OH), Image.LANCZOS, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))

    ff = subprocess.Popen([exe("ffmpeg"), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for i in range(int(FPS * seconds)):
        ff.stdin.write(frame(i / FPS).tobytes())
    ff.stdin.close()
    if ff.wait():
        raise SystemExit("ffmpeg failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode", nargs="?")
    ap.add_argument("--scene", type=int)
    ap.add_argument("--note", default="")           # accepted so the dashboard's redo call works; edit the motion file instead
    ap.add_argument("--frame")
    ap.add_argument("--spec")
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=float, default=6)
    a = ap.parse_args()
    if a.frame:                                      # try a frame + motion file outside an episode
        animate(a.frame, json.loads(pathlib.Path(a.spec).read_text()) if a.spec else {}, a.out, a.seconds)
        print("wrote", a.out)
        return
    ep = ROOT / a.episode
    sb = ep / "storyboard"
    scenes = json.loads((sb / "scenes.json").read_text())
    for s in scenes:
        n = s["n"]
        out = ep / s.get("clip", f"assets/clips/c{n:02d}.mp4")
        if (a.scene is None and out.exists()) or (a.scene is not None and n != a.scene):
            continue
        frame = sb / s.get("image", f"s{n:02d}.png")
        if not frame.exists():
            sys.exit(f"scene {n}: no frame {frame.name}")
        if out.exists():
            trash(out, a.episode)
        out.parent.mkdir(parents=True, exist_ok=True)
        sp = sb / "motion" / f"s{n:02d}.json"
        spec = json.loads(sp.read_text()) if sp.exists() else {}
        secs = float(s.get("seconds", 10))
        animate(frame, spec, out, secs)
        print(f"clip {n}: {out.relative_to(ROOT)} ({secs:g} s, {'motion file' if spec else 'camera only'})", flush=True)
    print("done")


if __name__ == "__main__":
    main()
