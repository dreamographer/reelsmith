"""Where things live. Every tool imports this instead of working out paths itself.

ENGINE  = the repository (code, shared guides, shared brand assets). Same for every channel.
CHANNEL = one channel's own folder, channels/<slug>/: its settings, topics, episodes, keys, dashboard data.

Which channel a command works on, first match wins:
  1. the environment variable REELSMITH_CHANNEL (a slug, or a full path); the dashboard always sets it
  2. the current directory, when it is inside channels/<slug>/
  3. the file .current-channel in the repository root (written by `python reel.py use <slug>`)
  4. the only channel, when exactly one exists
"""
import datetime as dt
import os
import pathlib
import shutil
import sys

ENGINE = pathlib.Path(__file__).resolve().parent.parent
CHANNELS = ENGINE / "channels"
PY = sys.executable                      # the interpreter that is running now (the project's venv, set up by start.py)


def list_channels():
    """Slugs of every channel folder that has a channel.json."""
    if not CHANNELS.is_dir():
        return []
    return sorted(p.name for p in CHANNELS.iterdir() if (p / "channel.json").is_file())


def _resolve():
    v = os.environ.get("REELSMITH_CHANNEL", "").strip()
    if v:
        p = pathlib.Path(v)
        return p.resolve() if p.is_absolute() else CHANNELS / v
    try:
        rel = pathlib.Path.cwd().resolve().relative_to(CHANNELS)
        if rel.parts:
            return CHANNELS / rel.parts[0]
    except ValueError:
        pass
    cur = ENGINE / ".current-channel"
    if cur.is_file() and cur.read_text().strip():
        return CHANNELS / cur.read_text().strip()
    found = list_channels()
    if len(found) == 1:
        return CHANNELS / found[0]
    return None


_channel = _resolve()


class _NoChannel:
    """Stands in when no channel is selected: any use stops with a clear message instead of a confusing path error."""

    def _stop(self, *a, **k):
        found = list_channels()
        raise SystemExit("No channel selected. " + (
            f"Channels: {', '.join(found)}. Run: python reel.py use <slug>   (or set REELSMITH_CHANNEL)" if found
            else "No channel exists yet. Create one from the home page (python start.py) or: python reel.py new"))

    __truediv__ = __fspath__ = __str__ = __getattr__ = _stop


CHANNEL = _channel if _channel is not None else _NoChannel()
HAS_CHANNEL = _channel is not None


def channel_info():
    """channel.json of the current channel as a dict ({} when there is none)."""
    import json
    try:
        return json.loads((CHANNEL / "channel.json").read_text(encoding="utf-8")) if HAS_CHANNEL else {}
    except (OSError, ValueError):
        return {}


def brand(rel):
    """A brand file: the channel's own copy (channels/<slug>/brand/...) if it has one, else the shared one."""
    if HAS_CHANNEL and (CHANNEL / "brand" / rel).exists():
        return CHANNEL / "brand" / rel
    return ENGINE / "brand" / rel


def own(rel):
    """A file that belongs to one channel only (music, sounds, end credit, end card, storytelling guide): always
    channels/<slug>/brand/<rel>, never a shared fallback, so one channel's content cannot reach another's reels."""
    if not HAS_CHANNEL:
        return ENGINE / ".no-channel" / rel   # a path that does not exist
    return CHANNEL / "brand" / rel


def exe(name):
    """Full path of a command-line program (so `moda`, `npx`, `claude` also start on Windows, where they are .cmd files)."""
    return shutil.which(name) or name


def h264(bitrate):
    """ffmpeg arguments for an H.264 video stream at about this bitrate ("14M"). The Mac's hardware encoder there
    (fast, little CPU); libx264 elsewhere, because h264_videotoolbox exists only on macOS."""
    import sys
    if sys.platform == "darwin":
        return ["-c:v", "h264_videotoolbox", "-b:v", bitrate]
    return ["-c:v", "libx264", "-preset", "veryfast", "-b:v", bitrate, "-maxrate", bitrate,
            "-bufsize", f"{2 * int(bitrate.rstrip('M'))}M"]


def funnel_host():
    """This computer's public Tailscale Funnel name (box.tailnet.ts.net) when Funnel is switched on for it, else None.
    Used to offer a reel to Instagram from a fixed address instead of a brand-new Cloudflare quick-tunnel name."""
    import json
    import subprocess
    ts = shutil.which("tailscale")
    if not ts:
        return None
    try:
        r = subprocess.run([ts, "status", "--json"], capture_output=True, text=True, timeout=10)
        s = json.loads(r.stdout or "{}").get("Self") or {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    caps = list(s.get("Capabilities") or []) + list((s.get("CapMap") or {}).keys())
    name = (s.get("DNSName") or "").rstrip(".")
    return name if name and s.get("Online") and "funnel" in caps else None


def load_env():
    """Keys: the shared .env in the repository root, then the channel's own .env on top of it. Never printed."""
    from dotenv import load_dotenv
    load_dotenv(ENGINE / ".env")
    if HAS_CHANNEL:
        load_dotenv(CHANNEL / ".env", override=True)


def trash(path, label=""):
    """Never delete: move a file or folder into the channel's .trash/ (ignored by git). Returns the new path."""
    path = pathlib.Path(path)
    if not path.exists():
        return None
    box = CHANNEL / ".trash"
    box.mkdir(exist_ok=True)
    dest = box / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{label + '-' if label else ''}{path.name}"
    shutil.move(str(path), dest)
    return dest


def thumb(src, dst, size=900):
    """Small JPEG copy of an image (longest side `size`)."""
    from PIL import Image
    im = Image.open(src).convert("RGB")
    im.thumbnail((size, size), Image.LANCZOS)
    im.save(dst, "JPEG", quality=85)


def episode(arg):
    """An episode folder from what was typed: a path that exists, or an episode id inside the channel."""
    p = pathlib.Path(arg)
    return p.resolve() if p.is_dir() else (CHANNEL / arg)


def chrome():
    """A Chromium-family browser for headless rendering. Set CHROME_PATH in .env if it is somewhere unusual."""
    cands = [os.environ.get("CHROME_PATH", ""),
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands += [os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
                      os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"):
        if shutil.which(n):
            return shutil.which(n)
    raise SystemExit("No Chrome, Chromium or Edge found. Install one, or set CHROME_PATH in .env")
