"""Scene sound effects for purana episodes (founder, 17 Nov 2026): every sound matches what is on screen
(a tiger roars when the tiger appears, pilgrims chant "Swamiye Saranam Ayyappa" over the pilgrims, the river runs
under the river scene).

usage: python tools/scene_sfx.py eNNN-slug [--refetch ID,ID]

Reads storyboard/scenes.json; each scene may have
  "sfx": [{"id": "s10-roar", "query": "tiger roar", "gen": "deep tiger roar, close, echo in a courtyard",
           "at": 0.8, "dur": 4, "gain": 0.7, "gen_only": false}]
  - query: searched on Openverse (Freesound CC0/CC-BY, free) first; the first clip at least half as long as dur wins
  - lib:   name of a clip in the shared library brand/sounds/ (index.json), used first (e.g. a chant we recorded)
  - commons: optional Wikimedia Commons search words (defaults to query) when Openverse has nothing
  WEB RECORDINGS ONLY (founder, 17 Nov 2026): never generate sounds. If no licensed clip exists, the effect is
  skipped and reported; culture-specific ones (a "Swamiye Saranam Ayyappa" chant) go in brand/sounds/ once.
  - at:    seconds after the scene starts; dur: seconds used; gain: 0.1-1.0 level in the bed (before ducking)
Writes assets/sfx/<id>.mp3 (peak-normalised), appends credits (CC0/CC-BY/PD only) to assets/sfx/credits.txt, and records
"file" and "source" on each entry in scenes.json. Existing files are kept (re-runs cost nothing).
The build (tools/build_story.py) places each effect at scene start + at, ducked under the voice.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys

from _paths import CHANNEL as TOP, ENGINE, PY, brand, exe

OV = ENGINE / ".claude/skills/openverse-sfx/scripts"


def openverse(query, dur, dest, credits):
    r = subprocess.run([sys.executable, "-I", str(OV / "sfx_search.py"), "--query", query, "--max-results", "6",
                        "--max-ms", str(int(max(dur * 4, 8) * 1000))], capture_output=True, text=True)
    try:
        res = json.loads(r.stdout).get("results", [])
    except ValueError:
        return None
    res = [x for x in res if x.get("duration_s", 0) >= dur * 0.5]
    if not res:
        return None
    x = res[0]
    raw = dest.with_suffix(".raw.mp3")
    f = subprocess.run([sys.executable, "-I", str(OV / "sfx_fetch.py"), "--audio-url", x["audio_url"], "--name", raw.stem,
                        "--attribution", x["attribution"], "--dir", str(dest.parent), "--credits", str(credits)],
                       capture_output=True, text=True)
    if f.returncode != 0 or not raw.exists():
        return None
    return raw, f"openverse: {x['title']} ({x['license']}) {x.get('landing_url', '')}"


def library(name, dest):
    idx = brand("sounds/index.json")
    if not name or not idx.exists():
        return None
    for e in json.loads(idx.read_text()):
        if e.get("name") == name and brand("sounds/" + e["file"]).exists():
            raw = dest.with_suffix(".raw.mp3")
            raw.write_bytes(brand("sounds/" + e["file"]).read_bytes())
            return raw, f"library: {e['file']} ({e.get('credit', 'own recording')})"
    return None


def commons(query, dur, dest, credits):
    """Wikimedia Commons audio with a free licence (CC0 / CC-BY / CC-BY-SA / public domain)."""
    import urllib.parse
    import urllib.request
    ua = {"User-Agent": "hindu-puranam-sfx/0.2 (sound search)"}

    def get(params):
        u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(dict(params, format="json"))
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=ua), timeout=30))
    try:
        hits = get({"action": "query", "list": "search", "srsearch": query + " filetype:audio", "srnamespace": 6, "srlimit": 8})
        titles = [h["title"] for h in hits["query"]["search"]]
        if not titles:
            return None
        info = get({"action": "query", "titles": "|".join(titles), "prop": "imageinfo", "iiprop": "url|extmetadata|size",
                    "iiurlwidth": 0})
    except Exception:
        return None
    for pg in info["query"]["pages"].values():
        ii = (pg.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "")
        if not re.search(r"CC0|CC BY|CC-BY|Public domain|PD", lic, re.I) or re.search(r"NC|ND", lic):
            continue
        dur_s = float(ii.get("duration") or 0) if ii.get("duration") else None
        if dur_s is not None and dur_s < dur * 0.5:
            continue
        artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "unknown"))
        raw = dest.with_suffix(".raw" + pathlib.Path(ii["url"]).suffix)
        try:
            raw.write_bytes(urllib.request.urlopen(urllib.request.Request(ii["url"], headers=ua), timeout=60).read())
        except Exception:
            continue
        mp3 = dest.with_suffix(".raw.mp3")
        subprocess.run([exe("ffmpeg"), "-y", "-loglevel", "error", "-i", str(raw), "-ac", "2", "-ar", "44100", str(mp3)])
        raw.unlink(missing_ok=True)
        if not mp3.exists():
            continue
        title = pg["title"][5:]
        with open(credits, "a") as f:
            f.write(f'"{title}" by {artist}, {lic}, Wikimedia Commons: {ii.get("descriptionurl", "")}\n')
        return mp3, f"commons: {title} ({lic})"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--refetch", default="")
    a = ap.parse_args()
    ep = TOP / a.episode
    sp = ep / "storyboard/scenes.json"
    scenes = json.loads(sp.read_text())
    out = ep / "assets/sfx"
    out.mkdir(parents=True, exist_ok=True)
    credits = out / "credits.txt"
    refetch = set(filter(None, a.refetch.split(",")))
    missing = []
    for s in scenes:
        for e in s.get("sfx") or []:
            dest = out / f"{e['id']}.mp3"
            if dest.exists() and e["id"] not in refetch:
                e["file"] = str(dest.relative_to(ep))
                continue
            got = library(e.get("lib"), dest)
            if not got and e.get("query"):
                got = openverse(e["query"], e.get("dur", 3), dest, credits)
            if not got and (e.get("commons") or e.get("query")):
                got = commons(e.get("commons") or e["query"], e.get("dur", 3), dest, credits)
            if not got:
                missing.append(e["id"])
                print(f"  {e['id']}: no licensed web recording found ({e.get('query')}), skipped", flush=True)
                continue
            raw, src = got
            subprocess.run([sys.executable, "-I", str(OV / "sfx_normalize.py"), "--mode", "peak", "--target", "-3",
                            str(raw), str(dest)], capture_output=True)
            if not dest.exists():
                raw.rename(dest)
            else:
                raw.unlink(missing_ok=True)
            e["file"], e["source"] = str(dest.relative_to(ep)), src
            print(f"  {e['id']}: {src}", flush=True)
            sp.write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
    sp.write_text(json.dumps(scenes, ensure_ascii=False, indent=1))
    print("done" + (f" · skipped (no licensed recording): {', '.join(missing)}" if missing else ""))


if __name__ == "__main__":
    main()
