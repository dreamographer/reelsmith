"""Stills and clips for an episode in a `film-<slug>` art style: scenes are one web page drawn in code (canvas, WebGL,
three.js) and captured frame by frame with the Lemo-Opuscar render tools (vendor/lemo-opuscar, see tools/lemo.py).
No image model, no credits.

usage: python reel.py film_scenes eNNN-slug --stills             # storyboard stills for scenes that have none
       python reel.py film_scenes eNNN-slug --clips              # clips for scenes that have none
       python reel.py film_scenes eNNN-slug --stills --scene 4   # one scene again (after editing the page)
       python reel.py film_scenes eNNN-slug --sheet [--scene 4]  # contact sheets to check your own work (not shown to the owner)
       python reel.py film_scenes --file <folder> --out x.png|x.mp4 [--scene 1] [--seconds 6]   # try any page

The page: eNNN/storyboard/film/index.html (+ its .js files), ONE page for the whole episode. It is opened as
index.html?scene=<n>&dur=<seconds> at 1080x1920 and must follow the library's page contract (vendor/lemo-opuscar/core/README.md):
    window.DUR      = the scene's length in seconds (use the `dur` it was given)
    window.render(t) draws that scene at second t. Deterministic: no Date.now(), no unseeded Math.random(), no state
                     kept between frames, so any frame can be drawn alone
    window.READY    = true once fonts and images are loaded
Shared helpers are served from the library: import {...} from '/core/lib.js'. Starter: brand/examples/film-scene/.
Scene length: "seconds" in scenes.json, default 10 (the build trims to the narration). Still = the frame at 40 %.
On a re-render the old still goes to storyboard/old/ and the old clip to the channel's .trash/. Never deletes anything.
"""
import argparse
import datetime as dt
import glob
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lemo  # noqa: E402
from _paths import CHANNEL as ROOT, ENGINE, chrome, thumb, trash  # noqa: E402,F401

SIZE, FPS = "1080x1920", 30


def node(tool, film, *args):
    """Run one of the library's render tools on a film folder, with this computer's own Chrome."""
    if not lemo.ready():
        sys.exit("the film-style library is not here yet: run  python reel.py lemo fetch")
    exe = shutil.which("node")
    if not exe:
        sys.exit("Node.js is missing: install Node.js 20+ (the home page check list has the steps)")
    env = dict(os.environ)
    env.setdefault("PLAYWRIGHT_CHROME", chrome())
    # Linux: with no backend forced, Chrome puts WebGL on SwiftShader (software) even when the GPU is there, and at
    # 1080x1920 with 3 workers the frames time out or the context is lost. On the server's Intel GPU only Vulkan gets
    # hardware WebGL (gl also falls back). Needs the user in the render group: sudo usermod -aG render,video <user>
    if sys.platform.startswith("linux") and "LEMO_ANGLE" not in env and any(
            os.access(p, os.R_OK | os.W_OK) for p in glob.glob("/dev/dri/renderD*")):
        env["LEMO_ANGLE"] = "vulkan"
    r = subprocess.run([exe, str(lemo.LIB / "core" / "render" / tool), str(film), "--size", SIZE, *args], cwd=lemo.LIB, env=env)
    if r.returncode:
        sys.exit(f"{tool} failed (see the lines above): fix the page and run again")


def still(film, n, secs, t, out_png):
    with tempfile.TemporaryDirectory() as td:
        node("still.mjs", film, f"{t:.2f}", "--q", f"scene={n}&dur={secs:g}", "--out", td, "--prefix", "f_")
        from PIL import Image
        Image.open(next(pathlib.Path(td).glob("f_*.jpg"))).convert("RGB").save(out_png)


def sheet(film, n, secs, out_jpg):
    """One picture of the scene every second, side by side, plus the frames around the middle 0.2 s apart."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        times = [f"{x:.2f}" for x in [i * 1.0 for i in range(int(secs) + 1)] if x <= secs]
        mid = secs * 0.4
        times += [f"{mid + k * 0.2:.2f}" for k in range(-2, 3) if 0 <= mid + k * 0.2 <= secs]
        node("still.mjs", film, *times, "--q", f"scene={n}&dur={secs:g}", "--out", td, "--prefix", "f_")
        ims = [Image.open(td + f"/f_{t}.jpg").resize((270, 480)) for t in times]
        cols = 6
        out = Image.new("RGB", (cols * 274, -(-len(ims) // cols) * 484), (16, 16, 16))
        for i, im in enumerate(ims):
            out.paste(im, (i % cols * 274, i // cols * 484))
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        out.save(out_jpg, quality=86)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode", nargs="?")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--clips", action="store_true")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--scene", type=int)
    ap.add_argument("--file")
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=float, default=6)
    a = ap.parse_args()
    if a.file:
        film, n = pathlib.Path(a.file).resolve(), a.scene or 1
        out = pathlib.Path(a.out).resolve()
        if out.suffix == ".png":
            still(film, n, a.seconds, a.seconds * 0.4, out)
        elif out.suffix == ".jpg":
            sheet(film, n, a.seconds, out)
        else:
            node("video.mjs", film, "--fps", str(FPS), "--workers", "3", "--q", f"scene={n}&dur={a.seconds:g}", "--out", str(out))
        print("wrote", out)
        return
    if not a.episode or not (a.stills or a.clips or a.sheet):
        ap.error("give an episode and --stills, --clips and/or --sheet")
    ep = ROOT / a.episode
    sb = ep / "storyboard"
    film = sb / "film"
    if not (film / "index.html").exists():
        sys.exit(f"no {film.relative_to(ROOT)}/index.html yet: write the page first (starter: brand/examples/film-scene/)")
    scenes = json.loads((sb / "scenes.json").read_text())
    todo = [s for s in scenes if a.scene is None or s["n"] == a.scene]
    if a.scene is not None and not todo:
        sys.exit(f"no scene {a.scene}")
    redone = []
    for s in todo:
        n = s["n"]
        s.setdefault("image", f"s{n:02d}.png")
        s.setdefault("clip", f"assets/clips/c{n:02d}.mp4")
        secs = float(s.get("seconds", 10))
        img, mp4 = sb / s["image"], ep / s["clip"]
        if a.sheet:
            sheet(film, n, secs, film / "check" / f"s{n:02d}.jpg")
            print(f"scene {n}: check sheet {(film / 'check' / f's{n:02d}.jpg').relative_to(ROOT)}", flush=True)
        if a.stills and (a.scene is not None or not img.exists()):
            if img.exists():
                (sb / "old").mkdir(exist_ok=True)
                shutil.move(str(img), sb / "old" / f"{img.stem}-{dt.datetime.now():%H%M%S}.png")
                redone.append(n)
            still(film, n, secs, secs * 0.4, img)
            thumb(img, sb / f"thumb{n:02d}.jpg")
            print(f"scene {n}: still {img.relative_to(ROOT)}", flush=True)
        if a.clips and (a.scene is not None or not mp4.exists()):
            mp4.parent.mkdir(parents=True, exist_ok=True)
            if mp4.exists():
                trash(mp4, a.episode)
            node("video.mjs", film, "--fps", str(FPS), "--workers", "3", "--q", f"scene={n}&dur={secs:g}", "--out", str(mp4))
            print(f"scene {n}: clip {mp4.relative_to(ROOT)} ({secs:g} s)", flush=True)
    (sb / "scenes.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
    st_p = ep / "status.json"
    if redone and st_p.exists():
        st = json.loads(st_p.read_text())
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        if (st.get("script_review") or {}).get("state") == "approved":
            st["script_review"] = {"state": "pending", "note": f"scene {redone} redrawn", "at": now}
        st.setdefault("history", []).append({"at": now, "event": f"storyboard:redraw:{redone}", "note": "film style"})
        st_p.write_text(json.dumps(st, ensure_ascii=False, indent=2))
    print("done")


if __name__ == "__main__":
    main()
