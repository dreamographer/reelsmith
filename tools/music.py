"""Background music beds: find licensed ones on the web, keep a small library per channel, choose one per episode.

usage: python reel.py music find "soft piano lofi" [--min 40]       search the web (Openverse: Freesound, Jamendo)
       python reel.py music add "soft piano lofi" 2 --name piano-calm --mood "tender, sad"   keep result 2
       python reel.py music list                                     the channel's library
       python reel.py music scan <file.mp3>                          look for dropouts (talking, coughs, a stop)
       python reel.py music use <episode> <name>                     this episode's bed (then build again)
       python reel.py music auto <episode>                           choose a bed that fits (build_story runs this)

Every bed belongs to one channel: channels/<slug>/brand/music/<name>.mp3 + library.json + credits.txt. There is no
shared bed (owner, 12 Dec 2026): one channel's music never plays under another channel's reel.

`auto` keeps a bed the owner already chose. Otherwise it reads the episode's wish, storyboard/music.json, written with
the storyboard:
    {"bed": "<library name>"}                                   use this bed from the library, or
    {"query": "soft piano lofi", "mood": "light, playful"}      words to find a new one on the web
It takes the named bed, else the library bed whose mood fits the wish (or the topic) best, preferring beds this
channel has used least. With nothing fitting (or an empty library) it searches the web with the wish's words,
downloads the first clean result, adds it to the library and uses it. Music is never generated.

Only music under CC0, CC BY or public domain is found: it may be used in a reel with a credit line. Music under
ordinary copyright (film songs, label releases) is NOT made usable by a credit; Instagram mutes or removes such reels.
To use such a song, add it inside the Instagram app from its own music library when posting by hand.

An episode's bed: <episode>/assets/sfx/music.mp3 + data/music.json; its credit line goes into first-comment.txt.
`add` and `auto` scan each file and refuse one with dropouts (a person talking, a stop) unless --keep.
"""
import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys

from _paths import CHANNEL as ROOT, ENGINE, HAS_CHANNEL, channel_info, episode, exe

OV = ENGINE / ".claude/skills/openverse-sfx/scripts"
LIB = (ROOT / "brand" / "music") if HAS_CHANNEL else None   # the channel's own library; there is no shared one
FALLBACK_QUERY = "calm instrumental background"   # only when neither the wish nor the channel gives words
STOP = set("a an the and or of to in on for with by at from is are this that it its as be not no but music bed beat "
           "loop track background soft calm".split())


def need_channel():
    if not HAS_CHANNEL:
        sys.exit("choose a channel first: python reel.py use <slug>")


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
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def path_of(item):
    return LIB / f"{item['name']}.mp3"


def words(*texts):
    return {w for t in texts for w in re.findall(r"[a-z]+", str(t or "").lower()) if len(w) > 2 and w not in STOP}


def fetch(x, name, mood, keep=False):
    """Download search result x into the library as <name>.mp3. Returns the library item, or None if it was refused."""
    LIB.mkdir(parents=True, exist_ok=True)
    dest = LIB / f"{name}.mp3"
    f = subprocess.run([sys.executable, "-I", str(OV / "sfx_fetch.py"), "--audio-url", x["audio_url"], "--name", name,
                        "--attribution", x["attribution"], "--dir", str(LIB), "--credits", str(LIB / "credits.txt")],
                       capture_output=True, text=True)
    if f.returncode != 0 or not dest.exists():
        print(f"download failed: {(f.stderr or f.stdout)[-200:]}")
        return None
    gaps = scan(dest)
    if gaps and not keep:
        dest.rename(dest.with_suffix(".rejected.mp3"))
        print(f"{name}: the sound drops out at {gaps} s (often a person talking or a stop). Not added; the file is kept as "
              f"{name}.rejected.mp3 to listen to.")
        return None
    lic = {"cc0": "CC0 1.0", "by": "CC BY", "pdm": "Public domain"}.get(x["license"], x["license"])
    item = {"name": name, "track": x["title"], "artist": x["creator"], "url": x["landing_url"], "license": lic,
            "credit": f"Music: \"{x['title']}\" by {x['creator']} ({x['source'].capitalize()}), {lic}",
            "mood": mood, "seconds": round(x["duration_s"]), "dropouts": gaps}
    items = [i for i in read_lib() if i.get("name") != name] + [item]
    (LIB / "library.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"added {name} ({item['seconds']} s, {lic})" + (f"; dropouts at {gaps}" if gaps else "; scan clean"))
    return item


def free_name(title):
    base = re.sub(r"[^a-z0-9-]+", "-", (title or "bed").lower()).strip("-")[:36] or "bed"
    name, k = base, 2
    while (LIB / f"{name}.mp3").exists() or (LIB / f"{name}.rejected.mp3").exists():
        name, k = f"{base}-{k}", k + 1
    return name


def sources_place():
    """Where this channel posts sources and credits: "comment" (first-comment.txt, the default) or "caption"
    (settings.json post.sources, chosen per channel by the owner)."""
    try:
        s = json.loads((ROOT / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    return "caption" if ((s.get("post") or {}).get("sources") == "caption") else "comment"


def credit_comment(ep, credit):
    """Put the bed's credit line where the channel keeps its sources (replacing an older music line): the end of
    first-comment.txt, or, for a channel with post.sources "caption", the caption just above its hashtag line."""
    f = ep / ("caption.txt" if sources_place() == "caption" else "first-comment.txt")
    if not credit or not f.exists():
        return
    lines = [ln for ln in f.read_text(encoding="utf-8").rstrip().splitlines() if not ln.strip().startswith("Music:")]
    while lines and not lines[-1].strip():
        lines.pop()
    tags = []
    if f.name == "caption.txt" and lines and lines[-1].strip().startswith("#"):
        tags = ["", lines.pop()]
        while lines and not lines[-1].strip():
            lines.pop()
    f.write_text("\n".join(lines + ["", credit] + tags) + "\n", encoding="utf-8")


def use(ep, item, why=None):
    (ep / "assets" / "sfx").mkdir(parents=True, exist_ok=True)
    (ep / "data").mkdir(exist_ok=True)
    shutil.copy(path_of(item), ep / "assets" / "sfx" / "music.mp3")
    (ep / "data" / "music.json").write_text(json.dumps({k: item.get(k) for k in ("name", "track", "artist", "url", "license", "credit", "gain") if item.get(k) is not None}
                                                       | {"why": why or item.get("mood", "")}, ensure_ascii=False, indent=2), encoding="utf-8")
    credit_comment(ep, item.get("credit"))


def times_used():
    """How often each library bed was used by this channel's episodes (to vary the music)."""
    n = {}
    for f in ROOT.glob("e[0-9][0-9][0-9]-*/data/music.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        k = d.get("name") or d.get("track")
        n[k] = n.get(k, 0) + 1
    return n


def recent(ep, n=2):
    """Beds of the n newest other episodes of this channel (by folder name), newest first."""
    out = []
    for d in sorted(ROOT.glob("e[0-9][0-9][0-9]-*"), reverse=True):
        f = d / "data" / "music.json"
        if d.name == ep.name or not f.exists() or d.name > ep.name:
            continue
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(m.get("name") or m.get("track"))
        if len(out) == n:
            break
    return out


def channel_query(lib):
    """Search words that keep this channel's sound: its channel.json music_query, else the words its beds share."""
    q = channel_info().get("music_query")
    if q:
        return q
    count = {}
    for i in lib:
        for w in words(i.get("track"), i["name"]):
            count[w] = count.get(w, 0) + 1
    top = [w for w, _ in sorted(count.items(), key=lambda kv: -kv[1])[:2]]
    return " ".join(top + ["instrumental"]) if top else FALLBACK_QUERY


def auto(ep):
    if (ep / "assets" / "sfx" / "music.mp3").exists():
        print(f"{ep.name}: keeps its chosen bed")
        return True
    wish_f = ep / "storyboard" / "music.json"
    try:
        wish = json.loads(wish_f.read_text(encoding="utf-8")) if wish_f.exists() else {}
    except ValueError:
        wish = {}
    lib = [i for i in read_lib() if path_of(i).exists()]
    named = next((i for i in lib if i["name"] == wish.get("bed")), None)
    if named:
        use(ep, named, wish.get("mood"))
        print(f"{ep.name}: bed is {named['name']} (named in storyboard/music.json)")
        return True
    topic = {}
    if (ep / "topic.json").exists():
        try:
            topic = json.loads((ep / "topic.json").read_text(encoding="utf-8"))
        except ValueError:
            pass
    want = words(wish.get("mood"), wish.get("query")) or words(topic.get("mood"), topic.get("title"), topic.get("hook"))
    used = times_used()
    scored = sorted(lib, key=lambda i: (-len(want & words(i.get("mood"), i.get("track"), i["name"])),
                                       used.get(i["name"], 0) + used.get(i.get("track"), 0)))
    best = scored[0] if scored else None
    fit = len(want & words(best.get("mood"), best.get("track"), best["name"])) if best else 0
    # a library bed is good enough when it shares words with the wish, or when no new search was asked for; but not a
    # third episode in a row on the same bed unless the wish named it
    last = recent(ep)
    repeat = best and (not fit or wish.get("query")) and len(last) == 2 and all(x in (best["name"], best.get("track")) for x in last)
    if best and (fit >= 1 or not wish.get("query")) and not repeat:
        use(ep, best, wish.get("mood"))
        print(f"{ep.name}: bed is {best['name']} from the library ({best.get('mood', '')})")
        return True
    query = wish.get("query") or channel_query(lib)
    print(f"{ep.name}: " + ("the best library bed was used by the last two episodes" if repeat else "no library bed fits")
          + f"; searching the web for \"{query}\"")
    seen = {i.get("url") for i in read_lib()}
    tries, results, q = 0, [], query.split()
    while q and not results:            # the search wants every word: drop words from the end until something is found
        results = [x for x in search(" ".join(q), 45) if x.get("landing_url") not in seen]
        if not results and len(q) > 1:
            print(f"  nothing for \"{' '.join(q)}\"; trying fewer words")
        q = q[:-1]
    for x in results:
        if x.get("landing_url") in seen or not x.get("audio_url"):
            continue
        tries += 1
        item = fetch(x, free_name(x["title"]), wish.get("mood") or query)
        if item:
            use(ep, item, wish.get("mood"))
            print(f"{ep.name}: bed is {item['name']} (new, from the web)")
            return True
        if tries >= 4:
            break
    if best:
        use(ep, best, wish.get("mood"))
        print(f"{ep.name}: nothing clean found on the web; using {best['name']} from the library")
        return True
    print(f"{ep.name}: no music found (library empty, web search gave nothing usable). "
          f"Try `python reel.py music find \"<words>\"` and `music add`.")
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["find", "add", "list", "scan", "use", "auto"])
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
    need_channel()
    if a.cmd == "list":
        for x in read_lib():
            print(f"{x['name']:22} {x.get('seconds', '?'):>5} s  {x.get('license', ''):10} {x.get('mood', '')}\n{'':22} {x.get('credit', '')}")
        return
    if a.cmd == "add":
        res = search(a.a, a.min)
        try:
            x = res[int(a.b) - 1]
        except (TypeError, ValueError, IndexError):
            sys.exit("give the number of a result from `music find` with the same words")
        name = re.sub(r"[^a-z0-9-]+", "-", (a.name or x["title"]).lower()).strip("-")[:40]
        if (LIB / f"{name}.mp3").exists():
            sys.exit(f"{name} is already in the library; choose another --name")
        if not fetch(x, name, a.mood, a.keep):
            sys.exit("not added (add it anyway with --keep)")
        return
    if a.cmd == "use":
        ep = episode(a.a)
        item = next((i for i in read_lib() if i["name"] == a.b and path_of(i).exists()), None)
        if not item:
            sys.exit(f"no bed named {a.b!r}: see `music list`")
        use(ep, item)
        print(f"{ep.name}: bed is now {a.b}. Build again (build_story, check_mix, fast_render) to hear it.")
        return
    if a.cmd == "auto":
        sys.exit(0 if auto(episode(a.a)) else 1)


if __name__ == "__main__":
    main()
