"""The Lemo-Opuscar film-style library (https://github.com/lemomo-ai/lemo-opuscar), fetched into vendor/lemo-opuscar/.

usage: python reel.py lemo fetch            get the library at the pinned version (render tools, guides, style guides,
                                            every style's poster)
       python reel.py lemo demo <slug>      also get one style's demo film source (and its tools), to read as an example
       python reel.py lemo list             the styles, and which ones the style picker offers
       python reel.py lemo status           is it here, which version

What it is: 99 film styles, each a written style guide plus a demo film made entirely in code (browser canvas,
WebGL, three.js), and a small render toolkit that captures such a page frame by frame. Reelsmith uses the toolkit and
the style guides for its `film-<slug>` art styles (tools/film_scenes.py).

Why it is fetched and not kept in this repository: its code is MIT, but its guides and style files are CC BY-NC 4.0
(free to use for making your own films, commercial ones included; not free to resell as part of another product).
Fetching it from its own source at a pinned version keeps both licences intact. vendor/ is not in git.
The licence files arrive with it: vendor/lemo-opuscar/LICENSE and LICENSES/.
"""
import json
import pathlib
import shutil
import subprocess
import sys

ENGINE = pathlib.Path(__file__).resolve().parent.parent
LIB = ENGINE / "vendor" / "lemo-opuscar"
REPO = "https://github.com/lemomo-ai/lemo-opuscar.git"
PIN = "439b98af08b04400f8fd8a8dd19cd773c0c96532"       # 26 Nov 2026, library version 2.0.0 (the one the lemo-opuscar
                                                       # Claude plugin uses). Change only after testing.

# The featured styles: shown first in the picker.
# Every other style of the library is offered too, under "More film styles" (offered() below).
PICKS = ["shadow-puppet", "papercut-red", "paper-lantern", "paper-popup", "ink-wash", "ukiyoe", "woodcut", "stained-glass",
         "gilded-illumination", "crayon-book", "watercolor", "printed-long-take", "silhouette-rhythm", "vintage-collage"]

# Styles that draw with an image generator (style.json "needs": ["image-generation"]). The film path draws everything
# in code, and the library says never to draw their characters in code as a stand-in, so the picker leaves them out.
NEEDS_SKIP = {"image-generation"}

# Styles built from real material (archive film, photos, scans, satellite imagery): the picker says so.
MATERIAL = {"Edit & Documentary", "Instruments & Evidence"}

BASE = ["/*.md", "/package.json", "/package-lock.json", "/LICENSE", "/LICENSES/", "/REUSE.toml", "/requirements.txt",
        "/core/", "!/core/assets/", "/styles/README.md", "/styles/*/STYLE.md", "/styles/*/style.json",
        "/styles/*/poster.jpg"]


def git(*args, check=True):
    return subprocess.run([shutil.which("git") or "git", "-C", str(LIB), *args], check=check)


def patterns():
    extra = []
    for slug in PICKS:
        extra += [f"/styles/{slug}/DEMO.md"]
    keep = LIB / ".reelsmith-demos"
    for slug in (keep.read_text().split() if keep.exists() else []):
        extra += [f"/styles/{slug}/"]
    return BASE + extra


def checkout():
    git("sparse-checkout", "set", "--no-cone", *patterns())
    git("checkout", "--quiet", "--detach", PIN)


def fetch():
    if not shutil.which("git"):
        sys.exit("git is not installed: install it, then run this again")
    if not (LIB / ".git").is_dir():
        LIB.mkdir(parents=True, exist_ok=True)
        git("init", "--quiet")
        git("remote", "add", "origin", REPO)
        git("config", "remote.origin.promisor", "true")
        git("config", "remote.origin.partialclonefilter", "blob:none")
    print("fetching the library (first time: a few minutes, about 15 MB)…", flush=True)
    git("fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", PIN)
    checkout()
    npm = shutil.which("npm")
    if not npm:
        sys.exit("fetched, but Node.js is missing: install Node.js 20+, then run this again (it installs two packages)")
    print("installing the two packages the render tools need (playwright-core, three)…", flush=True)
    subprocess.run([npm, "install", "--omit=dev", "--no-audit", "--no-fund", "--silent"], cwd=LIB, check=True)
    print(f"ready: {LIB.relative_to(ENGINE)}  ({len(styles())} styles, {len(offered())} in the picker, {len(PICKS)} featured)")


def demo(slug):
    if not (LIB / "styles" / slug / "STYLE.md").exists():
        sys.exit(f"no such style: {slug} (see `lemo list`)")
    keep = LIB / ".reelsmith-demos"
    have = set(keep.read_text().split()) if keep.exists() else set()
    keep.write_text("\n".join(sorted(have | {slug})) + "\n")
    print(f"fetching the demo source of {slug}…", flush=True)
    checkout()
    print(f"ready: {(LIB / 'styles' / slug / 'demo').relative_to(ENGINE)}  (an example to read; write your own scenes)")


def styles():
    out = []
    for p in sorted((LIB / "styles").glob("*/style.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except ValueError:
            pass
    return out


def offered():
    """The styles the picker offers, as style.json dicts: the featured PICKS first (in their order), then every other
    style the film path can draw, by library category and number. Leaves out the template and NEEDS_SKIP styles."""
    by = {s.get("slug"): s for s in styles()}
    first = [by[k] for k in PICKS if k in by]
    cats = []
    for s in by.values():
        c = s.get("category_en", "")
        if c not in cats:
            cats.append(c)
    rest = [s for s in by.values()
            if s.get("slug") not in PICKS and s.get("num") and not NEEDS_SKIP & set(s.get("needs", []))]
    rest.sort(key=lambda s: (cats.index(s.get("category_en", "")), int(s["num"]) if str(s["num"]).isdigit() else 999))
    return first + rest


def ready():
    return (LIB / "core" / "render" / "video.mjs").is_file() and (LIB / "node_modules" / "playwright-core").is_dir()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        fetch()
    elif cmd == "demo" and len(sys.argv) > 2:
        demo(sys.argv[2])
    elif cmd == "list":
        on = {s["slug"] for s in offered()}
        for s in styles():
            mark = "*" if s["slug"] in PICKS else "+" if s["slug"] in on else "✦" if NEEDS_SKIP & set(s.get("needs", [])) else " "
            print(f"{mark} {s['slug']:24} {s['en']:32} {s.get('category_en', '')}")
        print("\n* = featured in the style picker, + = in the picker under More film styles (both as film-<slug>),\n"
              "✦ = needs an image generator, not offered" if styles() else "not fetched yet: python reel.py lemo fetch")
    elif cmd == "status":
        print("ready" if ready() else "not ready: python reel.py lemo fetch", "| pinned to", PIN[:10], "|", LIB)
    else:
        sys.exit(__doc__)
