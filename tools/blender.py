"""Blender for the `blender` art style (realistic 3D): the program, its connection to Claude (MCP), and free assets.

usage: python reel.py blender status                      is Blender here, are the Claude connection and the people set up
       python reel.py blender fetch                       set up both: Blender Lab's official MCP server and MPFB, pinned
       python reel.py blender people                      the ready-made clothes a K.person can wear, and the poses and feelings
       python reel.py blender find model|texture|hdri <words>     search Poly Haven (all CC0: free, no credit needed)
       python reel.py blender get  model|texture|hdri <id>        download one into .cache/blender-assets/
       python reel.py blender mcp                         (started by the dashboard for Claude, not by hand)

The connection. `mcp` starts a background Blender of its own on a free local port and the MCP server that talks to it, and
stops both when Claude's run ends. The dashboard gives it only to the chat of an episode in the `blender` style, so two
channels never share one Blender. Claude tries scenes there with test frames; the storyboard and the clips are rendered
from the same scene files by tools/blender_scenes.py, with no Claude involved.

Blender's own settings are left alone: the add-on lives in vendor/blender-mcp/user/. The MCP server is GPL and is fetched
from its own source (projects.blender.org/lab/blender_mcp), not kept in this repository.

The people. MPFB is the MakeHuman community's human generator for Blender (GPL; its bodies, skins and clothes are CC0). It is
installed in vendor/mpfb/ and only used by tools/blender_kit/make_person.py, which saves each person it makes; scenes load that.
"""
import concurrent.futures
import glob
import hashlib
import http.client
import json
import os
import pathlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ENGINE = pathlib.Path(__file__).resolve().parent.parent
LIB = ENGINE / "vendor" / "blender-mcp"
SRC, USER, VENV = LIB / "src", LIB / "user", LIB / "venv"
REPO = "https://projects.blender.org/lab/blender_mcp.git"
PIN = "dbbf836ad4b1025f14a2b3b504c43903f39e0b04"           # 29 Sep 2026, version 1.0.2. Change only after testing.
ASSETS = ENGINE / ".cache" / "blender-assets"
PEOPLE = ENGINE / "vendor" / "mpfb"
MPFB = ("https://extensions.blender.org/download/sha256:c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad/add-on-mpfb-v2.0.18.zip",
        "c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad")
_MH = "https://files.makehumancommunity.org/"
PACKS = {                                                   # all CC0; 28 Dec 2026. Change only after testing.
    "asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip": "b542127a8e25547c7c29c19f2d1d2adb9a664c80396ecd694095dbc8028a0107",
    "functional/faceunits01.zip": "d113107bd7eb59f3af4df6fc0ec29bfcc593f496d0b336aec14f086a80ce7146",
    "asset_packs/eyebrows01/eyebrows01_cc0.zip": "5425891dce613bef85c7117f7843cd49d57d1fb28127e76d77d2a2eaccb4fe78",
    "asset_packs/eyelashes01/eyelashes01_cc0.zip": "b7b5eb97cfb930d93e8c067885801443bcab2dcbbe6c2c2cfff7ad87992077e8",
    "asset_packs/dress01/dress01_cc0.zip": "f49ba54a3c93acd3c3307cc5a96cfc65daf8abfed9212a7e580791d821c9e93a",
    "asset_packs/suits01/suits01_cc0.zip": "2b1d8676f3863b188e9eea98c1d8f234543d54c440e791d92b819f8ee1861f19",
    "asset_packs/shirts01/shirts01_cc0.zip": "a5a723b0e84a109bb190fcfeac7f1de4138d875da3e30fe5b3340eac9f38bcd3",
}
PEOPLE_PIN = hashlib.sha256(json.dumps([MPFB, PACKS]).encode()).hexdigest()[:16]
KINDS = {"model": "models", "texture": "textures", "hdri": "hdris"}


def blender():
    """The Blender program, or None. BLENDER_PATH wins, for an unusual place."""
    for c in (os.environ.get("BLENDER_PATH"), shutil.which("blender"), os.path.expanduser("~/.local/bin/blender"),
              "/Applications/Blender.app/Contents/MacOS/Blender",
              *sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender*\blender.exe"), reverse=True)):
        if c and os.path.isfile(c):
            return c
    return None


def gpu_args():
    """Linux with a usable GPU: Vulkan, a third faster than OpenGL on the server's Intel graphics (28 Dec 2026)."""
    if sys.platform.startswith("linux") and any(os.access(p, os.R_OK | os.W_OK) for p in glob.glob("/dev/dri/renderD*")):
        return ["--gpu-backend", "vulkan"]
    return []


def contained(cmd):
    """Linux: Blender in a unit of its own and first in line when memory runs out. Inside the reelsmith service, a Blender
    killed for memory makes systemd stop the whole service: dashboards, Claude's run and all (28 Dec 2026)."""
    if not sys.platform.startswith("linux"):
        return cmd
    if shutil.which("choom"):
        cmd = [shutil.which("choom"), "-n", "900", "--", *cmd]
    run = f"/run/user/{os.getuid()}"
    if shutil.which("systemd-run") and os.path.exists(run + "/bus"):
        os.environ.setdefault("XDG_RUNTIME_DIR", run)
        scope = [shutil.which("systemd-run"), "--user", "--scope", "--quiet", "--collect", "--"]
        if subprocess.run([*scope, "true"], capture_output=True).returncode == 0:
            cmd = [*scope, *cmd]
    return cmd


def ready():
    return blender() is not None


def _server():
    return VENV / ("Scripts/blender-mcp.exe" if os.name == "nt" else "bin/blender-mcp")


def mcp_ready():
    try:
        return ready() and _server().is_file() and (LIB / "ready").read_text().strip() == PIN
    except OSError:
        return False


def _env():
    return dict(os.environ, BLENDER_USER_RESOURCES=str(USER))


def people_ready():
    try:
        return ready() and (PEOPLE / "ready").read_text().strip() == PEOPLE_PIN
    except OSError:
        return False


def _download(url, out, sha):
    """A large file in parts at once (the server gives each connection little), checked against its fingerprint."""
    ask = lambda headers: urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cc0-asset-fetch/1.0", **headers}), timeout=120)
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "cc0-asset-fetch/1.0"}), timeout=60) as r:
        size, ranges = int(r.headers.get("Content-Length") or 0), r.headers.get("Accept-Ranges") == "bytes"
    n = min(8, max(1, size // 4_000_000)) if ranges else 1
    step = -(-size // n) if size else 0

    def part(i):
        first, last, got, misses = i * step, min(size, (i + 1) * step) - 1, bytearray(), 0
        while True:
            try:
                with ask({"Range": f"bytes={first + len(got)}-{last}"} if n > 1 else {}) as r:
                    while block := r.read(1 << 18):         # in small blocks: what came before a cut is kept
                        got += block
                        misses = 0
                if n == 1 or len(got) > last - first:
                    return bytes(got)
            except (OSError, http.client.HTTPException) as e:
                why = e
            else:
                why = "the connection was cut"
            misses += 1
            if misses > 6:
                sys.exit(f"{url.rsplit('/', 1)[-1]}: could not be downloaded ({why}); run this again, it goes on from the last finished file")
            if n == 1:
                got.clear()
            time.sleep(3 * misses)
    with concurrent.futures.ThreadPoolExecutor(n) as ex, open(out, "wb") as f:
        for data in ex.map(part, range(n)):
            f.write(data)
    with open(out, "rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != sha:
            sys.exit(f"{url.rsplit('/', 1)[-1]}: the download is damaged or was changed at its source; run this again")


def fetch_people():
    if people_ready():
        return
    print("fetching the human generator (about 420 MB)…", flush=True)
    user = PEOPLE / "user"
    user.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PEOPLE) as td:
        zip_ = pathlib.Path(td) / "mpfb.zip"
        _download(MPFB[0], zip_, MPFB[1])
        subprocess.run([blender(), "--background", "--command", "extension", "install-file", "-r", "user_default", "--enable", str(zip_)],
                       env=dict(os.environ, BLENDER_USER_RESOURCES=str(user)), check=True, stdout=subprocess.DEVNULL)
        data = (user / "extensions" / ".user" / "user_default" / "mpfb" / "data").resolve()
        data.mkdir(parents=True, exist_ok=True)
        for name, sha in PACKS.items():
            done = PEOPLE / f"done-{sha[:12]}"
            if done.is_file():
                continue
            print("  ", name.rsplit("/", 1)[-1], flush=True)
            _download(_MH + name, zip_, sha)
            with zipfile.ZipFile(zip_) as z:
                for m in z.infolist():
                    if data not in (data / m.filename).resolve().parents and m.filename.strip("/"):
                        sys.exit("bad file name in the download")
                    if not m.filename.startswith(("proxymeshes/", "__MACOSX")):
                        z.extract(m, data)
            done.touch()
    (PEOPLE / "ready").write_text(PEOPLE_PIN + "\n")
    print("people ready")


def show_people():
    data = PEOPLE / "user" / "extensions" / ".user" / "user_default" / "mpfb" / "data" / "clothes"
    print("cut to the body: wrap, skirt, tunic, robe, shirt, blouse, trousers, shawl, veil")
    print("ready-made:", ", ".join(sorted(p.name for p in data.glob("*") if p.is_dir() and "beard" not in p.name and "moustache" not in p.name)) or "nothing (python reel.py blender fetch)")
    src = (ENGINE / "tools" / "blender_kit" / "people.py").read_text(encoding="utf-8")
    for what, name in (("poses", "POSES"), ("feelings", "FEEL")):
        block = re.search(rf"^{name} = \{{$(.*?)^\}}$", src, re.S | re.M).group(1)
        print(what + ":", ", ".join(re.findall(r'^    "(\w+)":', block, re.M)))


def fetch():
    exe = blender()
    if not exe:
        sys.exit("Blender is not installed (the home page check list has the steps)")
    fetch_people()
    if mcp_ready():
        print("ready: nothing more to do")
        return
    git = shutil.which("git") or sys.exit("git is not installed: install it, then run this again")
    SRC.mkdir(parents=True, exist_ok=True)
    if not (SRC / ".git").is_dir():
        subprocess.run([git, "init", "--quiet", str(SRC)], check=True)
        subprocess.run([git, "-C", str(SRC), "remote", "add", "origin", REPO], check=True)
    print("fetching Blender Lab's MCP server…", flush=True)
    subprocess.run([git, "-C", str(SRC), "fetch", "--quiet", "--depth", "1", "origin", PIN], check=True)
    subprocess.run([git, "-C", str(SRC), "checkout", "--quiet", "--detach", PIN], check=True)
    print("installing it…", flush=True)
    subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    py = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run([str(py), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", str(SRC / "mcp")], check=True)
    # the kit importable in the live Blender: `import kit as K`
    start = USER / "scripts" / "startup"
    start.mkdir(parents=True, exist_ok=True)
    (start / "reelsmith_kit.py").write_text(f"import sys\nsys.path.insert(0, {str(ENGINE / 'tools' / 'blender_kit')!r})\n\n\ndef register():\n    pass\n")
    zip_ = LIB / "addon.zip"
    run = lambda *a: subprocess.run([exe, "--background", "--command", "extension", *a], env=_env(), check=True, stdout=subprocess.DEVNULL)
    run("build", "--source-dir", str(SRC / "addon" / "blender_mcp_addon"), "--output-filepath", str(zip_))
    run("install-file", "-r", "user_default", "--enable", str(zip_))
    (LIB / "ready").write_text(PIN + "\n")
    print("ready")


def mcp():
    """stdio MCP server + its own Blender. Nothing may be printed on stdout except by the server."""
    if not mcp_ready():
        sys.exit("not set up: python reel.py blender fetch")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log = ENGINE / ".cache" / "blender-mcp.log"
    log.parent.mkdir(exist_ok=True)
    kids = []

    def stop(*_):
        for p in kids:
            if p.poll() is None:
                p.terminate()
        if _:
            sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        with open(log, "w") as f:
            kids.append(subprocess.Popen(contained([blender(), "--background", *gpu_args(), "--online-mode", "--command", "blender_mcp", "--host", "127.0.0.1", "--port", str(port)]),
                                         cwd=ENGINE, env=_env(), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT))
        for _ in range(60):                                 # (--online-mode: the add-on refuses its local port without it)
            with socket.socket() as c:
                if c.connect_ex(("127.0.0.1", port)) == 0:
                    break
            if kids[0].poll() is not None:
                sys.exit(f"Blender did not start, see {log}")
            time.sleep(0.25)
        env = dict(_env(), BLENDER_MCP_HOST="127.0.0.1", BLENDER_MCP_PORT=str(port), BLENDER_PATH=blender())
        kids.append(subprocess.Popen([str(_server())], cwd=ENGINE, env=env))
        while kids[1].poll() is None:                       # ends when Claude closes the connection
            time.sleep(0.5)
    finally:
        stop()


# ---------------------------------------------------------------- Poly Haven: scanned models, surfaces and skies, all CC0
def _get(url):
    if not url.startswith(("https://api.polyhaven.com/", "https://dl.polyhaven.org/")):
        raise SystemExit("unexpected download address")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cc0-asset-fetch/1.0"}), timeout=120) as r:
        return r.read()


def find(kind, words):
    words = " ".join(words).split()
    cache = ASSETS / f"{kind}.json"
    if not cache.is_file() or time.time() - cache.stat().st_mtime > 7 * 86400:
        data = _get("https://api.polyhaven.com/assets?type=" + KINDS[kind])
        ASSETS.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
    hits = []
    for aid, a in json.loads(cache.read_text(encoding="utf-8")).items():
        text = " ".join([aid.replace("_", " "), a.get("name", ""), *a.get("tags", []), *a.get("categories", [])]).lower()
        score = sum(w.lower() in text for w in words)
        if score:
            hits.append((score, a.get("download_count", 0), aid, a))
    for score, _, aid, a in sorted(hits, key=lambda h: h[:2], reverse=True)[:25]:
        d = a.get("dimensions") or []
        size = " x ".join(f"{x / 1000:.1f}" for x in d) + " m" if d else ""
        poly = a.get("polycount") or 0
        weight = f"{poly / 1000:.0f}k polygons" if kind == "model" else ""
        print(f"{aid:32} {size:19} {weight:25} {', '.join(a.get('tags', [])[:7])}")
    if not hits:
        print("nothing found: try one broader English word")


def get(kind, aid):
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", aid):
        sys.exit("that is not an asset id (see `find`)")
    d = ASSETS / kind / aid
    if (d / "asset.json").is_file():
        print("already here:", aid)
        return
    j = json.loads(_get("https://api.polyhaven.com/files/" + aid))
    pick = lambda e, *res: next(e[r] for r in res if r in e)
    want, files = {}, {}                                    # relative path -> {url, md5}
    if kind == "hdri":
        files["hdr"] = aid + ".hdr"
        want[files["hdr"]] = pick(j["hdri"], "2k", "1k")["hdr"]
    elif kind == "texture":
        for key, src in (("diffuse", "Diffuse"), ("rough", "Rough"), ("normal", "nor_gl"), ("disp", "Displacement")):
            if src in j:
                files[key] = f"{key}.jpg"
                want[files[key]] = pick(j[src], "2k", "1k")["jpg"]
    else:
        g = pick(j["gltf"], "1k", "2k")["gltf"]
        files["gltf"] = aid + ".gltf"
        want = {files["gltf"]: g, **g.get("include", {})}
    for rel, f in want.items():
        p = (d / rel).resolve()
        if d.resolve() not in p.parents:
            sys.exit("bad file name in the download")
        data = _get(f["url"])
        if f.get("md5") and hashlib.md5(data).hexdigest() != f["md5"]:
            sys.exit(f"{rel}: the download is damaged, try again")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    (d / "asset.json").write_text(json.dumps({"id": aid, "kind": kind, "files": files, "licence": "CC0",
                                              "source": "https://polyhaven.com/a/" + aid}, indent=1))
    print("got", kind, aid)


def main(a):
    cmd = a[0] if a else ""
    if cmd == "status":
        print("Blender:", blender() or "not installed", "| Claude connection:", "ready" if mcp_ready() else "not set up (python reel.py blender fetch)",
              "| people:", "ready" if people_ready() else "not set up (python reel.py blender fetch)")
    elif cmd == "fetch":
        fetch()
    elif cmd == "people":
        show_people()
    elif cmd == "mcp":
        mcp()
    elif cmd == "find" and len(a) > 2 and a[1] in KINDS:
        find(a[1], a[2:])
    elif cmd == "get" and len(a) > 2 and a[1] in KINDS:
        for x in a[2:]:
            get(a[1], x)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
