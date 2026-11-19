"""Background music beds: find licensed ones, keep a small library per channel, choose one per episode.

usage: python reel.py music find "bansuri flute slow" [--min 40]     search the web (Openverse: Freesound, Jamendo)
       python reel.py music add "bansuri flute slow" 2 --name bansuri-calm --mood "tender, sad"   keep result 2
       python reel.py music list                                     the channel's library
       python reel.py music scan <file.mp3>                          look for dropouts (talking, coughs, a stop)
       python reel.py music use <episode> <name>                     this episode's bed (then build again)

Only music under CC0, CC BY or public domain is found: it may be used in a reel with a credit line. Music under
ordinary copyright (film songs, label releases) is NOT made usable by a credit; Instagram mutes or removes such reels.
To use such a song, add it inside the Instagram app from its own music library when posting by hand.

Library: channels/<slug>/brand/music/<name>.mp3 + library.json. The shared default bed is brand/music/tanpura.mp3.
An episode's bed: <episode>/assets/sfx/music.mp3 + data/music.json (tools/build_story.py uses it when present).
`add` scans the file and refuses one with dropouts unless --keep: the old tanpura bed had a person talking in it at
1:29, which nobody heard until an episode ran that long.
"""
import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys

from _paths import CHANNEL as ROOT, ENGINE, HAS_CHANNEL, episode, exe

OV = ENGINE / ".claude/skills/openverse-sfx/scripts"
SHARED = ENGINE / "brand" / "music"
LIB = (ROOT / "brand" / "music") if HAS_CHANNEL else SHARED


def search(query, min_s):
    r = subprocess.run([sys.executable, "-I", str(OV / "sfx_search.py"), "--query", query, "--max-results", "20",
                        "--min-ms", str(int(min_s * 1000)), "--max-ms", "900000"], capture_output=True, text=True)
    try:
        return json.loads(r.stdout).get("results", [])
    except ValueError:
        sys.exit("the search did not answer; try again in a moment")


def scan(path):
    """Seconds where the sound falls well under its usual level for a second or more: a stop, or someone talking
    over a drone that has gone quiet. Returns [(start, end)]."""
    import numpy as np
    raw = subprocess.run([exe("ffmpeg"), "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32)
    if a.size < 8000 * 5:
        return []
    win = 2000                                                  # quarter-second windows
    n = a.size // win
    rms = np.sqrt((a[:n * win].reshape(n, win) ** 2).mean(1)) + 1
    db = 20 * np.log10(rms)
    smooth = np.convolve(db, np.ones(4) / 4, mode="same")       # one-second average
    low = smooth < np.median(db) - 9
    low[:6] = False                                             # a fade-in is not a dropout
    low[-8:] = False                                            # nor is the ending
    out, start = [], None
    for i, v in enumerate(list(low) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= 4:
                out.append((round(start * 0.25, 1), round(i * 0.25, 1)))
            start = None
    return out


def read_lib():
    p = LIB / "library.json"
    items = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    if (SHARED / "tanpura.mp3").exists() and not any(x["name"] == "tanpura" for x in items):
        d = json.loads((SHARED / "tanpura.json").read_text(encoding="utf-8"))
        items.insert(0, {"name": "tanpura", "mood": "calm, devotional, neutral: the default", "file": str(SHARED / "tanpura.mp3"), **d})
    return items


def path_of(item):
    return pathlib.Path(item["file"]) if item.get("file") else LIB / f"{item['name']}.mp3"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["find", "add", "list", "scan", "use"])
    ap.add_argument("a", nargs="?")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--min", type=float, default=40, help="shortest length in seconds")
    ap.add_argument("--name")
    ap.add_argument("--mood", default="")
    ap.add_argument("--keep", action="store_true", help="keep a file even though the scan found dropouts")
    a = ap.parse_args()
    if a.cmd == "find":
        for i, x in enumerate(search(a.a, a.min), 1):
            print(f"{i:2}. {x['duration_s']:6.0f} s  {x['license']:4} {x['source']:9} {x['title'][:56]:56} by {x['creator']}\n      {x['landing_url']}")
        return
    if a.cmd == "scan":
        gaps = scan(a.a)
        print("clean: no dropouts" if not gaps else "dropouts (listen to these seconds): " + ", ".join(f"{s}-{e}" for s, e in gaps))
        return
    if a.cmd == "list":
        for x in read_lib():
            print(f"{x['name']:22} {x.get('seconds', '?'):>5} s  {x.get('license', ''):10} {x.get('mood', '')}\n{'':22} {x.get('credit', '')}")
        return
    if a.cmd == "add":
        if not HAS_CHANNEL:
            sys.exit("choose a channel first: python reel.py use <slug>")
        res = search(a.a, a.min)
        try:
            x = res[int(a.b) - 1]
        except (TypeError, ValueError, IndexError):
            sys.exit("give the number of a result from `music find` with the same words")
        name = re.sub(r"[^a-z0-9-]+", "-", (a.name or x["title"]).lower()).strip("-")[:40]
        LIB.mkdir(parents=True, exist_ok=True)
        dest = LIB / f"{name}.mp3"
        if dest.exists():
            sys.exit(f"{name} is already in the library; choose another --name")
        f = subprocess.run([sys.executable, "-I", str(OV / "sfx_fetch.py"), "--audio-url", x["audio_url"], "--name", name,
                            "--attribution", x["attribution"], "--dir", str(LIB), "--credits", str(LIB / "credits.txt")],
                           capture_output=True, text=True)
        if f.returncode != 0 or not dest.exists():
            sys.exit(f"download failed: {(f.stderr or f.stdout)[-200:]}")
        gaps = scan(dest)
        if gaps and not a.keep:
            dest.rename(dest.with_suffix(".rejected.mp3"))
            sys.exit(f"{name}: the sound drops out at {gaps} s (often a person talking or a stop). Not added; the file is kept as "
                     f"{name}.rejected.mp3 to listen to. Add it anyway with --keep.")
        lic = {"cc0": "CC0 1.0", "by": "CC BY", "pdm": "Public domain"}.get(x["license"], x["license"])
        items = [i for i in read_lib() if i.get("name") != "tanpura" or not i.get("file")]
        items = [i for i in items if not i.get("file")]
        items.append({"name": name, "track": x["title"], "artist": x["creator"], "url": x["landing_url"], "license": lic,
                      "credit": f"Music: \"{x['title']}\" by {x['creator']} ({x['source'].capitalize()}), {lic}",
                      "mood": a.mood, "seconds": round(x["duration_s"]), "dropouts": gaps})
        (LIB / "library.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"added {name} ({round(x['duration_s'])} s, {lic})" + (f"; dropouts at {gaps}" if gaps else "; scan clean"))
        return
    if a.cmd == "use":
        ep = episode(a.a)
        item = next((i for i in read_lib() if i["name"] == a.b), None)
        if not item:
            sys.exit(f"no bed named {a.b!r}: see `music list`")
        (ep / "assets" / "sfx").mkdir(parents=True, exist_ok=True)
        (ep / "data").mkdir(exist_ok=True)
        shutil.copy(path_of(item), ep / "assets" / "sfx" / "music.mp3")
        (ep / "data" / "music.json").write_text(json.dumps({k: item.get(k) for k in ("track", "artist", "url", "license", "credit")}
                                                           | {"why": item.get("mood", "")}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{ep.name}: bed is now {a.b}. Build again (build_story, check_mix, fast_render) to hear it.")


if __name__ == "__main__":
    main()
