"""The Lemo-Opuscar film-style library (https://github.com/lemomo-ai/lemo-opuscar), fetched into vendor/lemo-opuscar/.

usage: python reel.py lemo fetch            get the library at the pinned version (render tools, guides, style guides)
       python reel.py lemo demo <slug>      also get one style's demo film source, to read as an example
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
PIN = "00a7f9ec99c8686265a8ca4ed9a3fdaaf27ea6f4"       # 17 Nov 2026, library version 2.0.0. Change only after testing.

# The styles the picker offers: the ones that suit narrated story reels and need no image model. Any other slug from
# `lemo list` can be added here; then run `lemo fetch` again.
PICKS = ["shadow-puppet", "papercut-red", "paper-lantern", "paper-popup", "ink-wash", "ukiyoe", "woodcut", "stained-glass",
         "gilded-illumination", "crayon-book", "watercolor", "printed-long-take", "silhouette-rhythm", "vintage-collage"]

BASE = ["/*.md", "/package.json", "/package-lock.json", "/LICENSE", "/LICENSES/", "/REUSE.toml", "/requirements.txt",
        "/core/", "!/core/assets/", "/styles/README.md", "/styles/*/STYLE.md", "/styles/*/style.json"]


def git(*args, check=True):
    return subprocess.run([shutil.which("git") or "git", "-C", str(LIB), *args], check=check)


def patterns():
    extra = []
    for slug in PICKS:
        extra += [f"/styles/{slug}/poster.jpg", f"/styles/{slug}/DEMO.md"]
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
    print(f"ready: {LIB.relative_to(ENGINE)}  ({len(styles())} styles, {len([s for s in styles() if s['slug'] in PICKS])} in the picker)")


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


def ready():
    return (LIB / "core" / "render" / "video.mjs").is_file() and (LIB / "node_modules" / "playwright-core").is_dir()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        fetch()
    elif cmd == "demo" and len(sys.argv) > 2:
        demo(sys.argv[2])
    elif cmd == "list":
        for s in styles():
            print(f"{'*' if s['slug'] in PICKS else ' '} {s['slug']:24} {s['en']:32} {s.get('category_en', '')}")
        print("\n* = offered in the style picker as film-<slug>" if styles() else "not fetched yet: python reel.py lemo fetch")
    elif cmd == "status":
        print("ready" if ready() else "not ready: python reel.py lemo fetch", "| pinned to", PIN[:10], "|", LIB)
    else:
        sys.exit(__doc__)
