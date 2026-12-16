"""Face sets for the `facecut` art style: a character's expression sheet, cut into paper heads.

usage: python reel.py faces add <sheet.png|jpg|webp> --name HOST [--episode eNNN-slug] [--names neutral,happy,...]
       python reel.py faces list [--episode eNNN-slug] [--json]
       python reel.py faces off  HOST tired [--episode eNNN-slug]     # never use this face (watermark, bad crop)
       python reel.py faces on   HOST tired [--episode eNNN-slug]
       python reel.py faces remove HOST [--episode eNNN-slug]         # to the channel's .trash/, never deleted
       python reel.py faces kit eNNN-slug                             # set up storyboard/film/ for a facecut episode
       python reel.py faces recut [--episode eNNN-slug]               # cut every set again from its sheet (after a cutter change)

Where a set lives (the owner chooses when uploading):
    channel:  channels/<slug>/brand/faces/<NAME>/      every episode of this channel can use it
    episode:  <episode>/storyboard/faces/<NAME>/       only that episode; it wins over a channel set of the same name
Inside: sheet.<ext> (the upload), <expression>.png (cut heads, all on one shared frame so a swap never jumps),
face.json {"name", "scope", "expressions": [...], "off": [...], "added", "size": [w, h]}.

The sheet: a grid of portraits of ONE person on a plain light background, one expression per cell, read left to
right, top to bottom in the order of STANDARD (or --names). Cells are found on their own; each head is cut by colour
against its cell's background, the bottom follows the jaw (face and hair only, no neck), and a
torn off-white paper edge is added. Only numpy, scipy and Pillow: nothing to install.
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import shutil
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _paths import CHANNEL, ENGINE, HAS_CHANNEL, episode, trash  # noqa: E402

STANDARD = ["neutral", "happy", "laughing", "sad", "angry", "surprised",
            "confused", "excited", "fearful", "disgusted", "tired", "wink"]
NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,23}$")
HEAD_W = 360                     # width of every cut head, px (the kit draws it at 250 px on a 1080 frame)
KIT = ENGINE / "brand" / "examples" / "facecut"


# ----------------------------------------------------------------------------------------------- where sets live
def channel_dir():
    return CHANNEL / "brand" / "faces"


def episode_dir(ep):
    return episode(ep) / "storyboard" / "faces"


def sets(ep=None):
    """{NAME: info} visible to an episode (channel sets, then the episode's own on top), or the channel's alone."""
    out = {}
    roots = ([("channel", channel_dir())] if HAS_CHANNEL else []) + ([("episode", episode_dir(ep))] if ep else [])
    for scope, root in roots:
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            f = d / "face.json"
            if f.is_file():
                try:
                    info = json.loads(f.read_text(encoding="utf-8"))
                except ValueError:
                    continue
                info.update({"scope": scope, "dir": str(d)})
                info["usable"] = [e for e in info.get("expressions", []) if e not in info.get("off", [])]
                out[d.name] = info
    return out


# ----------------------------------------------------------------------------------------------- cutting a sheet
def _cells(img):
    """Bounding boxes of the portrait cells, in reading order."""
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    border = np.concatenate([a[:6].reshape(-1, 3), a[-6:].reshape(-1, 3), a[:, :6].reshape(-1, 3), a[:, -6:].reshape(-1, 3)])
    page = np.median(border, 0)
    diff = np.sqrt(((a - page) ** 2).sum(-1)) > 22
    diff = ndimage.binary_opening(diff, iterations=2)
    diff = ndimage.binary_closing(diff, iterations=4)
    lab, n = ndimage.label(diff)
    boxes = []
    for sl in ndimage.find_objects(lab):
        y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        bw, bh = x1 - x0, y1 - y0
        if bw * bh > 0.012 * w * h and bh > 0.8 * bw and bw > 60:      # portraits, not labels or a title
            boxes.append((x0, y0, x1, y1))
    if not boxes:
        raise SystemExit("no portrait cells found: the sheet needs separate portraits on a plain page background")
    hs = np.median([b[3] - b[1] for b in boxes])
    rows = []
    for b in sorted(boxes, key=lambda b: b[1]):
        for r in rows:
            if abs(r[0][1] - b[1]) < hs * 0.5:
                r.append(b)
                break
        else:
            rows.append([b])
    return [b for r in rows for b in sorted(r, key=lambda b: b[0])]


def _prep(cell):
    """A portrait cell (upscaled 2x) separated from its plain background: (rgb array, foreground mask, colour
    distance from the background, threshold)."""
    cell = cell.convert("RGB")
    cell = cell.resize((cell.width * 2, cell.height * 2), Image.LANCZOS)
    a = np.asarray(cell).astype(np.float32)
    H, W = a.shape[:2]
    m = max(4, int(0.02 * min(H, W)))
    half = H // 2                                   # shoulders often touch the lower sides: read the background above
    edge = np.concatenate([a[:m].reshape(-1, 3), a[:half, :m].reshape(-1, 3), a[:half, -m:].reshape(-1, 3)])
    bg = np.median(edge, 0)
    dist = np.sqrt(((a - bg) ** 2).sum(-1))
    spread = np.percentile(np.sqrt(((edge - bg) ** 2).sum(-1)), 90)
    T = float(np.clip(spread * 2.2, 26.0, 60.0))
    near = dist < T
    seeds = np.zeros_like(near)
    seeds[:m] = True
    seeds[:half, :m] = seeds[:half, -m:] = True
    lab, _ = ndimage.label(near)
    fg = ~np.isin(lab, np.unique(lab[seeds & near]))
    lab, n = ndimage.label(fg)
    if n == 0:
        raise ValueError("nothing found in a cell")
    fg = lab == (1 + int(np.argmax(ndimage.sum(fg, lab, range(1, n + 1)))))
    return a, ndimage.binary_fill_holes(fg), dist, T


def _chin(a, fg):
    """(centre x, chin y, top of the hair y). The chin is where the darkest band below the mouth (a beard, or the
    shadow under the chin) ends and the brighter neck begins, read down the middle of the face."""
    H, W = fg.shape
    rows = np.where(fg.any(1))[0]
    top = int(rows.min()) if len(rows) else 0
    xs = np.where(fg[int(0.5 * H)])[0]
    cx = (xs.min() + xs.max()) / 2 if len(xs) else W / 2
    bw = max(3, int(0.06 * W))
    band = a.mean(-1)[:, max(0, int(cx) - bw):int(cx) + bw].mean(1)
    band = ndimage.gaussian_filter1d(band, max(1.0, H * 0.006))
    lo, hi = int(0.60 * H), int(0.90 * H)
    ymin = lo + int(np.argmin(band[lo:hi]))
    neck = band[min(H - 1, ymin + int(0.05 * H))]
    thr = band[ymin] + 0.5 * (neck - band[ymin])
    yc = ymin
    while yc < hi and band[yc] < thr:
        yc += 1
    return cx, yc, top


def _jaw(fg, cx, yc, top):
    """Alpha multiplier keeping the head above the jaw: hair, ears, face and beard; no neck, no shoulders. The jaw is a
    U from the chin up to the jaw corners (a quarter of the head's height above the chin, at the sides of the face);
    beyond the jaw's width the cut is level with the corners, so the hair keeps its own shape."""
    H, W = fg.shape
    yj = int(yc - 0.24 * (yc - top))
    row = np.where(fg[yj])[0]
    hw = ((row.max() - row.min()) / 2 if len(row) else 0.3 * W) * 0.93
    yy, xx = np.mgrid[:H, :W].astype(np.float32)
    u = np.minimum(np.abs(xx - cx) / hw, 1.0)
    curve = yc - (yc - yj) * np.power(u, 3.2)
    return np.clip((curve - yy) / 2.0, 0, 1)


def _cut(prep, chin, seed):
    """One prepared cell -> RGBA head (face and hair, cut along the jaw) with a torn off-white paper edge."""
    a, fg, dist, T = prep
    H, W = fg.shape
    keep = _jaw(fg, *chin)
    soft = np.clip((dist - T * 0.55) / (T * 0.9), 0, 1)                 # soft edge from the colour distance
    alpha = np.where(fg, np.maximum(soft, ndimage.binary_erosion(fg, iterations=2)), 0) * keep
    solid = alpha > 0.5
    lab, n = ndimage.label(solid)
    if n > 1:
        solid = lab == (1 + int(np.argmax(ndimage.sum(solid, lab, range(1, n + 1)))))
    solid = ndimage.binary_fill_holes(solid)
    alpha = np.where(solid, alpha, 0)
    rng = np.random.default_rng(seed)
    d = ndimage.distance_transform_edt(~solid)
    margin = ndimage.binary_fill_holes(d < 13 + ndimage.gaussian_filter(rng.standard_normal((H, W)), 3) * 5)
    pad = 40
    out = np.zeros((H + 2 * pad, W + 2 * pad, 4), np.float32)
    out[pad:pad + H, pad:pad + W][margin] = [250, 246, 236, 255]
    reg = out[pad:pad + H, pad:pad + W]
    al = alpha[..., None]
    reg[..., :3] = a * al + reg[..., :3] * (1 - al)
    reg[..., 3] = np.maximum(reg[..., 3], alpha * 255)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def add(sheet, name, ep=None, names=None):
    """Cut a sheet into a face set. Returns the set's info. Replaces a set of the same name in the same place (the old
    one goes to the trash)."""
    name = name.strip().upper()
    if not NAME_RE.match(name):
        raise SystemExit("name: capital letters, digits and _ only, starting with a letter (HOST, AMMA, NEWS_GIRL)")
    src = pathlib.Path(sheet)
    img = Image.open(src)
    img.load()
    boxes = _cells(img)
    names = [n.strip().lower() for n in names] if names else STANDARD[:len(boxes)]
    if len(names) < len(boxes):
        names += [f"face{i + 1}" for i in range(len(names), len(boxes))]
    preps = []
    for b in boxes:
        x0, y0, x1, y1 = b
        inset = max(2, int(0.01 * (x1 - x0)))
        preps.append(_prep(img.crop((x0 + inset, y0 + inset, x1 - inset, y1 - inset))))
    # the chin sits at about the same height in every portrait of one sheet: a face whose chin was misread (a watermark,
    # a hand, a collar) takes the sheet's median instead of stretching the shared frame below everybody's chin
    chins = [_chin(p[0], p[1]) for p in preps]
    rel = np.median([c[1] / p[1].shape[0] for c, p in zip(chins, preps)])
    heads = {}
    for i, (p, c, n) in enumerate(zip(preps, chins, names)):
        H = p[1].shape[0]
        if abs(c[1] / H - rel) > 0.035:
            c = (c[0], int(rel * H), c[2])
        heads[n] = _cut(p, c, seed=7 + i)
    # one shared frame for every expression, so swapping faces never moves the head
    bbs = [h.getbbox() for h in heads.values() if h.getbbox()]
    big = max(h.size for h in heads.values())
    U = (min(b[0] for b in bbs), min(b[1] for b in bbs), min(big[0], max(b[2] for b in bbs)), min(big[1], max(b[3] for b in bbs)))
    root = episode_dir(ep) if ep else channel_dir()
    root.mkdir(parents=True, exist_ok=True)
    dest = root / name
    if dest.exists():
        trash(dest, f"faces-{name}")
    dest.mkdir()
    shutil.copy2(src, dest / ("sheet" + src.suffix.lower()))
    size = None
    for n, h in heads.items():
        c = h.crop(U)
        c = c.resize((HEAD_W, round(c.height * HEAD_W / c.width)), Image.LANCZOS)
        c.save(dest / f"{n}.png", optimize=True)
        size = c.size
    info = {"name": name, "scope": "episode" if ep else "channel", "expressions": list(heads), "off": [],
            "added": dt.datetime.now().isoformat(timespec="seconds"), "size": list(size)}
    (dest / "face.json").write_text(json.dumps(info, indent=1))
    return info


def recut(ep=None):
    """Cut every face set again from its saved sheet with the current cutter (the channel's, or one episode's own),
    keeping each set's name, scope and switched-off faces; then refresh the faces of every unposted facecut episode
    that already has its page. Returns the names re-cut."""
    import tempfile
    done = []
    for name, info in sets(ep).items():
        if ep and info["scope"] != "episode":
            continue
        d = pathlib.Path(info["dir"])
        sheet = next((f for f in d.iterdir() if f.name.startswith("sheet.")), None)
        if not sheet:
            print(f"{name}: no saved sheet, left as it is")
            continue
        old = json.loads((d / "face.json").read_text())
        with tempfile.TemporaryDirectory() as td:
            src = pathlib.Path(td) / sheet.name
            shutil.copy2(sheet, src)
            new = add(src, name, ep if info["scope"] == "episode" else None, old.get("expressions"))
        nd = pathlib.Path(sets(ep)[name]["dir"])
        f = json.loads((nd / "face.json").read_text())
        f["off"] = [e for e in f["expressions"] if e in set(old.get("off", []))]
        (nd / "face.json").write_text(json.dumps(f, indent=1))
        done.append(name)
    if HAS_CHANNEL:
        for e in sorted(CHANNEL.glob("e[0-9][0-9][0-9]-*")):
            st, film = e / "storyboard" / "style.txt", e / "storyboard" / "film" / "faces"
            if not (st.is_file() and st.read_text().strip() == "facecut" and film.is_dir()):
                continue
            try:
                posted = json.loads((e / "status.json").read_text()).get("posted_at")
            except (OSError, ValueError):
                posted = None
            if not posted:
                kit(e.name)
                print(f"{e.name}: faces refreshed in storyboard/film/ (render its clips again to see them)")
    return done


def toggle(name, expr, on, ep=None):
    info = sets(ep).get(name.upper())
    if not info:
        raise SystemExit(f"no face set {name}")
    d = pathlib.Path(info["dir"])
    f = json.loads((d / "face.json").read_text())
    off = set(f.get("off", []))
    (off.discard if on else off.add)(expr)
    f["off"] = [e for e in f["expressions"] if e in off]
    (d / "face.json").write_text(json.dumps(f, indent=1))
    return f


def remove(name, ep=None):
    info = sets(ep).get(name.upper())
    if not info:
        raise SystemExit(f"no face set {name}")
    if ep and info["scope"] != "episode":
        raise SystemExit(f"{name} belongs to the channel: remove it without --episode")
    return trash(info["dir"], f"faces-{name}")


# ----------------------------------------------------------------------------------------------- the episode's page kit
def _bake_paper(out):
    """The table (old paper, fibres, faint foxing) and a tileable mottle used inside every torn sheet."""
    rng = np.random.default_rng(11)
    out.mkdir(parents=True, exist_ok=True)

    def mottle(h, w, amp, s):
        n = ndimage.gaussian_filter(rng.standard_normal((h, w)), s, mode="wrap")
        return n / (n.std() + 1e-6) * amp
    h, w = 2300, 1300
    base = np.array([236, 223, 194], np.float32)[None, None] + mottle(h, w, 5, 40)[..., None] + mottle(h, w, 2.5, 3)[..., None]
    fib = np.zeros((h, w), np.float32)
    for _ in range(900):
        x, y, L, ang = rng.integers(0, w), rng.integers(0, h), rng.integers(8, 40), rng.uniform(0, np.pi)
        t = np.arange(L)
        xx, yy = (x + np.cos(ang) * t).astype(int), (y + np.sin(ang) * t).astype(int)
        ok = (xx >= 0) & (xx < w) & (yy >= 0) & (yy < h)
        fib[yy[ok], xx[ok]] = 1
    base -= ndimage.gaussian_filter(fib, 0.6)[..., None] * 18
    Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).save(out / "table.jpg", quality=90)
    m = 128 + mottle(512, 512, 10, 14) + mottle(512, 512, 5, 2)
    Image.fromarray(np.clip(m, 0, 255).astype(np.uint8), "L").save(out / "mottle.png")


def kit(ep, force=False):
    """Set up storyboard/film/ for a facecut episode: the kit (kept if already written), its faces, fonts and paper."""
    film = episode(ep) / "storyboard" / "film"
    film.mkdir(parents=True, exist_ok=True)
    for f in KIT.iterdir():
        if f.is_file() and (force or f.name == "kit.js" or not (film / f.name).exists()):   # kit.js always current
            shutil.copy2(f, film / f.name)
    have = sets(ep)
    if not have:
        raise SystemExit("no face set for this episode or channel: upload a face sheet first (dashboard, or: python reel.py faces add)")
    fdir = film / "faces"                         # a copy of the usable faces; anything no longer usable goes to the trash
    index = {}
    for name, info in have.items():
        (fdir / name).mkdir(parents=True, exist_ok=True)
        for e in info["usable"]:
            shutil.copy2(pathlib.Path(info["dir"]) / f"{e}.png", fdir / name / f"{e}.png")
        for old in (fdir / name).glob("*.png"):
            if old.stem not in info["usable"]:
                trash(old, f"film-face-{name}")
        index[name] = {"expressions": info["usable"], "size": info.get("size")}
    for d in fdir.iterdir():
        if d.is_dir() and d.name not in have:
            trash(d, "film-faces")
    (fdir / "index.json").write_text(json.dumps(index, indent=1))
    fonts = film / "fonts"
    fonts.mkdir(exist_ok=True)
    names = []
    for src in [ENGINE / "brand" / "fonts", CHANNEL / "brand" / "fonts"]:
        if src.is_dir():
            for f in sorted(src.glob("*.[ot]tf")):
                shutil.copy2(f, fonts / f.name)
                names.append(f.name)
    (fonts / "index.json").write_text(json.dumps(sorted(set(names)), indent=1))
    paper = film / "paper"
    if force or not (paper / "table.jpg").exists():
        _bake_paper(paper)
    return {"film": str(film), "faces": index}


def main():
    ap = argparse.ArgumentParser(prog="reel.py faces")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("sheet"); p.add_argument("--name", required=True)
    p.add_argument("--episode"); p.add_argument("--names", help="comma-separated expression names, in reading order")
    p = sub.add_parser("list"); p.add_argument("--episode"); p.add_argument("--json", action="store_true")
    for c in ("off", "on"):
        p = sub.add_parser(c); p.add_argument("name"); p.add_argument("expr"); p.add_argument("--episode")
    p = sub.add_parser("remove"); p.add_argument("name"); p.add_argument("--episode")
    p = sub.add_parser("kit"); p.add_argument("episode"); p.add_argument("--force", action="store_true")
    p = sub.add_parser("recut"); p.add_argument("--episode")
    a = ap.parse_args()
    if a.cmd == "add":
        info = add(a.sheet, a.name, a.episode, a.names.split(",") if a.names else None)
        print(f"{info['name']} ({info['scope']}): {len(info['expressions'])} faces: {', '.join(info['expressions'])}")
        print("Look at them (dashboard Characters panel) and switch off any face with a watermark or a bad crop.")
    elif a.cmd == "list":
        s = sets(a.episode)
        if a.json:
            print(json.dumps(s, indent=1))
        for n, i in s.items():
            print(f"{n:<12} {i['scope']:<8} {len(i['usable'])}/{len(i['expressions'])} faces on  off: {', '.join(i.get('off', [])) or '-'}")
        if not s:
            print("no face sets yet")
    elif a.cmd in ("off", "on"):
        f = toggle(a.name, a.expr.lower(), a.cmd == "on", a.episode)
        print(f"{a.name.upper()}: off = {', '.join(f['off']) or '-'}")
    elif a.cmd == "remove":
        print(f"moved to {remove(a.name, a.episode)}")
    elif a.cmd == "recut":
        r = recut(a.episode)
        print(f"re-cut: {', '.join(r) or 'nothing'}")
    elif a.cmd == "kit":
        r = kit(a.episode, a.force)
        print(f"kit ready in {r['film']}: faces {', '.join(f'{n} ({len(v['expressions'])})' for n, v in r['faces'].items())}")


if __name__ == "__main__":
    main()
