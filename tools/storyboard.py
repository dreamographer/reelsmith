"""Storyboard frames for a purana episode (Moda nano-banana, ~10 credits per image).

usage: python tools/storyboard.py eNNN-slug                       # character sheet (if missing) + missing frames
       python tools/storyboard.py eNNN-slug --scene 4 --note "..."  # redo one frame with a change note
       python tools/storyboard.py eNNN-slug --characters          # redo the character sheet
       python tools/storyboard.py eNNN-slug --style flat          # set the episode's art style (saved in
                                                                            # storyboard/style.txt; see brand/ART-STYLE.md)

Reads eNNN/storyboard/scenes.json: [{n, vo, en, motion, prompt, image, clip}] and storyboard/characters.txt.
Writes storyboard/<image> (new name sNN-vK.png on a redo), thumbNN.jpg, updates scenes.json, and on a redo moves the
old frame to storyboard/old/ and that scene's clip to the macOS Trash (it no longer matches the frame).
A frame redo sets script_review back to pending (the storyboard changed). Never deletes anything.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys

from art_style import MODES, STYLES, style_of

from _paths import CHANNEL as ROOT, ENGINE, exe
from _paths import thumb as _thumb, trash as _trash
IST = dt.datetime.now().astimezone().tzinfo   # this computer's time zone


def moda_image(prompt, out, ref=None, aspect="9:16"):
    cmd = [exe("moda"), "media", "generate-image", "--model", "nano-banana", "--aspect-ratio", aspect,
           "--prompt", prompt, "-o", str(out), "--json"]
    if ref:
        cmd[5:5] = ["--reference", str(ref)]  # after the --model value
    r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = {"ok": False, "error": {"message": (r.stderr or r.stdout)[-300:]}}
    if not d.get("ok"):
        raise RuntimeError((d.get("error") or {}).get("message", "image generation failed"))
    print(f"  wrote {out.relative_to(ROOT)}", flush=True)


def thumb(src, n, sb):
    _thumb(src, sb / f"thumb{n:02d}.jpg")


def trash(p, ep):
    if p.exists():
        rel = p.relative_to(ROOT)
        _trash(p, ep)
        print(f"  moved {rel} to .trash/", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--scene", type=int)
    ap.add_argument("--note", default="")
    ap.add_argument("--characters", action="store_true")
    ap.add_argument("--style", choices=sorted(STYLES), help="art style for this episode (saved in storyboard/style.txt)")
    a = ap.parse_args()
    ep = ROOT / a.episode
    sb = ep / "storyboard"
    scenes = json.loads((sb / "scenes.json").read_text())
    style_name, style = style_of(sb, a.style)
    print(f"art style: {style_name}", flush=True)
    if MODES[style_name]["frames"] == "film":      # a web page captured frame by frame: the note goes into the page
        if a.characters:
            sys.exit("film styles have no character sheet: the cast is drawn in storyboard/film/")
        os.execv(sys.executable, [sys.executable, str(ENGINE / "tools/film_scenes.py"), a.episode, "--stills"]
                 + (["--scene", str(a.scene)] if a.scene is not None else []))
    if MODES[style_name]["frames"] == "blender":   # 3D sets rendered in Blender: the note goes into the scene file
        if a.characters:
            sys.exit("the blender style has no character sheet: the cast is built in storyboard/blender/cast.py")
        os.execv(sys.executable, [sys.executable, str(ENGINE / "tools/blender_scenes.py"), a.episode, "--stills"]
                 + (["--scene", str(a.scene)] if a.scene is not None else []))
    if MODES[style_name]["frames"] == "code":      # drawn in code: no image model, the note goes into the scene code
        if a.characters:
            sys.exit("the code style has no character sheet: figures live in storyboard/code/")
        os.execv(sys.executable, [sys.executable, str(ENGINE / "tools/code_scenes.py"), a.episode, "--stills"]
                 + (["--scene", str(a.scene)] if a.scene is not None else []))
    sheet = sb / "characters.png"
    if a.characters or not sheet.exists():
        txt = (sb / "characters.txt").read_text().strip()
        if sheet.exists():
            (sb / "old").mkdir(exist_ok=True)
            shutil.move(str(sheet), sb / "old" / f"characters-{dt.datetime.now():%H%M%S}.png")
        print("character sheet…", flush=True)
        moda_image(style["sheet"] + txt + (" Change: " + a.note if a.note and a.characters else ""), sheet, aspect="16:9")
        if a.characters:
            return
    todo = [s for s in scenes if a.scene is None and not (sb / s.get("image", "")).is_file()] if a.scene is None else \
        [s for s in scenes if s["n"] == a.scene]
    if a.scene is not None and not todo:
        sys.exit(f"no scene {a.scene}")
    for s in todo:
        n = s["n"]
        prompt = style["scene"] + s["prompt"] + (f" Change requested by the director: {a.note}" if a.note else "")
        if a.scene is not None and (sb / s.get("image", "")).is_file():
            (sb / "old").mkdir(exist_ok=True)
            shutil.move(str(sb / s["image"]), sb / "old" / s["image"])
            k = 2
            while (sb / f"s{n:02d}-v{k}.png").exists() or (sb / "old" / f"s{n:02d}-v{k}.png").exists():
                k += 1
            s["image"] = f"s{n:02d}-v{k}.png"
            if a.note:
                s.setdefault("notes", []).append(a.note)
            trash(ep / s.get("clip", f"assets/clips/c{n:02d}.mp4"), a.episode)
        s.setdefault("image", f"s{n:02d}.png")
        s.setdefault("clip", f"assets/clips/c{n:02d}.mp4")
        print(f"scene {n}…", flush=True)
        # a scene that names no sheet character gets no sheet: with it the model walks the whole cast into
        # landscapes and crowds (e014 flat test, 18 Nov 2026)
        moda_image(prompt, sb / s["image"], ref=sheet if "reference sheet" in s["prompt"].lower() else None)
        thumb(sb / s["image"], n, sb)
        (sb / "scenes.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
    if a.scene is not None:
        st_p = ep / "status.json"
        st = json.loads(st_p.read_text())
        now = dt.datetime.now(IST).isoformat(timespec="seconds")
        if (st.get("script_review") or {}).get("state") == "approved":
            st["script_review"] = {"state": "pending", "note": f"scene {a.scene} redone", "at": now}
        st.setdefault("history", []).append({"at": now, "event": f"storyboard:redo:{a.scene}", "note": a.note})
        st_p.write_text(json.dumps(st, ensure_ascii=False, indent=2))
    print(f"done: {len(todo)} frame(s)")


if __name__ == "__main__":
    main()
