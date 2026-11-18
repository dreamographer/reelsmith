"""Stills and clips for an episode in the `code` art style: every scene is a Python module drawn with tools/puppet.py.
No image model, no credits.

usage: python tools/code_scenes.py eNNN-slug --stills            # storyboard stills for scenes that have none
       python tools/code_scenes.py eNNN-slug --clips             # clips for scenes that have none
       python tools/code_scenes.py eNNN-slug --stills --scene 4  # render one scene again (after editing its code)
       python tools/code_scenes.py --file scene.py --out x.mp4   # any scene module, for trying things out

Reads eNNN/storyboard/scenes.json and eNNN/storyboard/code/sNN.py (one module per scene; shared figures can live in
storyboard/code/cast.py). Scene length: "seconds" in scenes.json, default 10 (the build trims to the narration).
Still = the frame at 40 % of the scene. On a re-render the old still goes to storyboard/old/ and the old clip to the
Trash; a new still sets script_review back to pending, like a frame redo. Never deletes anything.
"""
import argparse
import datetime as dt
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import puppet  # noqa: E402

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
IST = dt.datetime.now().astimezone().tzinfo   # this computer's time zone


def load(path):
    sys.path.insert(0, str(path.parent))                      # so a scene can `import cast`
    spec = importlib.util.spec_from_file_location(f"scene_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def clip(mod, out, seconds):
    L = mod.build()
    puppet.write_video((puppet.render(mod, L, i / puppet.FPS, seconds) for i in range(int(puppet.FPS * seconds))), out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode", nargs="?")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--clips", action="store_true")
    ap.add_argument("--scene", type=int)
    ap.add_argument("--file")
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=float, default=6)
    ap.add_argument("--look", choices=puppet.LOOKS, help="with --file: paper (default), shadow or blockprint")
    a = ap.parse_args()
    if a.look:
        puppet.set_look(a.look)
    if a.file:
        mod = load(pathlib.Path(a.file).resolve())
        if str(a.out).endswith(".png"):
            puppet.render(mod, mod.build(), a.seconds * 0.4, a.seconds).save(a.out)
        else:
            clip(mod, a.out, a.seconds)
        print("wrote", a.out)
        return
    if not a.episode or not (a.stills or a.clips):
        ap.error("give an episode and --stills and/or --clips")
    ep = ROOT / a.episode
    sb = ep / "storyboard"
    scenes = json.loads((sb / "scenes.json").read_text())
    from art_style import MODES, style_of
    puppet.set_look(MODES[style_of(sb)[0]].get("look", "paper"))
    todo = [s for s in scenes if a.scene is None or s["n"] == a.scene]
    if a.scene is not None and not todo:
        sys.exit(f"no scene {a.scene}")
    missing = [s["n"] for s in todo if not (sb / "code" / f"s{s['n']:02d}.py").exists()]
    if missing:
        sys.exit(f"no scene code for scene(s) {missing}: write storyboard/code/sNN.py first (see brand/examples/code-scene-s03.py)")
    redone = []
    for s in todo:
        n = s["n"]
        s.setdefault("image", f"s{n:02d}.png")
        s.setdefault("clip", f"assets/clips/c{n:02d}.mp4")
        secs = float(s.get("seconds", 10))
        img, mp4 = sb / s["image"], ep / s["clip"]
        want_still = a.stills and (a.scene is not None or not img.exists())
        want_clip = a.clips and (a.scene is not None or not mp4.exists())
        if not (want_still or want_clip):
            continue
        mod = load(sb / "code" / f"s{n:02d}.py")
        L = mod.build()
        if want_still:
            if img.exists():
                (sb / "old").mkdir(exist_ok=True)
                shutil.move(str(img), sb / "old" / f"{img.stem}-{dt.datetime.now():%H%M%S}.png")
                redone.append(n)
            puppet.render(mod, L, secs * 0.4, secs).save(img)
            thumb(img, sb / f"thumb{n:02d}.jpg")
            print(f"scene {n}: still {img.relative_to(ROOT)}", flush=True)
        if want_clip:
            mp4.parent.mkdir(parents=True, exist_ok=True)
            if mp4.exists():
                trash(mp4, a.episode)
            puppet.write_video((puppet.render(mod, L, i / puppet.FPS, secs) for i in range(int(puppet.FPS * secs))), mp4)
            print(f"scene {n}: clip {mp4.relative_to(ROOT)} ({secs:g} s)", flush=True)
    (sb / "scenes.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
    st_p = ep / "status.json"
    if redone and st_p.exists():
        st = json.loads(st_p.read_text())
        now = dt.datetime.now(IST).isoformat(timespec="seconds")
        if (st.get("script_review") or {}).get("state") == "approved":
            st["script_review"] = {"state": "pending", "note": f"scene {redone} redrawn", "at": now}
        st.setdefault("history", []).append({"at": now, "event": f"storyboard:redraw:{redone}", "note": "code style"})
        st_p.write_text(json.dumps(st, ensure_ascii=False, indent=2))
    print("done")


if __name__ == "__main__":
    main()
