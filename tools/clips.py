"""Motion clips for a purana episode: one 6 s image-to-video clip per storyboard frame (Moda hailuo-2.3-fast-pro,
~99 credits each, silent 1080p).

Direct mode (founder, 18 Nov 2026: frames are not compulsory): a scene whose storyboard frame does not exist is made
straight from its text (style "video" block + the scene "prompt"), with storyboard/characters.png as a reference
image when it exists so faces hold across shots. `--direct` forces this for every scene; `--model` picks the
reference/text-to-video model (default seedance-2.0-fast, silent, 720p, 9:16). Scene "seconds" sets the length (6).

usage: python tools/clips.py eNNN-slug                        # every scene that has no clip yet
       python tools/clips.py eNNN-slug --scene 7 --note "..."   # redo one clip (old one goes to the Trash)

How (17 Nov 2026): all missing clips are SUBMITTED at once (`--no-wait`, renders run in parallel at Moda), polled with
`moda task status`, and each finished render is downloaded with `moda file download`. The old blocking call (one clip
at a time, connection held open) stalled for minutes whenever Moda's queue was busy. Submitted task ids are kept in
assets/clips/tasks.json, so a re-run collects renders already paid for instead of starting new ones.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

from art_style import MODES, style_of

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401

def moda(args, timeout=180):
    r = subprocess.run([exe("moda")] + args + ["--json"], capture_output=True, text=True, timeout=timeout)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"ok": False, "error": {"message": (r.stderr or r.stdout)[-300:]}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--scene", type=int)
    ap.add_argument("--note", default="")
    ap.add_argument("--direct", action="store_true", help="make clips from text, without storyboard frames")
    ap.add_argument("--model", default="seedance-2.0-fast", help="model for direct clips")
    a = ap.parse_args()
    ep = ROOT / a.episode
    sb = ep / "storyboard"
    scenes = json.loads((sb / "scenes.json").read_text())
    style_name, style = style_of(sb)
    how = MODES[style_name]["clips"]
    if how != "ai" and not a.direct:               # motion made in code, no credits
        tool, extra = {"coded": ("code_clips.py", []), "film": ("film_scenes.py", ["--clips"]),
                       "blender": ("blender_scenes.py", ["--clips"])}.get(how, ("code_scenes.py", ["--clips"]))
        os.execv(sys.executable, [sys.executable, str(ENGINE / "tools" / tool), a.episode] + extra
                 + (["--scene", str(a.scene)] if a.scene is not None else []))
    base = style["motion"]
    sheet = sb / "characters.png"
    clips = ep / "assets/clips"
    clips.mkdir(parents=True, exist_ok=True)
    tasks_p = clips / "tasks.json"
    tasks = json.loads(tasks_p.read_text()) if tasks_p.exists() else {}

    def clip_path(s):
        return ep / s.get("clip", f"assets/clips/c{s['n']:02d}.mp4")
    todo = [s for s in scenes if (a.scene is None and not clip_path(s).exists()) or s["n"] == a.scene]
    if a.scene is not None and not todo:
        sys.exit(f"no scene {a.scene}")

    # 1. submit (or reuse a task already submitted for this scene)
    for s in todo:
        key = str(s["n"])
        out = clip_path(s)
        if a.scene is not None:
            if out.exists():
                trash(out, a.episode)
                print("  old clip moved to .trash/", flush=True)
            tasks.pop(key, None)
        if key in tasks:
            print(f"clip {s['n']}: already submitted ({tasks[key]})", flush=True)
            continue
        motion = s.get("motion", "slow camera push-in") + (f". Director's change: {a.note}" if a.note else "")
        frame = sb / s.get("image", f"s{s['n']:02d}.png")
        if a.direct or not frame.exists():
            secs = int(s.get("seconds", 6))
            cmd = ["media", "generate-video", "--model", a.model, "--duration", str(secs), "--aspect-ratio", "9:16",
                   "--resolution", "720p", "--no-generate-audio",
                   "--prompt", style["video"].format(seconds=secs, motion=motion) + s["prompt"], "--no-wait"]
            if sheet.exists():
                cmd[4:4] = ["--reference", str(sheet)]  # after the --model value
        else:
            cmd = ["media", "generate-video", "--model", "hailuo-2.3-fast-pro", "--image", str(frame),
                   "--duration", "6", "--prompt", base.format(motion=motion), "--no-wait"]
        d = moda(cmd)
        if not d.get("task_id"):
            raise SystemExit(f"clip {s['n']}: submit failed: {(d.get('error') or {}).get('message', d)}")
        tasks[key] = d["task_id"]
        tasks_p.write_text(json.dumps(tasks, indent=1))
        print(f"clip {s['n']}: submitted", flush=True)

    # 2. poll all, download each as it finishes
    pending = {s["n"]: s for s in todo}
    start = time.time()
    while pending:
        for n, s in list(pending.items()):
            st = moda(["task", "status", tasks[str(n)]], timeout=60)
            status = st.get("status")
            if status == "succeeded":
                ref = (st.get("result") or {}).get("id")
                dl = moda(["file", "download", ref, "-o", str(clip_path(s))], timeout=300)
                if not clip_path(s).exists():
                    raise SystemExit(f"clip {n}: download failed: {(dl.get('error') or {}).get('message', dl)}")
                tasks.pop(str(n), None)
                tasks_p.write_text(json.dumps(tasks, indent=1))
                del pending[n]
                print(f"  wrote {clip_path(s).relative_to(ROOT)} ({len(todo) - len(pending)}/{len(todo)}, "
                      f"{time.time() - start:.0f} s)", flush=True)
            elif status in ("failed", "canceled", "error", "expired"):
                tasks.pop(str(n), None)
                tasks_p.write_text(json.dumps(tasks, indent=1))
                raise SystemExit(f"clip {n}: render {status}: {st.get('error') or ''} (re-run to resubmit)")
        if pending:
            if time.time() - start > 1800:
                raise SystemExit(f"clips still rendering after 30 min: {sorted(pending)} (re-run later to collect them)")
            time.sleep(10)
    print(f"done: {len(todo)} clip(s) in {time.time() - start:.0f} s")


if __name__ == "__main__":
    main()
