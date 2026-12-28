"""Stills and clips for an episode in the `blender` art style: every scene is a Python file that builds a realistic 3D set
in Blender, rendered with its real-time engine (EEVEE) on this computer's graphics. No image model, no credits.

usage: python reel.py blender_scenes eNNN-slug --stills             # storyboard stills for scenes that have none
       python reel.py blender_scenes eNNN-slug --clips              # clips for scenes that have none
       python reel.py blender_scenes eNNN-slug --stills --scene 4   # one scene again (after editing its file)
       python reel.py blender_scenes eNNN-slug --sheet [--scene 4]  # small frames through the scene, to check movement
       python reel.py blender_scenes eNNN-slug --passes --scene 4   # one frame after each of the 12 realism passes
       python reel.py blender_scenes --file <folder> --out x.png|x.jpg|x.mp4 [--scene 1] [--seconds 6]   # try any folder

The files: eNNN/storyboard/blender/sNN.py, one per scene, each with build(K, dur); cast.py for what scenes share.
Kit: tools/blender_kit/kit.py. Example: brand/examples/blender-scene/. Check pictures go to storyboard/blender/check/.
Scene length: "seconds" in scenes.json, default 10. Still = the frame at 40 %.
Clips are rendered at 720x1280, 30 pictures a second, and enlarged to 1080x1920 (REEL_BLENDER_HEIGHT=1920 for full size, about
twice as slow). A stopped or crashed clip continues from its last frame. One Blender render runs at a time on a computer.
On a re-render the old still goes to storyboard/old/ and the old clip to the channel's .trash/.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import blender  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "blender_kit"))
import turn  # noqa: E402
from _paths import CHANNEL as ROOT, ENGINE, exe, thumb, trash  # noqa: E402

FPS = 30
HEIGHT = int(os.environ.get("REEL_BLENDER_HEIGHT", "1280"))
KIT = ENGINE / "tools" / "blender_kit"


def render(folder, n, dur, frames, size=(1080, 1920), samples=32):
    """frames: [{"t", "out", "upto"}]"""
    prog = blender.blender()
    if not prog:
        sys.exit("Blender is not installed (the home page check list has the steps)")
    if not (folder / f"s{n:02d}.py").is_file():
        sys.exit(f"no s{n:02d}.py in {folder}: write the scene first (example: brand/examples/blender-scene/)")
    short = len(frames) <= 24                               # stills and sheets; a clip steps aside for these
    gpus = [blender.gpu_args(), ["--gpu-backend", "opengl"]] if blender.gpu_args() else [[]]
    low = [shutil.which("nice"), "-n", "10"] if shutil.which("nice") else []      # the dashboards stay quick
    todo, killed = frames, 0
    with tempfile.TemporaryDirectory() as td:
        job = pathlib.Path(td) / "job.json"
        while todo:
            job.write_text(json.dumps({"folder": str(folder), "scene": n, "dur": dur, "frames": todo, "size": size, "samples": samples,
                                       "short": short}))
            with turn.turn(short):
                p = subprocess.Popen(blender.contained([*low, prog, "--background", "--factory-startup", *gpus[0], "--python-exit-code", "1",
                                                        "--python", str(KIT / "run.py"), "--", str(job)]),
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
                signal.signal(signal.SIGTERM, lambda *_: (p.terminate(), sys.exit("stopped")))  # never leave a Blender behind
                tail, lost, done = [], False, set()
                for line in p.stdout:
                    if "DEVICE_LOST" in line and not lost:  # the graphics chip gave up: every frame from here on is black
                        lost = True
                        p.kill()
                    elif line.startswith("@@ done "):
                        done.add(int(line.split()[2]))
                    elif line.startswith("@@ "):
                        print(f"  scene {n}: {line[3:].rstrip()}", flush=True)
                    else:
                        tail = (tail + [line])[-40:]
                code = p.wait()
            made = [f for i, f in enumerate(todo) if i in done]
            if lost and len(gpus) > 1:
                for f in made:
                    if _black(f["out"]):
                        os.remove(f["out"])                 # only black frames this run just wrote
                        done.discard(todo.index(f))
                gpus = gpus[1:]
                print(f"  scene {n}: the graphics chip stopped (scene too heavy for Vulkan), going on with OpenGL, which is slower", flush=True)
            elif code in (-9, 137) and not lost and (killed < 8 or made):  # other programs come and go: wait longer each time
                killed = 0 if made else killed + 1
                print(f"  scene {n}: Blender was stopped by the system, most likely out of memory: trying again", flush=True)
                time.sleep(20 + 30 * killed)
            elif code == 75:                                # stepped aside for a preview or a still
                time.sleep(3)
            elif code or len(done) < len(todo):
                sys.exit("".join(tail) + f"\nBlender could not render scene {n} (see the lines above" + ("; it ran out of memory: fewer people "
                         "or lighter models" if code in (-9, 137) else "") + f"): fix s{n:02d}.py and run again")
            todo = [f for i, f in enumerate(todo) if i not in done]


def _black(path):
    from PIL import Image
    with Image.open(path) as im:
        return max(hi for _, hi in im.convert("RGB").getextrema()) <= 2


def still(folder, n, dur, out):
    render(folder, n, dur, [{"t": dur * 0.4, "out": str(out)}])


def tiles(pics, out, cols):
    from PIL import Image
    ims = [Image.open(p).convert("RGB").resize((270, 480)) for p in pics]
    page = Image.new("RGB", (cols * 274, -(-len(ims) // cols) * 484), (16, 16, 16))
    for i, im in enumerate(ims):
        page.paste(im, (i % cols * 274, i // cols * 484))
    out.parent.mkdir(parents=True, exist_ok=True)
    page.save(out, quality=88)


def sheet(folder, n, dur, out):
    """One picture a second, left to right, top to bottom."""
    with tempfile.TemporaryDirectory() as td:
        fr = [{"t": float(i), "out": f"{td}/{i:03d}.png"} for i in range(int(dur) + 1)]
        render(folder, n, dur, fr, (270, 480), 12)
        tiles([f["out"] for f in fr], out, 6)


def passes(folder, n, dur, out):
    """The same frame with 1, 2, … 12 of the realism passes: a pass that spoils the picture shows at once."""
    with tempfile.TemporaryDirectory() as td:
        fr = [{"t": dur * 0.4, "out": f"{td}/{i:02d}.png", "upto": i} for i in range(1, 13)]
        render(folder, n, dur, fr, (270, 480), 12)
        tiles([f["out"] for f in fr], out, 6)


def clip(folder, n, dur, out):
    size = (round(HEIGHT * 9 / 16 / 2) * 2, HEIGHT)
    h = hashlib.sha256(json.dumps([str(folder), n, dur, size]).encode())
    for p in sorted([*folder.glob("*.py"), *KIT.glob("*.py")]):
        h.update(p.read_bytes())
    base = ENGINE / ".cache" / "blender-frames"
    for old in base.glob("*"):                              # frames of renders given up long ago (0.5 GB a clip)
        if time.time() - old.stat().st_mtime > 3 * 86400:
            shutil.rmtree(old, ignore_errors=True)
    work = base / h.hexdigest()[:16]                        # same files, same folder: a rerun goes on from there
    work.mkdir(parents=True, exist_ok=True)
    total = max(1, round(dur * FPS))
    fr = [{"t": i / FPS, "out": str(work / f"{i:05d}.png")} for i in range(total)]
    todo = [f for f in fr if not pathlib.Path(f["out"]).is_file()]
    if len(todo) < total:
        print(f"  scene {n}: {total - len(todo)} frames already rendered, continuing", flush=True)
    if todo:
        render(folder, n, dur, todo, size, 16)     # motion hides what 32 samples would add, at half the time
    part = out.with_name(out.stem + ".part.mp4")
    subprocess.run([exe("ffmpeg"), "-y", "-v", "error", "-framerate", str(FPS), "-i", str(work / "%05d.png"),
                    "-vf", "scale=1080:1920:flags=lanczos:out_color_matrix=bt709:out_range=tv,format=yuv420p",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-colorspace", "bt709", "-color_range", "tv", "-movflags", "+faststart", str(part)], check=True)
    part.replace(out)
    shutil.rmtree(work)                                     # only this tool's own temporary frames


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode", nargs="?")
    for f in ("stills", "clips", "sheet", "passes"):
        ap.add_argument("--" + f, action="store_true")
    ap.add_argument("--scene", type=int)
    ap.add_argument("--file")
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=float, default=6)
    a = ap.parse_args()
    if a.file:
        if not a.out:
            ap.error("--file needs --out")
        folder, n, out = pathlib.Path(a.file).resolve(), a.scene or 1, pathlib.Path(a.out).resolve()
        (passes if a.passes else {".png": still, ".jpg": sheet}.get(out.suffix, clip))(folder, n, a.seconds, out)
        print("wrote", out)
        return
    if not a.episode or not (a.stills or a.clips or a.sheet or a.passes):
        ap.error("give an episode and --stills, --clips, --sheet and/or --passes")
    ep = ROOT / a.episode
    sb = ep / "storyboard"
    folder = sb / "blender"
    if not folder.is_dir():
        sys.exit(f"no {folder.relative_to(ROOT)}/ yet: write the scenes first (example: brand/examples/blender-scene/)")
    scenes = json.loads((sb / "scenes.json").read_text(encoding="utf-8"))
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
        for want, make, tag in ((a.passes, passes, "-passes"), (a.sheet, sheet, "")):
            if want:
                out = folder / "check" / f"s{n:02d}{tag}.jpg"
                make(folder, n, secs, out)
                print(f"scene {n}: check picture {out.relative_to(ROOT)}", flush=True)
        if a.stills and (a.scene is not None or not img.exists()):
            new = img.with_name(img.stem + ".new.png")      # the old still stays until the new one exists
            still(folder, n, secs, new)
            if img.exists():
                (sb / "old").mkdir(exist_ok=True)
                shutil.move(str(img), sb / "old" / f"{img.stem}-{dt.datetime.now():%H%M%S}.png")
                redone.append(n)
                trash(mp4, a.episode)                       # it no longer matches the frame
            new.replace(img)
            thumb(img, sb / f"thumb{n:02d}.jpg")
            print(f"scene {n}: still {img.relative_to(ROOT)}", flush=True)
        if a.clips and (a.scene is not None or not mp4.exists()):
            mp4.parent.mkdir(parents=True, exist_ok=True)
            new = mp4.with_name(mp4.stem + ".new.mp4")
            clip(folder, n, secs, new)
            trash(mp4, a.episode)
            new.replace(mp4)
            print(f"scene {n}: clip {mp4.relative_to(ROOT)} ({secs:g} s)", flush=True)
    (sb / "scenes.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1), encoding="utf-8")
    st_p = ep / "status.json"
    if redone and st_p.exists():
        st = json.loads(st_p.read_text(encoding="utf-8"))
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        if (st.get("script_review") or {}).get("state") == "approved":
            st["script_review"] = {"state": "pending", "note": f"scene {redone} redrawn", "at": now}
        st.setdefault("history", []).append({"at": now, "event": f"storyboard:redraw:{redone}", "note": "blender style"})
        st_p.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
