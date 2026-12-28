#!/usr/bin/env python3
"""Channel dashboard server: JSON API + media serving + jobs runner + Claude chat, for ONE channel.

usage: python dashboard/server.py --channel <slug> [--port 8781] [--host 127.0.0.1]
(normally started by hub.py, one process per channel, so channels never share state.)
ENGINE = the repository; ROOT = the channel folder channels/<slug>/ (settings, topics, episodes, keys, data).
"""
import argparse
import glob
import html
import json
import mimetypes
import os
import base64
import re
import tempfile
import shutil
import subprocess
import sys
import threading
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse, quote

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ENGINE, "tools"))
if "--channel" in sys.argv:                      # must be known before _paths is imported
    os.environ["REELSMITH_CHANNEL"] = sys.argv[sys.argv.index("--channel") + 1]
import _paths  # noqa: E402
if not _paths.HAS_CHANNEL or not os.path.isfile(os.path.join(str(_paths.CHANNEL), "channel.json")):
    raise SystemExit("server.py needs a channel: python dashboard/server.py --channel <slug>  (or start everything with: python start.py)")
ROOT = str(_paths.CHANNEL)
PY = sys.executable
import chat  # noqa: E402
import lan  # noqa: E402
import telegram_bot  # noqa: E402
import automation  # noqa: E402


CH_REL = "channels/" + os.path.basename(ROOT)


def chat_ctx(what):
    """First line of every chat message: which channel and what scope. Claude runs in the repository root."""
    name = channel_info().get("name") or CHANNEL_NAME          # read each time: the chat may have renamed the channel
    return f"[Reelsmith · channel: {name} · channel folder: {CH_REL}/ · {what}]"


def TOOL(name):
    """Absolute path of an engine tool; jobs run with the channel folder as working directory."""
    return os.path.join(ENGINE, "tools", name)


def channel_info():
    try:
        with open(os.path.join(ROOT, "channel.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d.setdefault("slug", os.path.basename(ROOT))
    d.setdefault("name", d["slug"])
    return d


CHANNEL_NAME = channel_info()["name"]
from art_style import DEFAULT as STYLE_DEFAULT, INFO as STYLE_INFO, MODES as STYLE_MODES  # noqa: E402

STATIC = os.path.join(HERE, "static")
DATA = os.path.join(ROOT, "dashboard-data")
JOBS_DIR = os.path.join(DATA, "jobs")
TOPICS = os.path.join(ROOT, "topics")
IST = datetime.now().astimezone().tzinfo          # this computer's time zone (the name is kept from the first version)
EP_RE = re.compile(r"^e\d{3}-[a-z0-9-]+$")
STAGES = ["topic", "research", "script", "storyboard", "clips", "voice", "video", "review", "ready", "posted"]
HF = "hyperframes@0.9.12"
DEFAULT_SNAP_AT = "3,15,30,45,60,75,90"
METRIC_FIELDS = ["views", "reach", "likes", "comments", "shares", "saves", "follows"]
DUE = [("24h", timedelta(hours=24)), ("72h", timedelta(hours=72)), ("7d", timedelta(days=7))]
CTYPES = {
    ".mp4": "video/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg", ".png": "image/png", ".ttf": "font/ttf", ".woff2": "font/woff2",
    ".md": "text/markdown; charset=utf-8", ".txt": "text/plain; charset=utf-8",
    ".json": "application/json; charset=utf-8", ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml", ".webm": "video/webm", ".gif": "image/gif", ".csv": "text/csv; charset=utf-8",
}

# child processes need the usual tool locations even when launched from Finder
ENV = os.environ.copy()
_extra = [os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"]
ENV["PATH"] = os.pathsep.join([os.path.dirname(PY)] +             # the project venv first: `python` in a job or chat is ours
                              [p for p in ENV.get("PATH", "").split(os.pathsep) if p] +
                              [p for p in _extra if p not in ENV.get("PATH", "").split(os.pathsep) and os.path.isdir(p)])
ENV["REELSMITH_CHANNEL"] = ROOT
ENV["PYTHONIOENCODING"] = "utf-8"
ENV["PYTHONUTF8"] = "1"

STATUS_LOCK = threading.Lock()
TOPICS_LOCK = threading.Lock()


class ApiError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


# ---------------------------------------------------------------- helpers
def now():
    return datetime.now(IST)


def now_iso():
    return now().isoformat(timespec="seconds")


def iso_from_ts(ts):
    return datetime.fromtimestamp(ts, IST).isoformat(timespec="seconds")


def parse_iso(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=IST)


def write_json_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp-{os.getpid()}-{threading.get_ident()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def media_url(abs_path):
    """URL of a file: /media/ for the channel's own files, /engine/ for the shared brand folder."""
    abs_path = os.path.abspath(str(abs_path))
    shared = os.path.join(ENGINE, "brand")
    if not abs_path.startswith(os.path.abspath(ROOT) + os.sep) and abs_path.startswith(shared + os.sep):
        return "/engine/" + quote(os.path.relpath(abs_path, shared).replace(os.sep, "/"))
    rel = os.path.relpath(abs_path, ROOT).replace(os.sep, "/")
    return "/media/" + quote(rel)


def ep_dir(ep_id):
    if not ep_id or not EP_RE.match(ep_id):
        raise ApiError(400, f"bad episode id: {ep_id!r}")
    d = os.path.join(ROOT, ep_id)
    if not os.path.isdir(d):
        raise ApiError(404, f"no such episode: {ep_id}")
    return d


def list_episode_ids():
    return sorted((n for n in os.listdir(ROOT) if EP_RE.match(n) and os.path.isdir(os.path.join(ROOT, n))),
                  reverse=True)


def safe_path(rel, base=ROOT):
    """Resolve rel under base; None if outside, hidden, node_modules or secret."""
    rel = unquote(rel).replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    for p in parts:
        if p == ".." or p.startswith(".") or p == "node_modules" or p.lower().startswith(".env"):
            return None
    full = os.path.realpath(os.path.join(base, *parts))
    base_real = os.path.realpath(base)
    if full != base_real and not full.startswith(base_real + os.sep):
        return None
    # re-check the resolved path (symlinks)
    for p in os.path.relpath(full, base_real).split(os.sep):
        if p != "." and (p.startswith(".") or p == "node_modules"):
            return None
    return full


# ---------------------------------------------------------------- episode model
def default_status(ep_id):
    return {"title": None, "final_video": None,
            "script_review": {"state": "pending", "note": "", "at": None},
            "video_review": {"state": "pending", "note": "", "at": None},
            "posted_at": None, "ig_url": None, "metrics": [], "history": []}


def load_status(ep_id):
    st = default_status(ep_id)
    raw = read_json(os.path.join(ROOT, ep_id, "status.json"), {})
    if isinstance(raw, dict):
        st.update(raw)
    for k in ("script_review", "video_review"):
        if not isinstance(st.get(k), dict):
            st[k] = {"state": "pending", "note": "", "at": None}
        st[k].setdefault("state", "pending")
    if not isinstance(st.get("metrics"), list):
        st["metrics"] = []
    if not isinstance(st.get("history"), list):
        st["history"] = []
    return st


def update_status(ep_id, fn, event=None, note=""):
    """Load, mutate with fn(status), append history, write atomically. Returns the new status."""
    ep_dir(ep_id)
    with STATUS_LOCK:
        st = load_status(ep_id)
        if not st.get("title"):
            st["title"] = episode_title(ep_id, st)
        fn(st)
        if event:
            st["history"].append({"at": now_iso(), "event": event, "note": note or ""})
        write_json_atomic(os.path.join(ROOT, ep_id, "status.json"), st)
        return st


def episode_title(ep_id, st=None):
    st = st if st is not None else load_status(ep_id)
    tj = read_json(os.path.join(ROOT, ep_id, "topic.json"), {})
    if st.get("upload") and isinstance(tj, dict) and tj.get("title"):
        return tj["title"]                 # an uploaded video: Claude or the owner writes the title after the episode exists
    if st.get("title"):
        return st["title"]
    if isinstance(tj, dict) and tj.get("title"):
        return tj["title"]
    md = read_text(os.path.join(ROOT, ep_id, "research", "RESEARCH.md"))
    if md:
        for line in md.splitlines():
            if line.startswith("# "):
                return line[2:].strip()
    return ep_id


def has_caption(ep_id):
    return bool((read_text(os.path.join(ROOT, ep_id, "caption.txt")) or "").strip())


def episode_videos(ep_id):
    d = os.path.join(ROOT, ep_id)
    out = []
    for p in glob.glob(os.path.join(d, "*.mp4")):
        if os.path.basename(p).startswith("."):
            continue
        s = os.stat(p)
        out.append({"name": os.path.basename(p), "path": p, "size": s.st_size, "mtime": s.st_mtime})
    out.sort(key=lambda v: v["mtime"], reverse=True)
    return out


def final_video_name(ep_id, st, videos):
    if st.get("final_video") and os.path.isfile(os.path.join(ROOT, ep_id, st["final_video"])):
        return st["final_video"]
    ig = [v for v in videos if v["name"].endswith("-ig.mp4")]
    if ig:
        return ig[0]["name"]
    return videos[0]["name"] if videos else None


def metrics_due(st):
    posted = parse_iso(st.get("posted_at")) if st.get("posted_at") else None
    if not posted:
        return []
    have = {m.get("label") for m in st.get("metrics", []) if isinstance(m, dict)}
    age = now() - posted
    order = [lab for lab, _ in DUE]
    latest = max((order.index(l) for l in have if l in order), default=-1)  # a later snapshot covers earlier ones
    return [lab for lab, dt in DUE if age >= dt and lab not in have and order.index(lab) > latest]


def is_purana(ep_id):
    """Story flow (script -> storyboard -> clips -> voice -> video). Every episode uses it, except an old one that
    carries its own build script. (The name is kept from the first channel, which told purana stories.)"""
    return not os.path.isfile(os.path.join(ROOT, ep_id, "tools", "build.py"))


def story_scenes(ep_id):
    sc = read_json(os.path.join(ROOT, ep_id, "storyboard", "scenes.json"), []) or []
    return [s for s in sc if isinstance(s, dict) and "n" in s]


def derive(ep_id):
    """Stage derivation. See DASHBOARD-SPEC.md; interpretation documented in the report."""
    d = os.path.join(ROOT, ep_id)
    st = load_status(ep_id)
    videos = episode_videos(ep_id)
    has_research = os.path.isfile(os.path.join(d, "research", "RESEARCH.md"))
    has_script = os.path.isfile(os.path.join(d, "SCRIPT.md"))
    has_vo = os.path.isfile(os.path.join(d, "assets", "audio", "vo.mp3"))
    script_ok = st["script_review"].get("state") == "approved"
    video_ok = st["video_review"].get("state") == "approved"
    due = []
    needs_what = None
    purana = is_purana(ep_id)
    scenes = story_scenes(ep_id) if purana else []
    sb = os.path.join(d, "storyboard")
    frames_done = bool(scenes) and all(os.path.isfile(os.path.join(sb, s.get("image") or "-")) for s in scenes)
    clips_done = bool(scenes) and all(os.path.isfile(os.path.join(d, s.get("clip") or f"assets/clips/c{s['n']:02d}.mp4")) for s in scenes)
    if st.get("archived"):
        stage = "archived"        # founder archived it on Instagram: off the board, kept in Tracking
    elif st.get("rejected"):
        stage = "rejected"        # founder rejected it: off the board, files kept
    elif st.get("posted_at"):
        stage = "posted"
        due = metrics_due(st)
        if due:
            needs_what = f"metrics_{due[0]}"
    elif st.get("upload") and not video_ok:            # made outside Reelsmith and uploaded: only the texts are made here
        if job_running(ep_id) or CHAT.is_running(ep_id):
            stage = "video"                            # being prepared, or Claude is writing the texts
        elif not videos:
            stage, needs_what = "video", "upload_failed"
        else:
            stage, needs_what = "review", "review_video" if has_caption(ep_id) else "upload_texts"
    elif videos:
        if video_ok:
            stage = "ready"
            needs_what = None if (st.get("publish") or {}).get("scheduled_at") else "publish"
        else:
            stage, needs_what = "review", "review_video"
    elif has_vo:
        stage = "video"           # voiced; video being built
    elif purana and has_script and frames_done:
        if not script_ok:
            stage, needs_what = "storyboard", "approve_storyboard"
        elif not clips_done:
            stage, needs_what = "clips", "make_clips"
        else:
            stage, needs_what = "voice", "confirm_voice"
    elif purana and has_script:
        stage = "storyboard"      # script written; frames being made
    elif has_script:
        if script_ok:
            stage = "voice"       # approved script, waiting for voice
        else:
            stage, needs_what = "script", "approve_script"
    elif has_research:
        stage = "script"          # researched; script being written
    else:
        stage = "topic"           # picked; research not done yet
        if os.path.isdir(os.path.join(d, "research")):
            stage = "research"
        if st.get("await_style"):
            needs_what = "choose_style"   # the runner picked the topic and waits for the founder's art style
    if st.get("auto") and stage not in ("posted", "archived", "rejected") and auto_on():
        if (st["auto"].get("failed")):
            needs_what = "auto_failed"
        elif needs_what in ("approve_storyboard", "make_clips", "confirm_voice", "review_video", "publish"):
            needs_what = None
            if stage == "review" and st["video_review"].get("state") in (None, "", "pending"):
                stage = "ready"           # in the automation's posting queue
    elif needs_what == "publish" and auto_on():
        needs_what = None                 # approved: the automation posts it from its queue (auto_queue)
    fv = final_video_name(ep_id, st, videos)
    return {"id": ep_id, "title": episode_title(ep_id, st), "stage": stage, "stage_index": STAGES.index(stage) if stage in STAGES else -1,
            "needs_you": needs_what is not None, "needs_what": needs_what, "metrics_due": due,
            "status": st, "videos": videos, "final_video_name": fv, "purana": purana,
            "frames_done": frames_done, "clips_done": clips_done, "n_scenes": len(scenes),
            "style": episode_style(ep_id), "scheduled_at": (st.get("publish") or {}).get("scheduled_at")}


def episode_style(ep_id):
    """The episode's art style id: storyboard/style.txt, or None while nothing is chosen (tools then use the default)."""
    name = (read_text(os.path.join(ROOT, ep_id, "storyboard", "style.txt")) or "").strip()
    return name if name in STYLE_MODES else None


def styles_payload():
    base = os.path.join(ENGINE, "brand", "style-samples")
    moda = moda_ready(wait=True)
    out = []
    # a channel may limit its picker (settings.json "styles": {"show": [ids]}, set from its chat); missing = every style
    show = set((load_settings().get("styles") or {}).get("show") or [])
    for it in STYLE_INFO:
        it = {**it, "channel_hidden": bool(show) and it["id"] not in show}   # the picker still shows the chosen one
        img, vid = os.path.join(base, it["id"] + ".jpg"), os.path.join(base, it["id"] + ".mp4")
        needs_moda = "moda" in (STYLE_MODES[it["id"]]["frames"], ) or STYLE_MODES[it["id"]]["clips"] == "ai"
        poster = it.get("poster")              # a film style: the library's own poster of its demo film
        if poster and not os.path.isfile(img) and os.path.isfile(os.path.join(ENGINE, "vendor", "lemo-opuscar", "styles", poster, "poster.jpg")):
            out.append({**it, **STYLE_MODES[it["id"]], "sample": f"/lemo-poster/{poster}.jpg", "sample_video": None,
                        "needs_moda": False, "available": True})
            continue
        avail = moda or not needs_moda
        if STYLE_MODES[it["id"]].get("kit"):             # house film-route styles render with the film library's tools
            try:
                import lemo
                avail = avail and lemo.ready()
            except ImportError:
                avail = False
        if STYLE_MODES[it["id"]]["frames"] == "blender":
            avail = style_usable(it["id"])
        out.append({**it, **STYLE_MODES[it["id"]], "sample": media_url(img) if os.path.isfile(img) else None,
                    "sample_video": media_url(vid) if os.path.isfile(vid) else None,
                    "needs_moda": needs_moda, "available": avail})
    return {"styles": out, "default": STYLE_DEFAULT, "moda": moda}


_MODA = {"at": 0.0, "ok": False, "busy": False}


def _moda_check():
    exe = shutil.which("moda", path=ENV["PATH"])
    ok = False
    if exe:
        try:
            r = subprocess.run([exe, "account", "status", "--json"], capture_output=True, text=True, timeout=25, env=ENV)
            ok = bool(json.loads(r.stdout or "{}").get("ok"))
        except (subprocess.TimeoutExpired, ValueError, OSError):
            ok = False
    import time
    _MODA.update(at=time.time(), ok=ok, busy=False)
    return ok


def moda_ready(wait=False):
    """Is the Moda CLI installed and logged in? (A free call.) Cached for a minute. wait=False never blocks: it
    returns the last known answer and refreshes in the background."""
    import time
    if time.time() - _MODA["at"] < 60:
        return _MODA["ok"]
    if wait or _MODA["at"] == 0.0 and wait is None:
        return _moda_check()
    if not _MODA["busy"]:
        _MODA["busy"] = True
        threading.Thread(target=_moda_check, daemon=True).start()
    return _MODA["ok"]


def style_brief(style):
    """What the storyboard chat must know about the chosen art style (appended to RUNNER_PROMPT)."""
    label = next((i["label"] for i in STYLE_INFO if i["id"] == style), style)
    txt = (f"\n\nArt style for this episode (chosen by the founder): {style} ({label}). storyboard/style.txt is already set; "
           "do not change it. Read brand/ART-STYLE.md for this style before writing any scene prompt.")
    how = STYLE_MODES[style]
    if how["frames"] == "code":
        txt += (" This style uses NO image model: skip storyboard/characters.txt and Moda. scenes.json still needs n, vo, en, sfx "
                "and a one-line `prompt` describing the picture. Draw the cast once in storyboard/code/cast.py (functions that "
                "draw each character, with pose arguments, split into body / head / arm layers) and write one "
                "storyboard/code/sNN.py per scene with tools/puppet.py (pattern: brand/examples/code-scene-s03.py). Then run "
                "python reel.py storyboard <this episode> (it renders the stills), LOOK at every still, and fix the "
                "drawing until each scene reads clearly before you stop.")
    elif how.get("kit") == "facecut":
        txt += (" This is the FACE-CUT COLLAGE style: NO image model, skip storyboard/characters.txt and Moda. The cast are the "
                "owner's own characters: face sets cut from their face sheets (python reel.py faces list --episode <this episode> "
                "names them and their expressions). If that list is empty, STOP: say that this style needs a face sheet and that "
                "the owner can upload one on the Storyboard tab (Characters), and make nothing else. Otherwise run "
                "python reel.py faces kit <this episode> (it sets up storyboard/film/ with the kit, the faces, fonts and paper), "
                "then read brand/ART-STYLE.md (Face-cut collage) and storyboard/film/README.md, and write the episode's scenes in "
                "storyboard/film/main.js with kit.js: ONE page for all scenes (index.html?scene=<n>&dur=<seconds>). Cast the "
                "characters by their set names; pick each line's expression from the words (a sad line gets a sad face) and "
                "change it on the word that turns. Compose for upright: figures large in the middle band, nothing important in "
                "the bottom 420 px where captions go. scenes.json still needs n, vo, en, sfx and a one-line `prompt`. Then run "
                "python reel.py storyboard <this episode> (it renders the stills) and python reel.py film_scenes <this episode> "
                "--sheet (one picture a second per scene, in storyboard/film/check/). LOOK at every still and sheet and fix the "
                "page until each scene reads clearly, the figure acts (anticipation, action, follow-through) and no face is "
                "cut off or covered, before you stop.")
    elif how["frames"] == "blender":
        txt += (" This is the REALISTIC 3D style, made in Blender: NO image model, skip storyboard/characters.txt and Moda. First "
                "use the Skill tool to load `realistic-video` and read its Blender template (B): the look must be realistic, never "
                "plastic, flat or cartoon-like. Then read brand/ART-STYLE.md (Realistic 3D), tools/blender_kit/kit.py (the functions that make "
                "each of the 12 passes) and brand/examples/blender-scene/. Write storyboard/blender/cast.py (materials, props and sets "
                "scenes share) and one storyboard/blender/sNN.py per scene with build(K, dur). Use scanned free models, surfaces and "
                "skies wherever they fit (python reel.py blender find model|texture|hdri <English words>, then blender get <kind> <id>): they look far more real "
                "than shapes made in code. You have a live Blender through the MCP tools mcp__blender__*: with execute_blender_code run "
                "`import kit as K; result = {'png': K.preview('<episode folder>/storyboard/blender', <scene>, t=<second>, dur=<seconds>, "
                "upto=<how many of the 12 passes>)}`, then Read that picture. Work as the skill says: fix the model, layout and camera first (upto=0), "
                "then add the passes and look again, and change only the pass that is wrong. If the MCP tools are missing, use python reel.py "
                "blender_scenes <this episode> --passes --scene <n> instead. Compose for upright: subject large in the middle two thirds, "
                "nothing important in the bottom 420 px where captions go. People have real-looking faces here, close-ups included: K.person(...) (read tools/blender_kit/people.py) makes a character who can pose, feel, look, talk and walk; one function per character in cast.py, same words and seed in every scene, so the face stays the same. Check faces, hands and cloth in the test frames. scenes.json still needs n, vo, en, sfx, "
                "seconds (just over the narration line's length: every second costs four to seven minutes of rendering) and a one-line `prompt`. "
                "Then run python reel.py storyboard <this episode> --scene <n> for each scene (one at a time: a still takes up to a minute) and python reel.py "
                "blender_scenes <this episode> --sheet --scene <n>. LOOK at every still and sheet and fix the scene until it reads clearly and looks like a "
                "photograph before you stop. Do not render the clips.")
    elif how["frames"] == "film":
        lib = "vendor/lemo-opuscar"
        txt += (f" This is a FILM style from the Lemo-Opuscar library: NO image model, skip storyboard/characters.txt and Moda. "
                f"Every scene is drawn in one web page and captured frame by frame. Read, in this order: {lib}/styles/{how['slug']}/STYLE.md "
                f"(the look: follow its materials, colour, motion, camera and pitfalls sections), {lib}/DIRECTOR.md sections on camera and "
                f"performance, {lib}/TECHNIQUE.md section on frame-by-frame rendering, and {lib}/core/README.md (the page contract). "
                f"For a worked example run `python reel.py lemo demo {how['slug']}` and read {lib}/styles/{how['slug']}/demo/ (do not copy "
                "its story, characters or drawings: write this episode's own). If STYLE.md names tools in demo/tools/ (finding and "
                "logging footage, maps, scans and the like), that same command fetches them: copy what you need into storyboard/film/ "
                "and run it there, never inside vendor/. Packages STYLE.md lists go into storyboard/film/ too. Real material "
                "(archive film, photos, scans, map tiles, imagery) must be public domain, CC0 or CC BY, each piece listed with its "
                "source and licence in first-comment.txt; nothing copyrighted, nothing that only looks free. "
                "Use only the picture side of those guides: voice, "
                "music, sound effects, captions and the final mix are made by Reelsmith's own tools as in docs/PRODUCTION.md, and "
                "the frame is a 1080x1920 reel, so compose for upright: subject large, in the middle two thirds, nothing important in "
                "the bottom 420 px where captions go. scenes.json still needs n, vo, en, sfx and a one-line `prompt`. Copy "
                "brand/examples/film-scene/ to storyboard/film/ and write ONE page for all scenes (index.html?scene=<n>&dur=<seconds>; "
                "cast and props drawn once as functions with pose arguments). Then run python reel.py storyboard <this episode> "
                "(it renders the stills) and python reel.py film_scenes <this episode> --sheet (one picture a second per scene, in "
                "storyboard/film/check/). LOOK at every still and sheet and fix the page until each scene reads clearly, figures "
                "act (anticipation, action, follow-through) and nothing is blank, before you stop.")
    elif how["clips"] == "coded":
        txt += (" The clips for this style are coded, not AI: after the frames exist, look at each frame and write "
                "storyboard/motion/sNN.json (what sways, breathes, flickers, drifts; keys in tools/code_clips.py, example "
                "brand/examples/motion-s03.json) with positions read off that frame. Do this before you stop.")
    return txt


def thumb_url(ep_id):
    sb = sorted(glob.glob(os.path.join(ROOT, ep_id, "storyboard", "thumb*.jpg")))
    if sb:
        return media_url(sb[0])
    cover = os.path.join(ROOT, "ready-to-post", ep_id, "cover.jpg")
    if os.path.isfile(cover):  # the reel's own title frame beats a random photo
        return media_url(cover)
    photos = sorted(glob.glob(os.path.join(ROOT, ep_id, "assets", "photos", "*.jpg")))
    return media_url(photos[0]) if photos else None


def updated_at(ep_id):
    d = os.path.join(ROOT, ep_id)
    best = os.stat(d).st_mtime
    for n in os.listdir(d):
        p = os.path.join(d, n)
        if not n.startswith(".") and os.path.isfile(p):
            best = max(best, os.stat(p).st_mtime)
    return iso_from_ts(best)


def episode_summary(ep_id):
    x = derive(ep_id)
    fv = x["final_video_name"]
    return {"id": ep_id, "title": x["title"], "stage": x["stage"], "stage_index": x["stage_index"],
            "needs_you": x["needs_you"], "needs_what": x["needs_what"], "updated_at": updated_at(ep_id),
            "thumb": thumb_url(ep_id), "purana": x["purana"], "style": x["style"], "uploaded": bool(x["status"].get("upload")), "archived": bool(x["status"].get("archived")),
            "final_video": media_url(os.path.join(ROOT, ep_id, fv)) if fv else None,
            "posted_at": x["status"].get("posted_at"), "scheduled_at": x["scheduled_at"],
            "views": next((m.get("views") for m in reversed(x["status"].get("metrics") or [])
                           if m.get("views") is not None), None)}



# ---------- voice (ElevenLabs voice choice; lookups are free, no speech is generated) ----------
DEFAULT_VOICE = {"id": "pNInz6obpgDQGcFmaJgB", "name": "Adam - Dominant, Firm"}
VOICE_ID_RE = re.compile(r"^[A-Za-z0-9]{10,40}$")
VOICE_CACHE = {}


def load_settings():
    data = read_json(os.path.join(ROOT, "settings.json"), {}) or {}
    if not isinstance(data, dict):
        data = {}
    if not (data.get("voice") or {}).get("id"):
        data["voice"] = dict(DEFAULT_VOICE)
    return data


def voice_tool(cmd, vid):
    if not VOICE_ID_RE.match(vid or ""):
        raise ApiError(400, "a voice ID is letters and digits only (10–40 characters)")
    py = PY
    try:
        r = subprocess.run([py, TOOL("voice_info.py"), cmd, vid], cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=60)
        out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    except (subprocess.TimeoutExpired, ValueError, OSError) as e:
        raise ApiError(502, f"voice lookup failed: {type(e).__name__}")
    if not out.get("ok"):
        raise ApiError(404 if "No voice" in str(out.get("error")) else 502, out.get("error") or (r.stderr or "voice lookup failed")[-300:])
    return out


def voice_info(vid, fresh=False):
    if fresh or vid not in VOICE_CACHE:
        VOICE_CACHE[vid] = voice_tool("info", vid)
    return VOICE_CACHE[vid]


def effective_voice(ep_id):
    """The narrator this episode gets (tools/voices.py): its own, the channel default, the story's, or chosen when recording."""
    import pathlib
    import voices as cast_tool
    v = cast_tool.narrator(pathlib.Path(ROOT) / ep_id)
    if v["source"] == "channel" and not v["name"]:
        v["name"] = load_settings()["voice"].get("name")
    return v


def voiced_with(ep_id):
    meta = read_json(os.path.join(ROOT, ep_id, "data", "vo-meta.json"), {}) or {}
    return meta.get("voice") if os.path.isfile(os.path.join(ROOT, ep_id, "assets", "audio", "vo.mp3")) else None


def episode_speakers(ep_id):
    """Every @NAME: in vo.txt with the voice it gets (tools/voices.py), and whether the recording used it."""
    import pathlib
    import voices as cast_tool
    d = pathlib.Path(ROOT) / ep_id
    meta = read_json(os.path.join(ROOT, ep_id, "data", "vo-meta.json"), {}) or {}
    recorded = set(meta.get("voices") or []) if voiced_with(ep_id) else None
    cast = cast_tool.read_cast()
    out = []
    for name, r in cast_tool.resolve(d, cast).items():
        out.append({"name": name, "role": r["role"], "voice": r["voice"],
                    "voice_name": (cast.get(r["role"] or "") or {}).get("name"),
                    "recorded": None if recorded is None else (r["voice"] in recorded)})
    return out


def voice_cli(args, timeout=60):
    """tools/voices.py with --json; returns its parsed output or raises ApiError with its message."""
    try:
        r = subprocess.run([PY, TOOL("voices.py"), *args, "--json"], cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ApiError(504, "ElevenLabs did not answer in time")
    if r.returncode:
        raise ApiError(502, ((r.stderr or r.stdout or "voice tool failed").strip().splitlines() or ["voice tool failed"])[-1][-300:])
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise ApiError(502, "the voice tool gave no answer")


def cast_file():
    return os.path.join(ROOT, "brand", "voices.json")


def episode_detail(ep_id):
    d = ep_dir(ep_id)
    x = derive(ep_id)
    files = {k: read_text(os.path.join(d, *rel.split("/"))) for k, rel in [
        ("topic_json", "topic.json"), ("research_md", "research/RESEARCH.md"), ("script_md", "SCRIPT.md"),
        ("vo_txt", "vo.txt"), ("cta_txt", "cta.txt"), ("caption_txt", "caption.txt"),
        ("first_comment_txt", "first-comment.txt"), ("auto_reply_json", "auto-reply.json")]}
    credits = []
    raw = read_json(os.path.join(d, "data", "credits.json"), [])
    items = list(raw.items()) if isinstance(raw, dict) else [(None, v) for v in (raw or [])]
    for key, v in items:
        if not isinstance(v, dict):
            continue
        c = dict(v)
        if key is not None:
            c.setdefault("key", key)
        f = c.get("file")
        fp = safe_path(f"{ep_id}/{f}") if f else None
        c["file_url"] = media_url(fp) if fp and os.path.isfile(fp) else None
        credits.append(c)
    pubcfg = load_settings().get("publish") or {}
    trial_default = pubcfg.get("trial") or "off"
    daily_post = (pubcfg.get("time") or "20:30") if pubcfg.get("enabled") and not auto_on() else None
    photos = [media_url(p) for p in sorted(glob.glob(os.path.join(d, "assets", "photos", "*.jpg")))]
    videos = [{"name": v["name"], "url": media_url(v["path"]), "size_mb": round(v["size"] / 1048576, 1),
               "mtime": iso_from_ts(v["mtime"])} for v in x["videos"]]
    kit = os.path.join(ROOT, "ready-to-post", ep_id)
    kit_files = []
    if os.path.isdir(kit):
        kit_files = [{"name": n, "url": media_url(os.path.join(kit, n))} for n in sorted(os.listdir(kit))
                     if not n.startswith(".") and os.path.isfile(os.path.join(kit, n))]
    fv = x["final_video_name"]
    up = x["status"].get("upload")
    if up:
        up = {**up, "info": read_json(os.path.join(d, "upload", "info.json"), None)}
    return {"upload": up or None, "auto_on": auto_on(), "trial_default": trial_default, "daily_post": daily_post, "id": ep_id, "title": x["title"], "stage": x["stage"], "stage_index": x["stage_index"],
            "needs_you": x["needs_you"], "needs_what": x["needs_what"], "metrics_due": x["metrics_due"],
            "style": x["style"], "clips_done_flag": x["clips_done"],
            "status": x["status"], "files": files, "credits": credits, "photos": photos, "videos": videos,
            "final_video": media_url(os.path.join(d, fv)) if fv else None,
            "post_kit": {"exists": os.path.isfile(os.path.join(kit, "reel.mp4")),
                         "dir_url": media_url(kit) + "/", "files": kit_files},
            "voice": effective_voice(ep_id), "voiced_with": voiced_with(ep_id),
            "use_default_voice": load_settings().get("use_default_voice") is not False,
            "voice_replaced": (read_json(os.path.join(d, "data", "vo-meta.json"), {}) or {}).get("replaced") or [],
            "voice_en": load_settings().get("voice_en"),
            "speakers": episode_speakers(ep_id),
            "cast": read_json(cast_file(), {}) or {}, "language_code": channel_info().get("language_code"),
            "has_build": os.path.isfile(os.path.join(d, "tools", "build.py")),
            "has_index": os.path.isfile(os.path.join(d, "index.html")),
            "vo_chars": sum(len((files.get(k) or "").strip()) for k in ("vo_txt", "cta_txt")),
            "purana": x["purana"], "frames_done": x["frames_done"], "clips_done": x["clips_done"],
            "storyboard": storyboard_detail(ep_id) if x["purana"] else None,
            "chat_running": CHAT.is_running(ep_id),
            "costs": {"frame_moda": 10, "clip_moda": 99, "voice_eleven": sum(len((files.get(k) or "")) for k in ("vo_txt", "cta_txt"))},
            "ig_url": x["status"].get("ig_url"),
            "audio": episode_audio(ep_id)}


def music_beds():
    """The channel's music library (tools/music.py): name, mood, credit and a link to listen."""
    lib = os.path.join(ROOT, "brand", "music")
    items = read_json(os.path.join(lib, "library.json"), []) or []
    out = []  # only this channel's beds: there is no shared music
    for it in items:
        f = os.path.join(lib, f"{it.get('name')}.mp3")
        if os.path.isfile(f):
            out.append({"name": it["name"], "track": it.get("track"), "mood": it.get("mood"), "credit": it.get("credit"),
                        "seconds": it.get("seconds"), "url": media_url(f)})
    return out


def episode_audio(ep_id):
    """Audio files the founder can listen to on the dashboard (voiceover first)."""
    d = os.path.join(ROOT, ep_id)

    def u(rel):
        f = rel if os.path.isabs(rel) else os.path.join(d, rel)
        return media_url(f) + f"?v={int(os.stat(f).st_mtime)}" if os.path.isfile(f) else None
    music = os.path.join(d, "assets", "sfx", "music.mp3")  # none yet: the build picks one (tools/music.py auto)
    vo_meta = read_json(os.path.join(d, "data", "vo-meta.json"), {}) or {}
    return {"vo": u("assets/audio/vo.mp3"), "vo_at": iso_from_ts(os.stat(os.path.join(d, "assets/audio/vo.mp3")).st_mtime)
            if os.path.isfile(os.path.join(d, "assets/audio/vo.mp3")) else None,
            "vo_seconds": vo_meta.get("duration") or vo_meta.get("seconds"),
            "mix": u("assets/audio/mix.wav"), "music": u(music), "beds": music_beds(),
            "bed": (read_json(os.path.join(d, "data", "music.json"), {}) or {}).get("track") if os.path.isfile(os.path.join(d, "assets", "sfx", "music.mp3")) else None,
            "endcredit": u(os.path.join(ROOT, "brand", "endcredit", "assets", "audio", "vo.mp3"))}


def storyboard_detail(ep_id):
    d = os.path.join(ROOT, ep_id)
    sb = os.path.join(d, "storyboard")
    out = []
    for s in story_scenes(ep_id):
        img = os.path.join(sb, s.get("image") or "-")
        th = os.path.join(sb, f"thumb{s['n']:02d}.jpg")
        clip = os.path.join(d, s.get("clip") or f"assets/clips/c{s['n']:02d}.mp4")
        out.append({"n": s["n"], "t": s.get("t"), "vo": s.get("vo"), "en": s.get("en"), "motion": s.get("motion"),
                    "notes": s.get("notes") or [],
                    "sfx": [{"id": e.get("id"), "label": e.get("query") or e.get("lib") or e.get("id"), "source": e.get("source"),
                             "url": (media_url(os.path.join(d, e["file"])) + f"?v={int(os.stat(os.path.join(d, e['file'])).st_mtime)}")
                             if e.get("file") and os.path.isfile(os.path.join(d, e["file"])) else None}
                            for e in (s.get("sfx") or [])],
                    "image": media_url(img) + f"?v={int(os.stat(img).st_mtime)}" if os.path.isfile(img) else None,
                    "thumb": media_url(th) + f"?v={int(os.stat(th).st_mtime)}" if os.path.isfile(th) else None,
                    "clip": media_url(clip) + f"?v={int(os.stat(clip).st_mtime)}" if os.path.isfile(clip) else None})
    ch = os.path.join(sb, "characters.png")
    return {"scenes": out, "characters": media_url(ch) + f"?v={int(os.stat(ch).st_mtime)}" if os.path.isfile(ch) else None,
            "page": media_url(os.path.join(d, "storyboard.html")) if os.path.isfile(os.path.join(d, "storyboard.html")) else None}


# ---------------------------------------------------------------- topics
def load_shortlist():
    data = read_json(os.path.join(TOPICS, "shortlist.json"))
    if not isinstance(data, dict):
        data = {"generated_at": None, "items": []}
    data.setdefault("generated_at", None)
    data.setdefault("items", [])
    for it in data["items"]:
        if isinstance(it, dict):
            it.setdefault("status", "new")
            it.setdefault("episode_id", None)
    return data


def topics_payload():
    data = load_shortlist()
    cand = os.path.join(TOPICS, "candidates.json")
    data["candidates_at"] = iso_from_ts(os.stat(cand).st_mtime) if os.path.isfile(cand) else None
    return data


def slugify(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40].strip("-")
    return s or "topic"


def find_item(data, item_id):
    for it in data["items"]:
        if isinstance(it, dict) and str(it.get("id")) == str(item_id):
            return it
    raise ApiError(404, f"no topic with id {item_id!r}")


def new_episode(slug):
    """Make the next episode folder (call with TOPICS_LOCK held). Returns its id."""
    nums = [int(n[1:4]) for n in os.listdir(ROOT) if EP_RE.match(n)]
    n = max(nums) + 1 if nums else 1
    if n > 999:
        raise ApiError(409, "episode numbers are exhausted (e999 reached)")
    ep_id = f"e{n:03d}-{slug}"
    os.makedirs(os.path.join(ROOT, ep_id), exist_ok=False)
    return ep_id


def pick_topic(body):
    with TOPICS_LOCK:
        data = load_shortlist()
        it = find_item(data, body.get("id"))
        if it.get("status") == "picked" and it.get("episode_id") and os.path.isdir(os.path.join(ROOT, it["episode_id"])):
            return {"episode_id": it["episode_id"]}
        slug = slugify(body.get("slug") or it.get("title", ""))
        ep_id = new_episode(slug)
        write_json_atomic(os.path.join(ROOT, ep_id, "topic.json"), {
            "title": it.get("title", ""), "hook": it.get("hook", ""), "why": it.get("why", ""),
            "pillar": it.get("pillar"), "format": it.get("format"),
            "scores": it.get("scores"), "reach_detail": it.get("reach_detail"),
            "post_by": it.get("post_by"), "post_by_why": it.get("post_by_why"), "priority": it.get("priority"),
            "source_text": it.get("source_text"),
            "sources": it.get("sources", []), "picked_at": now_iso(), "shortlist_id": str(it.get("id"))})
        it["status"], it["episode_id"] = "picked", ep_id
        write_json_atomic(os.path.join(TOPICS, "shortlist.json"), data)
        return {"episode_id": ep_id}


def queue_topic(body):
    """Founder's priority queue for the daily runner: op add | remove | up | down (founder, 17 Nov 2026)."""
    op = body.get("op")
    with TOPICS_LOCK:
        data = load_shortlist()
        it = find_item(data, body.get("id"))
        q = sorted([x for x in data["items"] if isinstance(x, dict) and x.get("status") == "queued"], key=lambda x: x.get("queue_rank", 999))
        if op == "add":
            if it.get("status") not in ("new", "skipped", None, "queued"):
                raise ApiError(409, "only new topics can be queued")
            if it not in q:
                q.append(it)
            it["status"] = "queued"
        elif op == "remove":
            if it in q:
                q.remove(it)
            it["status"] = "new"
            it.pop("queue_rank", None)
        elif op in ("up", "down"):
            if it not in q:
                raise ApiError(409, "topic is not in the queue")
            i = q.index(it)
            j = i - 1 if op == "up" else i + 1
            if 0 <= j < len(q):
                q[i], q[j] = q[j], q[i]
        else:
            raise ApiError(400, "op must be add, remove, up or down")
        for k, x in enumerate(q, 1):
            x["queue_rank"] = k
        write_json_atomic(os.path.join(TOPICS, "shortlist.json"), data)
        return {"ok": True, "queue": [x.get("id") for x in q]}


def skip_topic_for_episode(ep_id):
    """When an episode is rejected, mark its shortlist topic skipped so the scout does not offer it again."""
    tj = read_json(os.path.join(ROOT, ep_id, "topic.json")) or {}
    sid = tj.get("shortlist_id")
    with TOPICS_LOCK:
        data = load_shortlist()
        for it in data["items"]:
            if isinstance(it, dict) and (str(it.get("id")) == str(sid) or it.get("episode_id") == ep_id):
                it["status"] = "skipped"
                write_json_atomic(os.path.join(TOPICS, "shortlist.json"), data)
                return


def skip_topic(body):
    with TOPICS_LOCK:
        data = load_shortlist()
        it = find_item(data, body.get("id"))
        it["status"] = "skipped"
        write_json_atomic(os.path.join(TOPICS, "shortlist.json"), data)
        return {"ok": True, "id": it.get("id")}


# ---------------------------------------------------------------- jobs
JOB_ACTIONS = {"scout_fetch", "build", "check", "snapshot", "render", "postkit", "cleanup",
               "storyboard", "frame_redo", "clips", "clip_redo", "voice", "publish", "metrics"}
JOB_ACTIONS |= {"produce", "import"}
UPLOAD_ACTIONS = {"import", "publish", "cleanup", "postkit"}      # the only jobs an uploaded video takes
GLOBAL_ACTIONS = {"scout_fetch", "metrics"}


class JobStopped(Exception):
    pass


class Jobs:
    def __init__(self):
        os.makedirs(JOBS_DIR, exist_ok=True)
        self.lock = threading.Lock()
        self.jobs = {}
        self.procs = {}           # job_id -> the program it is running now (for Stop)
        for p in glob.glob(os.path.join(JOBS_DIR, "*.json")):
            j = read_json(p)
            if not isinstance(j, dict) or "job_id" not in j:
                continue
            if j.get("state") == "running":  # server restarted mid-job
                j["state"], j["ended"] = "failed", j.get("ended") or now_iso()
                j["error"] = "server restarted while the job was running"
                write_json_atomic(p, j)
            self.jobs[j["job_id"]] = j

    def _save(self, j):
        write_json_atomic(os.path.join(JOBS_DIR, f"{j['job_id']}.json"), j)

    def list(self):
        with self.lock:
            js = sorted(self.jobs.values(), key=lambda j: j.get("started") or "", reverse=True)[:50]
            return [dict(j) for j in js]

    def get(self, job_id):
        with self.lock:
            j = self.jobs.get(job_id)
            j = dict(j) if j else None
        if not j:
            raise ApiError(404, f"no such job: {job_id}")
        log = read_text(os.path.join(JOBS_DIR, f"{job_id}.log")) or ""
        j["log_tail"] = "\n".join(log.splitlines()[-200:])
        return j

    def start(self, body):
        action = body.get("action")
        if action not in JOB_ACTIONS:
            raise ApiError(400, f"unknown action {action!r}; one of {sorted(JOB_ACTIONS)}")
        ep = body.get("episode")
        if action in GLOBAL_ACTIONS:
            ep = None
        else:
            ep_dir(ep)
            d = os.path.join(ROOT, ep)
            st0 = load_status(ep)
            if bool(st0.get("upload")) and action not in UPLOAD_ACTIONS:
                raise ApiError(400, "This video was made outside Reelsmith: there is no storyboard, voice or render to make for it.")
            if action == "import" and (not st0.get("upload") or st0.get("posted_at") or st0.get("final_video")):
                raise ApiError(400, "There is no uploaded video to prepare on this episode.")
            if action in ("frame_redo", "clip_redo") and not isinstance(body.get("scene"), int):
                raise ApiError(400, "scene (number) is required")
            if action == "clips" and (st0.get("script_review") or {}).get("state") != "approved":
                raise ApiError(400, "Approve the storyboard first (Review tab).")
            if action == "voice":
                if body.get("confirm") is not True:
                    raise ApiError(400, "voice spends ElevenLabs credits: confirm is required")
                if (st0.get("script_review") or {}).get("state") != "approved":
                    raise ApiError(400, "Approve the script/storyboard first.")
            if action == "publish":
                if (st0.get("video_review") or {}).get("state") != "approved":
                    raise ApiError(400, "Approve the video first (Review tab).")
                if st0.get("posted_at"):
                    raise ApiError(400, "Already posted.")
                if body.get("confirm") is not True:
                    raise ApiError(400, "publishing needs confirm")
                if body.get("trial") not in (None, "off", "manual", "auto"):
                    raise ApiError(400, "trial must be off, manual or auto")
            if action in ("build", "check", "snapshot", "render") and not is_purana(ep) and not os.path.isfile(os.path.join(d, "tools", "build.py")):
                raise ApiError(400, "This episode has no build script yet. Press 'Produce the video' (Build tab) so Claude records "
                                    "the voice and writes the build script first.")
            if action in ("check", "snapshot", "render") and not os.path.isfile(os.path.join(d, "index.html")):
                raise ApiError(400, "Nothing to check or render yet: run Build first.")
        key = ep or "global"
        with self.lock:
            for j in self.jobs.values():
                if j.get("state") == "running" and (j.get("episode") or "global") == key:
                    raise ApiError(409, f"job {j['job_id']} ({j['action']}) is already running for {key}")
            job_id = now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
            j = {"job_id": job_id, "action": action, "episode": ep, "state": "running",
                 "started": now_iso(), "ended": None, "outputs": [], "error": None}
            self.jobs[job_id] = j
            self._save(j)
        threading.Thread(target=self._run, args=(job_id, body), daemon=True).start()
        return {"job_id": job_id}

    def _finish(self, job_id, state, outputs=None, error=None):
        with self.lock:
            j = self.jobs[job_id]
            j["state"], j["ended"] = state, now_iso()
            if outputs is not None:
                j["outputs"] = outputs
            j["error"] = error
            self._save(j)

    def _run(self, job_id, body):
        j = self.jobs[job_id]
        action, ep = j["action"], j["episode"]
        log_path = os.path.join(JOBS_DIR, f"{job_id}.log")
        started_ts = datetime.now().timestamp()
        try:
            with open(log_path, "a", encoding="utf-8") as log:
                def run(cmd, cwd):
                    if self.jobs[job_id].get("stop"):
                        raise JobStopped()
                    log.write(f"$ (cd {os.path.relpath(cwd, ROOT) or '.'}) {' '.join(cmd)}\n")
                    log.flush()
                    # own process group, so Stop ends the tool and everything it started (owner, 10 Dec 2026)
                    kw = {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x00000200}
                    p = subprocess.Popen(cmd, cwd=cwd, env=ENV, stdout=log, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, **kw)
                    with self.lock:
                        self.procs[job_id] = p
                    p.wait()
                    with self.lock:
                        self.procs.pop(job_id, None)
                    log.write(f"[exit {p.returncode}]\n")
                    log.flush()
                    if self.jobs[job_id].get("stop"):
                        raise JobStopped()
                    if p.returncode != 0:
                        raise RuntimeError(f"{cmd[0]} exited with {p.returncode}")

                npx = shutil.which("npx", path=ENV["PATH"]) or "npx"
                ffmpeg = shutil.which("ffmpeg", path=ENV["PATH"]) or "ffmpeg"
                d = os.path.join(ROOT, ep) if ep else ROOT
                outputs = []
                if action == "scout_fetch":
                    run([PY, TOOL("scout.py")], ROOT)
                elif action == "build":
                    py = PY
                    if is_purana(ep) and not os.path.isfile(os.path.join(d, "tools", "build.py")):
                        run([py, TOOL("build_story.py"), ep], ROOT)
                    else:
                        run([py, "tools/build.py"], d)        # an old episode with its own build script
                elif action == "import":
                    # a video the owner made elsewhere: playable copy, frames, speech; then Claude writes the texts
                    up = load_status(ep).get("upload") or {}
                    run([PY, TOOL("video_import.py"), ep] + (["--listen"] if up.get("listen") else []), ROOT)
                    fv = (read_json(os.path.join(d, "upload", "info.json"), {}) or {}).get("final")
                    if not fv or not os.path.isfile(os.path.join(d, fv)):
                        raise RuntimeError("the uploaded video could not be prepared")
                    update_status(ep, lambda st: st.__setitem__("final_video", fv), event="upload:ready", note=fv)
                    outputs = [media_url(os.path.join(d, fv))]
                    if up.get("write") and not has_caption(ep):
                        write_upload_texts(ep)
                elif action == "produce":
                    # founder approved the storyboard: clips → voice → build → render, no further prompts (17 Nov 2026)
                    py = PY
                    run([py, TOOL("clips.py"), ep], ROOT)
                    run([py, TOOL("scene_sfx.py"), ep], ROOT)
                    vo, vt = os.path.join(d, "assets", "audio", "vo.mp3"), os.path.join(d, "vo.txt")
                    if not os.path.isfile(vo) or os.path.getmtime(vo) < os.path.getmtime(vt):
                        run([py, TOOL("voices.py"), "fill", ep], ROOT)   # stops here if a character has no voice
                        run([py, TOOL("vo_elevenlabs.py"), ep], ROOT)
                    run([py, TOOL("build_story.py"), ep], ROOT)
                    run([py, TOOL("fast_render.py"), ep], ROOT)
                    run([py, TOOL("check_sync.py"), ep], ROOT)   # sound and picture line up; fails the job if not
                    fv = load_status(ep).get("final_video")
                    outputs = [media_url(os.path.join(d, fv))] if fv else []
                    update_status(ep, lambda st: None, event="produce:done", note=fv or "")
                elif action in ("storyboard", "frame_redo", "clips", "clip_redo", "voice", "publish", "metrics"):
                    py = PY
                    note = str(body.get("note") or "")[:500]
                    if action == "storyboard":
                        run([py, TOOL("storyboard.py"), ep], ROOT)
                    elif action == "frame_redo":
                        run([py, TOOL("storyboard.py"), ep, "--scene", str(body["scene"])] + (["--note", note] if note else []), ROOT)
                    elif action == "clips":
                        run([py, TOOL("clips.py"), ep], ROOT)
                    elif action == "clip_redo":
                        run([py, TOOL("clips.py"), ep, "--scene", str(body["scene"])] + (["--note", note] if note else []), ROOT)
                    elif action == "voice":
                        tool = TOOL("vo_append.py") if os.path.isfile(os.path.join(d, "cta.txt")) else TOOL("vo_elevenlabs.py")
                        run([py, TOOL("voices.py"), "fill", ep], ROOT)   # every @NAME: has a voice before credits are spent
                        run([py, tool, ep], ROOT)
                        update_status(ep, lambda st: None, event="voice:generated", note="dashboard, founder confirmed")
                    elif action == "publish":
                        if body.get("trial") in ("off", "manual", "auto"):      # the owner's choice on the Publish tab
                            update_status(ep, lambda st: st.setdefault("publish", {}).__setitem__("trial", body["trial"]),
                                          event="publish:trial", note=body["trial"])
                        run([py, TOOL("ig_publish.py"), "--episode", ep, "--manual"], ROOT)
                        st1 = load_status(ep)
                        if not st1.get("posted_at"):
                            raise RuntimeError("publish did not complete; see the log")
                        outputs = [st1.get("ig_url")] if st1.get("ig_url") else []
                        tg_notify(ep, "published")
                    elif action == "metrics":
                        run([py, TOOL("ig_metrics.py")], ROOT)
                        with open(os.path.join(DATA, "metrics_last"), "w") as mf:
                            mf.write(now_iso())
                elif action == "check":
                    run([npx, "--yes", HF, "check"], d)
                elif action == "snapshot":
                    at = str(body.get("at") or DEFAULT_SNAP_AT)
                    if not re.fullmatch(r"[0-9.,\s]+", at):
                        raise RuntimeError(f"bad --at list: {at!r}")
                    run([npx, "--yes", HF, "snapshot", "--at", at.replace(" ", "")], d)
                    outputs = self._snapshot_outputs(log_path, d, started_ts)
                elif action == "render" and is_purana(ep):
                    # storybook: everything visual is already video, so overlay captions with ffmpeg (~1-2 min)
                    run([PY, TOOL("fast_render.py"), ep], ROOT)
                    run([PY, TOOL("check_sync.py"), ep], ROOT)   # sound and picture line up; fails the job if not
                    fv = load_status(ep).get("final_video")
                    outputs = [media_url(os.path.join(d, fv))] if fv else []
                elif action == "render":
                    n = self._next_version(ep)
                    raw, ig = f"{ep}-v{n}.mp4", f"{ep}-v{n}-ig.mp4"
                    run([npx, "--yes", HF, "render", "--output", raw], d)
                    run([ffmpeg, "-y", "-i", raw, "-c:v", "libx264", "-crf", "20", "-preset", "slow",
                         "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac",
                         "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", ig], d)

                    def setfinal(st):
                        st["final_video"] = ig
                        st["video_review"] = {"state": "pending", "note": "", "at": now_iso()}
                    update_status(ep, setfinal, event=f"render:{ig}")
                    outputs = [media_url(os.path.join(d, ig)), media_url(os.path.join(d, raw))]
                elif action == "cleanup":
                    r = subprocess.run([PY, TOOL("cleanup.py"), ep], cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=300)
                    with open(log_path, "a", encoding="utf-8") as log:
                        log.write(r.stdout + r.stderr)
                    try:
                        res = json.loads((r.stdout or r.stderr).strip().splitlines()[-1])
                    except (ValueError, IndexError):
                        res = {"ok": False, "error": (r.stderr or "cleanup failed")[-300:]}
                    if not res.get("ok"):
                        raise RuntimeError(res.get("error") or "cleanup failed")

                    def f(st, res=res):
                        st["cleanup"] = {"at": now_iso(), "freed_mb": res.get("freed_mb"), "files": res.get("files"), "deleted": bool(res.get("deleted")),
                                         "moved": [m["path"] for m in res.get("moved", [])]}
                    update_status(ep, f, event="cleanup", note=f"{res.get('freed_mb')} MB deleted")
                elif action == "postkit":
                    st = load_status(ep)
                    fv = body.get("final_video") or final_video_name(ep, st, episode_videos(ep))
                    if not fv or "/" in fv or not os.path.isfile(os.path.join(d, fv)):
                        raise RuntimeError(f"no final video to package ({fv!r})")
                    run([PY, TOOL("make_post_kit.py"), ep, fv], ROOT)
                    kit = os.path.join(ROOT, "ready-to-post", ep)
                    outputs = [media_url(os.path.join(kit, n)) for n in sorted(os.listdir(kit))
                               if not n.startswith(".")]
                    update_status(ep, lambda st: None, event=f"postkit:{fv}")
            self._finish(job_id, "done", outputs)
        except JobStopped:
            try:
                with open(log_path, "a", encoding="utf-8") as log:
                    log.write("\n[stopped by you]\n")
            except OSError:
                pass
            self._finish(job_id, "stopped", error="stopped by you")
        except Exception as e:
            try:
                with open(log_path, "a", encoding="utf-8") as log:
                    log.write(f"\n[failed] {e}\n")
            except OSError:
                pass
            self._finish(job_id, "failed", error=str(e))
            if action == "publish" and body.get("scheduled") and TG and TG.status()["paired"]:
                try:
                    TG.send(f"⚠️ The scheduled post of “{episode_title(ep)}” failed: {str(e)[:300]}\n\n"
                            "It was not posted. Open the dashboard's Publish tab to try again or choose a new time.")
                except Exception:
                    pass

    def stop(self, job_id):
        """The owner's Stop button: end a running job and every program it started. Paid renders already submitted
        are kept in tasks.json and collected, not paid again, when the job runs next time."""
        with self.lock:
            j = self.jobs.get(job_id)
            if not j or j.get("state") != "running":
                return False
            j["stop"] = True
            proc = self.procs.get(job_id)
        if proc:
            chat.kill_tree(proc.pid)
        return True

    @staticmethod
    def _next_version(ep):
        d = os.path.join(ROOT, ep)
        nums = [0]
        if os.path.exists(os.path.join(d, f"{ep}.mp4")) or os.path.exists(os.path.join(d, f"{ep}-ig.mp4")):
            nums.append(1)
        for p in glob.glob(os.path.join(d, f"{ep}-v*.mp4")):
            m = re.match(rf"^{re.escape(ep)}-v(\d+)(-ig)?\.mp4$", os.path.basename(p))
            if m:
                nums.append(int(m.group(1)))
        return max(nums) + 1

    @staticmethod
    def _snapshot_outputs(log_path, cwd, started_ts):
        found = []
        log = read_text(log_path) or ""
        for m in re.finditer(r"([^\s'\"`]+\.png)", log):
            p = m.group(1)
            p = p if os.path.isabs(p) else os.path.join(cwd, p)
            p = os.path.realpath(p)
            if os.path.isfile(p) and p not in found:
                found.append(p)
        if not found:  # fall back: PNGs written under the episode since the job started
            for p in glob.glob(os.path.join(cwd, "**", "*.png"), recursive=True):
                if "node_modules" in p:
                    continue
                if os.stat(p).st_mtime >= started_ts - 1:
                    found.append(os.path.realpath(p))
        urls = []
        for p in sorted(found):
            rel = os.path.relpath(p, ROOT)
            if not rel.startswith("..") and safe_path(rel):
                urls.append(media_url(p))
            else:  # e.g. inside .hyperframes/: copy to dashboard-data so it can be served
                dst_dir = os.path.join(DATA, "snapshots", os.path.basename(cwd))
                os.makedirs(dst_dir, exist_ok=True)
                dst = os.path.join(dst_dir, os.path.basename(p))
                shutil.copy2(p, dst)
                urls.append(media_url(dst))
        return urls


# ---------------------------------------------------------------- HTTP
PLACEHOLDER = b"""<!doctype html><meta charset="utf-8"><title>Reelsmith</title>
<body style="background:#0b1426;color:#eef1f6;font-family:system-ui;padding:2rem">
<h1>Reelsmith channel dashboard</h1><p>The server is running, but <code>dashboard/static/index.html</code> is missing.
Try <a style="color:#f2b53a" href="/api/episodes">/api/episodes</a>.</p></body>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "Reelsmith/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if os.environ.get("DASH_QUIET"):
            return
        sys.stderr.write("%s %s\n" % (now().strftime("%H:%M:%S"), fmt % args))

    # ---- responses
    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_bytes(self, body, ctype, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def error_json(self, code, msg):
        self.send_json({"error": msg}, code)

    def read_body(self, limit=2_000_000):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise ApiError(413, "body too large")
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ApiError(400, "body is not valid JSON")
        if not isinstance(data, dict):
            raise ApiError(400, "body must be a JSON object")
        return data

    # ---- dispatch
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        path = urlparse(self.path).path
        if lan.guard(self, method, path):             # other devices: pass code first (tools/lan.py)
            return
        try:
            if method == "GET" and path.startswith("/media/"):
                return self.serve_file(path[len("/media/"):], ROOT, listing=True)
            if method == "GET" and path.startswith("/lemo-poster/"):       # only a style's poster, nothing else from vendor/
                slug = path[len("/lemo-poster/"):].removesuffix(".jpg")
                if not re.fullmatch(r"[a-z0-9-]+", slug):
                    return self.send_json({"error": "not found"}, 404)
                return self.serve_file("poster.jpg", os.path.join(ENGINE, "vendor", "lemo-opuscar", "styles", slug))
            if method == "GET" and path.startswith("/engine/"):
                return self.serve_file(path[len("/engine/"):], os.path.join(ENGINE, "brand"))
            if method == "GET" and (path == "/" or path == "/index.html"):
                p = os.path.join(STATIC, "index.html")
                if not os.path.isfile(p):
                    return self.send_bytes(PLACEHOLDER, "text/html; charset=utf-8")
                return self.serve_file("index.html", STATIC)
            if method == "GET" and path.startswith("/static/"):
                return self.serve_file(path[len("/static/"):], STATIC)
            if path == "/api/upload/file" and method == "POST":            # the video itself: raw bytes, straight to disk
                return self.send_json(self.receive_video())
            if path.startswith("/api/"):
                big = path == "/api/faces/upload"          # a face sheet image comes as base64 in the JSON body
                body = self.read_body(15_000_000 if big else 2_000_000) if method == "POST" else None
                result = self.api(method, unquote(path[len("/api/"):]).strip("/").split("/"), body)
                code = 200
                if isinstance(result, tuple):
                    result, code = result
                return self.send_json(result, code)
            if path == "/favicon.ico":
                return self.error_json(404, "no favicon")
            self.error_json(404, f"not found: {path}")
        except ApiError as e:
            self.error_json(e.code, e.msg)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                self.error_json(500, f"{type(e).__name__}: {e}")
            except Exception:
                pass

    def receive_video(self):
        """Save an uploaded video under dashboard-data/uploads/ and check that it can be used. Returns its token, which
        POST /api/upload/create turns into an episode. A file nobody turned into an episode goes after a day."""
        import video_import
        self.close_connection = True                # a refused upload leaves unread bytes: never reuse this connection
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            raise ApiError(400, "no video was sent")
        if n > UPLOAD_MAX:
            raise ApiError(413, f"The video is over {UPLOAD_MAX // 1024 ** 3} GB. Export a smaller file (1080×1920, MP4).")
        os.makedirs(UPLOADS, exist_ok=True)
        for old in glob.glob(os.path.join(UPLOADS, "*.part")):
            if datetime.now().timestamp() - os.path.getmtime(old) > 86400:
                os.remove(old)
        if shutil.disk_usage(UPLOADS).free < 3 * n + 1024 ** 3:
            raise ApiError(507, "There is not enough free disk space on this computer for that video.")
        token = uuid.uuid4().hex
        path = os.path.join(UPLOADS, token + ".part")
        try:
            self.connection.settimeout(120)
            left = n
            with open(path, "wb") as f:
                while left:
                    chunk = self.rfile.read(min(1024 * 1024, left))
                    if not chunk:
                        raise ApiError(400, "The upload was cut off. Try again.")
                    f.write(chunk)
                    left -= len(chunk)
            info = video_import.probe(path)
        except Exception as e:
            if os.path.exists(path):
                os.remove(path)                    # a broken or unusable upload; the owner's own file is untouched
            if isinstance(e, ValueError):
                raise ApiError(400, str(e))
            if isinstance(e, TimeoutError):
                raise ApiError(408, "The upload stopped. Try again.")
            raise
        return {"token": token, "info": info, "warnings": video_import.warnings(info)}

    def api(self, method, parts, body):
        G, P = method == "GET", method == "POST"
        n = len(parts)
        if G and parts == ["episodes"]:
            return [episode_summary(e) for e in list_episode_ids()]
        if parts[0] == "faces":
            return self.faces_api(G, parts[1:], body)
        if parts[0] == "episode" and n >= 2:
            ep = parts[1]
            ep_dir(ep)
            if G and n == 2:
                return episode_detail(ep)
            if P and n == 3:
                return self.episode_post(ep, parts[2], body)
        if parts == ["settings"]:
            if G:
                return load_settings()
            if P and (body.get("runner") is not None or body.get("publish") is not None):
                return save_schedule(body)
            if P and "use_default_voice" in body:       # owner, 28 Dec 2026: off = never the channel default voice
                if not isinstance(body["use_default_voice"], bool):
                    raise ApiError(400, "use_default_voice must be true or false")
                data = read_json(os.path.join(ROOT, "settings.json"), {}) or {}
                data["use_default_voice"] = body["use_default_voice"]
                write_json_atomic(os.path.join(ROOT, "settings.json"), data)
                return load_settings()
            if P:
                vid = str(body.get("voice_id") or "").strip()
                key = "voice_en" if body.get("lang") == "en" else "voice"
                info = voice_info(vid)
                data = load_settings()
                data[key] = {"id": vid, "name": info.get("name"), "set_at": now_iso()}
                write_json_atomic(os.path.join(ROOT, "settings.json"), data)
                return data
        if parts[0] == "voice" and n == 2 and G:
            return voice_info(parts[1], fresh=True)
        if parts[0] == "voice" and n == 3 and parts[2] == "add" and P:
            res = voice_tool("add", parts[1])
            VOICE_CACHE.pop(parts[1], None)
            return res
        if parts == ["cast"] and G:                          # this channel's character voices
            return {"cast": read_json(cast_file(), {}) or {}, "language": channel_info().get("language_code")}
        if parts == ["voices", "find"] and P:               # free search of the ElevenLabs Voice Library
            args = ["find", "--n", "12"]
            for k in ("gender", "age", "lang", "words"):
                v = str(body.get(k) or "").strip()[:80]
                if v:
                    args += [f"--{k}", v]
            return {"voices": voice_cli(args)}
        if parts == ["cast"] and P:                          # owner adds or changes a role
            role = str(body.get("role") or "").strip().upper().replace(" ", "_")
            vid = str(body.get("voice_id") or "").strip()
            if not re.fullmatch(r"[A-Z0-9_]{2,30}", role) or not VOICE_ID_RE.match(vid):
                raise ApiError(400, "a role is letters, digits and _ (e.g. OLD_WOMAN), and a voice ID is letters and digits")
            return voice_cli(["cast", "set", role, vid, "--for", str(body.get("for") or "")[:120]])
        if parts == ["cast", "approve"] and P:               # the owner listened and approves (or withdraws) a role
            cast = read_json(cast_file(), {}) or {}
            role = str(body.get("role") or "").upper()
            if role not in cast:
                raise ApiError(404, "no such role")
            cast[role]["approved"] = bool(body.get("approved", True))
            write_json_atomic(cast_file(), cast)
            return {"ok": True}
        if parts == ["cast", "drop"] and P:                  # take a role out of the cast (the JSON entry only)
            cast = read_json(cast_file(), {}) or {}
            role = str(body.get("role") or "").upper()
            if cast.pop(role, None) is None:
                raise ApiError(404, "no such role")
            write_json_atomic(cast_file(), cast)
            return {"ok": True}
        if parts == ["setup"] and G:
            return setup_state()
        if parts == ["setup", "start"] and P:
            return setup_start()
        if parts == ["ping"] and G:
            return {"slug": os.path.basename(ROOT)}
        if parts == ["channel"] and G:
            c = channel_info()
            return {"slug": c["slug"], "name": c["name"], "handle": c.get("handle"), "language": c.get("language"),
                    "hub": os.environ.get("REELSMITH_HUB_URL"), "moda": moda_ready(), "setup": c.get("setup", "ready"),
                    "share": os.access(os.path.join(ENGINE, "tools", "bin", "share-sheet"), os.X_OK)}
        if parts == ["styles"] and G:
            return styles_payload()
        if parts == ["topics"] and G:
            return topics_payload()
        if parts == ["upload", "create"] and P:
            return create_upload(body)
        if parts == ["topics", "queue"] and P:
            return queue_topic(body)
        if parts == ["telegram", "status"] and G:
            return TG.status() if TG else {"configured": False, "paired": False}
        if parts == ["telegram", "unpair"] and P:
            TG.unpair()
            return TG.status()
        if parts == ["telegram", "resend"] and P:
            ep = body.get("episode")
            ep_dir(ep)
            w = derive(ep)["needs_what"]
            if w not in ("approve_storyboard", "review_video"):
                raise ApiError(409, "nothing to approve on this episode right now")
            tg_notify(ep, w)
            return {"ok": True}
        if parts == ["comments"] and G:
            return comments_status()
        if parts == ["comments"] and P:
            return save_comments(body)
        if parts == ["comments", "check"] and P:
            return comments_run(dry=bool(body.get("dry")), retry=True)   # Check now retries refused messages
        if parts == ["automation"] and G:
            return automation_status()
        if parts == ["automation"] and P:
            return save_automation(body)
        if parts == ["runner", "status"] and G:
            return runner_status()
        if parts == ["runner", "run"] and P:
            return {"started": runner_pick(force=True)}
        if parts == ["topics", "pick"] and P:
            return pick_topic(body)
        if parts == ["topics", "skip"] and P:
            return skip_topic(body)
        if parts == ["metrics", "last"] and G:
            mp = os.path.join(DATA, "metrics_last")
            jobs = [j for j in JOBS.list() if j.get("action") == "metrics" and j.get("state") == "done"]
            cands = [iso_from_ts(os.path.getmtime(mp))] if os.path.exists(mp) else []
            cands += [j["ended"] for j in jobs if j.get("ended")]
            return {"at": max(cands) if cands else None}
        if parts[0] == "jobs":
            if G and n == 1:
                return JOBS.list()
            if P and n == 1:
                return JOBS.start(body)
            if G and n == 2:
                return JOBS.get(parts[1])
            if P and n == 3 and parts[2] == "stop":
                j = JOBS.get(parts[1])
                if not JOBS.stop(parts[1]):
                    raise ApiError(409, "that job is not running")
                stopped_by_owner(j.get("episode"), f"job {j.get('action')}")
                return {"ok": True}
        if parts == ["stop-all"] and P:                    # every Claude run and job of this channel
            return stop_all()
        if parts[0] == "chat":
            if P and n == 1:
                return self.chat_post(body)
            if n >= 2:
                scope = parts[1]
                if not chat.ChatManager.valid_scope(scope):
                    raise ApiError(400, f"bad scope {scope!r}")
                if G and n == 2:
                    return CHAT.get(scope)
                if P and n == 3 and parts[2] == "stop":
                    if not CHAT.stop(scope):
                        raise ApiError(409, "Claude is not working in this chat")
                    stopped_by_owner(scope if scope != "global" else None, "chat")
                    return {"ok": True}
                if P and n == 3 and parts[2] == "reset":
                    if not CHAT.reset(scope):
                        raise ApiError(409, "chat is running; wait for it to finish")
                    return {"ok": True}
        raise ApiError(404 if G or P else 405, f"no route: {method} /api/{'/'.join(parts)}")

    # ---- face sets for the facecut style (tools/faces.py): the channel's, plus an episode's own
    def faces_api(self, G, rest, body):
        import faces
        def view(ep=None):
            out = []
            for name, info in faces.sets(ep).items():
                d = info["dir"]
                sheet = next((f for f in os.listdir(d) if f.startswith("sheet.")), None)
                out.append({"name": name, "scope": info["scope"], "added": info.get("added"),
                            "sheet": media_url(os.path.join(d, sheet)) if sheet else None,
                            "faces": [{"id": e, "url": media_url(os.path.join(d, e + ".png")), "off": e in info.get("off", [])}
                                      for e in info.get("expressions", [])]})
            return {"sets": out, "expressions": faces.STANDARD}
        def ep_arg(v):
            if not v:
                return None
            ep_dir(v)
            return v
        try:
            if G and len(rest) <= 1:
                return view(ep_arg(rest[0]) if rest else None)
            if G:
                raise ApiError(404, "not found")
            ep = ep_arg(body.get("ep") if body.get("scope", "episode" if body.get("ep") else "channel") == "episode" else None)
            if rest == ["upload"]:
                m = re.match(r"^data:image/(png|jpe?g|webp);base64,(.+)$", str(body.get("data") or ""), re.S)
                if not m:
                    raise ApiError(400, "send the sheet as a PNG, JPG or WebP image")
                raw = base64.b64decode(m.group(2))
                with tempfile.TemporaryDirectory() as td:
                    src = os.path.join(td, "sheet." + m.group(1).replace("jpeg", "jpg"))
                    with open(src, "wb") as f:
                        f.write(raw)
                    info = faces.add(src, str(body.get("name") or ""), ep)
                return {**view(ep), "added": info["name"], "count": len(info["expressions"])}
            name = str(body.get("name") or "").upper()
            if rest == ["toggle"]:
                faces.toggle(name, str(body.get("expr") or "").lower(), bool(body.get("on")), ep)
                return view(ep)
            if rest == ["remove"]:
                faces.remove(name, ep)
                return view(ep)
        except SystemExit as e:                      # faces.py reports a bad sheet or name this way
            raise ApiError(400, str(e))
        raise ApiError(404, "not found")

    def episode_post(self, ep, what, body):
        if what == "texts":                               # the owner's title, caption and first comment
            return save_texts(ep, body)
        if what == "write-texts":                         # Claude writes (or rewrites) the texts of an uploaded video
            return rewrite_upload_texts(ep, body)
        if what in ("style", "restyle", "voice", "speaker", "music") and load_status(ep).get("upload"):
            raise ApiError(400, "This video was made outside Reelsmith: only its texts can be changed here.")
        if what == "style":
            return set_style(ep, str(body.get("style") or ""))
        if what == "review":
            pub = body.get("publish")
            return review_episode(ep, body.get("gate"), body.get("state"), str(body.get("note") or ""),
                                  publish=(bool(pub) if pub is not None else None), trial=body.get("trial") or None,
                                  schedule_at=body.get("schedule_at") or None)
        if what == "schedule":                            # post an approved video at a time the owner picks; at=null cancels
            return set_schedule(ep, body.get("at") or None, trial=body.get("trial") or None)
        if what == "stop":                                # everything Claude and the jobs are doing on this episode
            return stop_episode(ep)
        if what == "auto-resume":                         # automation carries on with an episode it had stopped on
            return auto_resume(ep)
        if what == "restyle":                             # change the art style after the storyboard exists
            return restyle(ep, str(body.get("style") or ""))
        if what == "auto-reply":                          # the owner's keyword and private message for this reel
            return save_auto_reply(ep, body)
        if what == "music":                               # the owner picks this episode's background music
            name = str(body.get("name") or "")
            if not re.fullmatch(r"[a-z0-9-]+", name) or name not in [b["name"] for b in music_beds()]:
                raise ApiError(400, "unknown music")
            if load_status(ep).get("posted_at"):
                raise ApiError(400, "This episode is already posted.")
            r = subprocess.run([PY, TOOL("music.py"), "use", ep, name], cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=60)
            if r.returncode:
                raise ApiError(500, (r.stderr or r.stdout or "could not set the music")[-300:])
            update_status(ep, lambda st: None, event="music:set", note=name)
            return {"ok": True, "name": name}
        if what == "speaker":                             # which cast role (or voice id) reads a character's lines
            name = str(body.get("name") or "").strip().upper()
            val = str(body.get("role") or "").strip()
            cast = read_json(cast_file(), {}) or {}
            if not re.fullmatch(r"[A-Z0-9_ -]{1,30}", name) or (val and val.upper() not in cast and not VOICE_ID_RE.match(val)):
                raise ApiError(400, "choose a role from the cast")
            if load_status(ep).get("posted_at"):
                raise ApiError(400, "This episode is already posted.")
            f = os.path.join(ROOT, ep, "voices.json")
            m = read_json(f, {}) or {}
            m = {k.upper(): v for k, v in m.items() if k.upper() != name}
            if val:
                m[name] = val.upper() if val.upper() in cast else val
            write_json_atomic(f, m)
            update_status(ep, lambda st: None, event="speaker:set", note=f"{name} → {val or 'narrator'}")
            return {"ok": True}
        if what == "voice":
            vid = body.get("voice_id")
            if vid:
                info = voice_info(str(vid).strip())

                def f(st):
                    st["voice"] = {"id": str(vid).strip(), "name": info.get("name"), "set_at": now_iso()}
                return update_status(ep, f, event="voice:set", note=f"{info.get('name')} ({vid})")

            def f(st):
                st.pop("voice", None)
            return update_status(ep, f, event="voice:channel-default", note="")
        if what == "share":
            # Native macOS share menu at the mouse pointer (same as Finder's Share: LocalSend, AirDrop, Messages...).
            helper = os.path.join(ENGINE, "tools", "bin", "share-sheet")
            if not os.access(helper, os.X_OK):
                raise ApiError(409, "The share menu is a macOS extra (build it: swiftc -O tools/share_sheet.swift -o tools/bin/share-sheet). Use the files in ready-to-post/ instead.")
            d = os.path.join(ROOT, ep)
            st = load_status(ep)
            kit = os.path.join(ROOT, "ready-to-post", ep)
            files = []
            fv = final_video_name(ep, st, episode_videos(ep))
            if fv and os.path.isfile(os.path.join(d, fv)):
                files.append(os.path.join(d, fv))
            elif os.path.isfile(os.path.join(kit, "reel.mp4")):
                files.append(os.path.join(kit, "reel.mp4"))
            if not files:
                raise ApiError(409, "no video to share yet")
            if body.get("what", "kit") == "kit":
                for n in ("caption.txt", "first-comment.txt"):
                    for base in (d, kit):
                        if os.path.isfile(os.path.join(base, n)):
                            files.append(os.path.join(base, n))
                            break
            subprocess.Popen([helper, *files], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            update_status(ep, lambda s: None, event="share", note=", ".join(os.path.basename(f) for f in files))
            return {"ok": True, "files": [os.path.basename(f) for f in files]}
        if what == "restore":
            def f(st):
                rj = st.pop("rejected", None) or {}
                g = rj.get("gate")
                if g in ("script", "video"):
                    st[f"{g}_review"] = {"state": "pending", "note": "", "at": now_iso()}
            return update_status(ep, f, event="restored", note="")
        if what == "final":
            name = body.get("final_video")
            if not name or "/" in name or "\\" in name or name.startswith(".") or not name.endswith(".mp4") \
                    or not os.path.isfile(os.path.join(ROOT, ep, name)):
                raise ApiError(400, f"no such video in {ep}: {name!r}")

            def f(st):
                st["final_video"] = name
            return update_status(ep, f, event=f"final:{name}")
        if what == "posted":
            if "posted_at" in body and body["posted_at"] is None:
                def f(st):
                    st["posted_at"] = None
                return update_status(ep, f, event="posted:unmarked")
            posted_at = body.get("posted_at") or now_iso()
            d = parse_iso(posted_at)
            if not d:
                raise ApiError(400, f"bad posted_at: {posted_at!r}")
            posted_at = d.isoformat(timespec="seconds")
            ig_url = body.get("ig_url")

            def f(st):
                st["posted_at"] = posted_at
                if ig_url is not None:
                    st["ig_url"] = ig_url or None
            out = update_status(ep, f, event="posted", note=ig_url or "")
            try:  # once it is live, delete its videos, audio and pictures for good; the records stay
                JOBS.start({"action": "cleanup", "episode": ep})
            except ApiError:
                pass  # another job is running for this episode; the Post tab has a manual button
            return out
        if what == "metrics":
            label = str(body.get("label") or "").strip()
            if not label:
                raise ApiError(400, "label is required")
            snap = {"label": label, "at": now_iso()}
            for k in METRIC_FIELDS:
                v = body.get(k)
                if v in (None, ""):
                    snap[k] = None
                    continue
                try:
                    snap[k] = int(float(v))
                except (TypeError, ValueError):
                    raise ApiError(400, f"{k} must be a number")

            def f(st):
                st["metrics"] = [m for m in st["metrics"] if not (isinstance(m, dict) and m.get("label") == label)]
                st["metrics"].append(snap)
            return update_status(ep, f, event=f"metrics:{label}")
        raise ApiError(404, f"no route: POST /api/episode/{ep}/{what}")

    def chat_post(self, body):
        scope = body.get("scope") or "global"
        msg = str(body.get("message") or "").strip()
        if not chat.ChatManager.valid_scope(scope):
            raise ApiError(400, f"bad scope {scope!r}")
        if not msg:
            raise ApiError(400, "message is empty")
        if scope == "global":
            ctx = chat_ctx("scope: global")
        else:
            ep_dir(scope)
            ctx = chat_ctx(f"scope: {scope} · episode folder: {CH_REL}/{scope}/ · stage: {derive(scope)['stage']}" + upload_ctx(scope))
        if not CHAT.send(scope, msg, ctx):
            raise ApiError(409, "Claude is already working in this chat")
        return {"ok": True}

    # ---- files with Range support
    def serve_file(self, rel, base, listing=False):
        full = safe_path(rel, base)
        if not full or not os.path.exists(full):
            raise ApiError(404 if full else 403, "not found" if full else "forbidden path")
        if os.path.isdir(full):
            if not listing:
                raise ApiError(403, "directory")
            return self.serve_listing(full)
        ext = os.path.splitext(full)[1].lower()
        ctype = CTYPES.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        size = os.path.getsize(full)
        start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"^\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)", rng)
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
                else:  # suffix range: last N bytes
                    start, end = max(0, size - int(m.group(2))), size - 1
                if start >= size or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                code = 206
        length = end - start + 1 if size else 0
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Last-Modified", self.date_time_string(os.path.getmtime(full)))
        self.send_header("Cache-Control", "no-cache")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD" or not length:
            return
        with open(full, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(262144, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def serve_listing(self, full):
        rows = []
        for n in sorted(os.listdir(full)):
            if n.startswith(".") or n == "node_modules":
                continue
            p = os.path.join(full, n)
            slash = "/" if os.path.isdir(p) else ""
            rows.append(f'<li><a href="{media_url(p)}{slash}">{html.escape(n)}{slash}</a></li>')
        title = html.escape(os.path.relpath(full, ROOT))
        page = (f'<!doctype html><meta charset="utf-8"><title>{title}</title>'
                f'<body style="background:#0b1426;color:#eef1f6;font-family:system-ui;padding:1.5rem">'
                f'<h2>{title}/</h2><ul style="line-height:1.8">{"".join(rows)}</ul>'
                f'<style>a{{color:#f2b53a}}</style></body>').encode("utf-8")
        self.send_bytes(page, "text/html; charset=utf-8")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64  # the page loads many photos/videos at once


JOBS = None
CHAT = None


RUNNER_PROMPT = ("Daily runner: produce the storyboard for this picked topic. First read this channel's CHANNEL.md (in the "
    "channel folder): it sets the language, the format, the storytelling guide and reference script to follow, the length and "
    "the respect rules. Then follow CLAUDE.md for the engine flow. Research the topic (the named source + one more), write the "
    "narration exactly as CHANNEL.md says, natively in the channel's language, never translated; one vo.txt line per scene; "
    "a character's own line starts with @NAME: and voices.json maps every name to a fitting voice from this channel's cast "
    "(`python reel.py voices cast`; none fits: `voices find` with gender/age/words, any language, then `voices cast set`), "
    "and `python reel.py voices fill <episode id>` must give every name a voice. "
    "When this channel's settings.json has \"use_default_voice\": false, also choose the narrator for this story: an approved "
    "cast voice that suits it, else one from `voices find`, set with `python reel.py voices narrator <episode id> <ROLE or voice id>`. "
    "`python reel.py script_len <episode id>` must say OK. Write storyboard/scenes.json (n, vo, en, motion, prompt, and sfx: "
    "the real sounds each frame implies, see tools/scene_sfx.py) and storyboard/characters.txt, research/RESEARCH.md, SCRIPT.md, "
    "storyboard/music.json (the music bed: run `python reel.py music list` and write {\"bed\": \"<name>\"} if one of this "
    "channel's beds suits the story, else {\"query\": \"<English search words>\", \"mood\": \"<few words>\"} for a "
    "licensed recording that fits the theme; never another channel's music, never generated), "
    "caption.txt and first-comment.txt (sources; say the art is AI-made when it is; where CHANNEL.md puts sources in the caption, follow it), and auto-reply.json when CHANNEL.md "
    "has comment replies switched on (docs/PRODUCTION.md). Then run "
    "`python reel.py storyboard <episode id>` to make the frames. Standing authorisation: the owner started this flow by "
    "choosing the art style, so do not ask for confirmation for the frames; stop after the frames for the storyboard review.")


# ---------------------------------------------------------------- videos made outside Reelsmith (owner, 24 Dec 2026)
# Topics or Board → Upload a video. The file becomes an episode that skips every making step: job "import" prepares it
# (tools/video_import.py), Claude writes the texts, the owner checks them and approves, and from there it is an episode
# like any other (post now, schedule, daily job, the automation's approved queue, comment replies, stats).
UPLOADS = os.path.join(DATA, "uploads")
UPLOAD_MAX = 2 * 1024 ** 3
UPLOAD_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".ts"}
CAPTION_MAX, HASHTAGS_MAX = 2200, 30

UPLOAD_PROMPT = (
    "The owner uploaded a finished video that was made outside Reelsmith. Write its texts, nothing else: there is no "
    "research, script, storyboard, voice or render to make, and the video files must not be changed. First read this channel's "
    "CHANNEL.md (language, caption style, hashtags, posting and respect rules) and docs/PRODUCTION.md, Comment replies. Then find out "
    "what the video is: read upload/info.json, LOOK at every sheet it lists (frames left to right, top to bottom; `times` "
    "gives the second of each), read upload/transcript.txt if it exists (made by a machine: names can be wrong, check them "
    "against the text on screen), and topic.json, where `why` holds the owner's own notes, which win over what you guess. Write, "
    "in the episode folder:\n"
    "- topic.json: {title} and `hook` (one line). Keep the other keys.\n"
    "- caption.txt: as CHANNEL.md says, natively in the channel's language, at most 2,200 characters and 30 hashtags.\n"
    "- first-comment.txt: as CHANNEL.md says. List sources only for facts the video states and only ones you opened and that "
    "support them; never invent one. {ai}\n"
    "- auto-reply.json: only when CHANNEL.md has comment replies switched on, in the format of docs/PRODUCTION.md. Never invent a "
    "link or promise a resource that does not exist; if there is nothing to send, leave the file out.\n"
    "Say only what the video or the owner's notes show. If you cannot tell what the video is about, write no caption "
    "and ask the owner one clear question. Otherwise finish with two or three lines: what you wrote and what they should check. The "
    "owner reviews and approves; never approve or post.")
UPLOAD_CHANGES = ("This video was made outside Reelsmith and uploaded. Change only its texts (topic.json title, caption.txt, "
                  "first-comment.txt, auto-reply.json). If the note asks for a change to the video itself, say that it has to be edited "
                  "where it was made and uploaded again. Then stop for the review.")


def upload_ctx(ep):
    return " · uploaded video made outside Reelsmith: " + UPLOAD_CHANGES if load_status(ep).get("upload") else ""


def create_upload(body):
    """A received file (receive_video) → an episode, and the job that prepares it."""
    token = str(body.get("token") or "")
    src = os.path.join(UPLOADS, token + ".part")
    if not re.fullmatch(r"[0-9a-f]{32}", token) or not os.path.isfile(src):
        raise ApiError(404, "The uploaded file is gone. Choose the video again.")
    stem, ext = os.path.splitext(os.path.basename(str(body.get("name") or "").replace("\\", "/")))
    ext = ext.lower() if ext.lower() in UPLOAD_EXT else ".mp4"
    title = " ".join(str(body.get("title") or "").split())[:200]
    notes = str(body.get("notes") or "").strip()[:4000]
    shown = title or " ".join(re.sub(r"[_-]+", " ", stem).split())[:80] or "Uploaded video"
    up = {"at": now_iso(), "file": (stem + ext)[:200], "title_by_owner": bool(title), "write": bool(body.get("write", True)),
          "listen": bool(body.get("listen")), "ai_made": bool(body.get("ai_made"))}
    with TOPICS_LOCK:
        ep = new_episode(slugify(title or stem) if (title or stem) else "uploaded-video")
    d = os.path.join(ROOT, ep)
    os.makedirs(os.path.join(d, "upload"), exist_ok=True)
    os.replace(src, os.path.join(d, "upload", "original" + ext))
    write_json_atomic(os.path.join(d, "topic.json"), {"title": shown, "hook": "", "why": notes, "sources": [],
                                                      "picked_at": now_iso(), "origin": "upload"})
    update_status(ep, lambda st: st.__setitem__("upload", up), event="uploaded", note=up["file"])
    JOBS.start({"action": "import", "episode": ep})
    return {"episode_id": ep}


def write_upload_texts(ep, note=""):
    up = load_status(ep).get("upload") or {}
    msg = UPLOAD_PROMPT.format(
        title="keep the `title` as it is (the owner typed it)" if up.get("title_by_owner") else "`title` (short, in the channel's language)",
        ai="The owner says the video is AI-made: say so where CHANNEL.md puts it." if up.get("ai_made")
        else "The owner did not mark the video as AI-made: do not say that it is.")
    if note:
        msg += f"\n\nTexts may already exist: rewrite them. The owner asks: {note}"
    ctx = chat_ctx(f"uploaded video · episode folder: {CH_REL}/{ep}/ · stage: review")
    return CHAT.send(ep, msg, ctx, display="Write the texts for this uploaded video." + (f" {note}" if note else ""))


def rewrite_upload_texts(ep, body):
    st = load_status(ep)
    if not st.get("upload"):
        raise ApiError(400, "This is for uploaded videos. For this episode, ask Claude in the chat.")
    if st.get("posted_at"):
        raise ApiError(400, "This video is already posted.")
    if job_running(ep) or not episode_videos(ep):
        raise ApiError(409, "The video is not ready yet.")
    if (st.get("video_review") or {}).get("state") == "approved":
        raise ApiError(409, "This video is approved. Change the texts by hand, or ask Claude in the chat.")
    if not write_upload_texts(ep, str(body.get("note") or "").strip()[:1000] or ("Write new versions." if has_caption(ep) else "")):
        raise ApiError(409, "Claude is already working on this video.")
    return {"ok": True}


def save_texts(ep, body):
    """Title, caption and first comment as the owner typed them (Review and Publish tabs). Only the keys sent change."""
    if load_status(ep).get("posted_at"):
        raise ApiError(400, "This video is already posted: change its caption in the Instagram app.")
    if CHAT.is_running(ep) or job_running(ep):
        raise ApiError(409, "Something is still running on this video. Save when it is done.")
    d = os.path.join(ROOT, ep)
    title = " ".join(str(body["title"] or "").split())[:200] if "title" in body else None
    if title == "":
        raise ApiError(400, "The title is empty.")
    files = {}
    for key, name in (("caption", "caption.txt"), ("first_comment", "first-comment.txt")):
        if key in body:
            files[name] = str(body[key] or "").replace("\r\n", "\n").strip()
    if "caption.txt" in files:
        c = files["caption.txt"]
        if not c:
            raise ApiError(400, "The caption is empty.")
        if len(c) > CAPTION_MAX:
            raise ApiError(400, f"The caption is {len(c)} characters; Instagram allows {CAPTION_MAX:,}.")
        tags = len(re.findall(r"(?<![^\s#])#[^\s#]+", c))
        if tags > HASHTAGS_MAX:
            raise ApiError(400, f"The caption has {tags} hashtags; Instagram allows {HASHTAGS_MAX}.")
    if len(files.get("first-comment.txt", "")) > CAPTION_MAX:
        raise ApiError(400, f"The first comment is over {CAPTION_MAX:,} characters.")
    for name, text in files.items():
        tmp = os.path.join(d, name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text + "\n" if text else "")
        os.replace(tmp, os.path.join(d, name))
    if title:
        tp = os.path.join(d, "topic.json")
        tj = read_json(tp, {}) or {}
        tj["title"] = title
        write_json_atomic(tp, tj)

    def f(st):
        if title:
            st["title"] = title
            if st.get("upload"):
                st["upload"]["title_by_owner"] = True
        if st.get("upload") and "ai_made" in body:
            st["upload"]["ai_made"] = bool(body["ai_made"])
    update_status(ep, f, event="texts:saved", note="by you")
    return {"ok": True}


SETUP_PROMPT = (
    "You are setting up a new channel together with its owner, in this chat. First read CLAUDE.md, SETUP.md part 3, and this "
    "channel's CHANNEL.md and channel.json. What the owner typed in the form: name \"{name}\", Instagram handle \"{handle}\", "
    "language \"{language}\", what it is about: \"{niche}\".\n\n"
    "Your job in this conversation is to understand what they want from this channel and then write it down.\n"
    "1. Start with one friendly line that repeats what you know from the form, then ask your first questions. Ask at most "
    "three short questions in one message, in plain words, and give two or three example answers where that helps them "
    "decide. Then stop and wait.\n"
    "2. Over the conversation, find out: what they want to achieve with the channel (reach, teaching, keeping stories alive, "
    "a business, something else); who it is for; what kinds of videos they want to explore (types of story, length, tone, "
    "reels they like and why); where the stories come from; what must never be covered; how a story should sound; how "
    "often they want to post; any rules for pictures. Skip what the form or an earlier answer already settled. If an answer "
    "is vague, ask one follow-up. Do not ask about keys, tokens or voice ids here.\n"
    "3. When you have enough, reply with 'Here is what I understood', a short list in their own words, and ask whether it "
    "is right or what to change. Change it until they say it is right.\n"
    "4. Only after they confirm: fill every ASK in CHANNEL.md (keep its headings), replace its setup note with today's date, "
    "write the channel's own brand/STORYTELLING.md, and set \"setup\" to \"ready\" in "
    "channel.json. Then tell them it is saved, that every part of it can be changed later at any time by asking in this "
    "chat or editing CHANNEL.md, and what comes next: choose a voice (Voice and build tab), add keys (home page), and "
    "offer to find the first topics now.\n"
    "Keep every message short. Never open any .env file.")


def setup_state():
    c = channel_info()
    return {"setup": c.get("setup", "ready"), "started": bool(c.get("setup_chat")),
            "profile": read_text(os.path.join(ROOT, "CHANNEL.md")) or ""}


def setup_start():
    """Open the setup conversation once: Claude greets and asks its first questions in the channel chat."""
    c = channel_info()
    if c.get("setup", "ready") != "draft":
        return {"ok": True, "started": False, "why": "this channel is already set up"}
    if c.get("setup_chat"):
        return {"ok": True, "started": False, "why": "the setup chat is already open"}
    prompt = SETUP_PROMPT.format(name=c.get("name", ""), handle=c.get("handle") or "not given",
                                 language=c.get("language") or "not given", niche=c.get("niche") or "not given")
    if not CHAT.send("global", prompt, chat_ctx("scope: global · channel setup"), display="Help me set up this channel."):
        raise ApiError(409, "Claude is already working in this chat")
    try:
        with open(os.path.join(ROOT, "channel.json"), encoding="utf-8") as f:
            d = json.load(f)
        d["setup_chat"] = now_iso()
        write_json_atomic(os.path.join(ROOT, "channel.json"), d)
    except (OSError, ValueError):
        pass
    return {"ok": True, "started": True}


def review_episode(ep, gate, state, note="", publish=None, trial=None, schedule_at=None):
    """One place for review decisions: dashboard buttons and Telegram both call this.
    Video approval: publish=True posts it now (the owner pressed "Approve & post"), publish=False only approves
    ("Approve only"; the owner posts later from the Publish tab). publish=None (no explicit choice) falls back to
    runner.auto_publish. trial ("off", "manual", "auto") is the owner's normal/trial choice made with the button.
    schedule_at (ISO time): "Approve & schedule": approved now, posted by schedule_loop at that time."""
    if schedule_at is not None:
        if gate != "video" or state != "approved":
            raise ApiError(400, "only an approved video can be scheduled")
        schedule_at = schedule_time(schedule_at)
        publish = False
    if gate not in ("script", "video"):
        raise ApiError(400, "gate must be script or video")
    if state not in ("approved", "changes", "pending", "rejected"):
        raise ApiError(400, "state must be approved, changes or rejected")
    if gate == "video" and state == "approved" and load_status(ep).get("upload"):
        if job_running(ep) or CHAT.is_running(ep):
            raise ApiError(409, "This video is still being prepared, or Claude is still writing its texts. Approve it when that is done.")
        if not episode_videos(ep):
            raise ApiError(409, "The uploaded video is not ready yet.")
        if not has_caption(ep):
            raise ApiError(409, "This video has no caption yet. Write one, or let Claude write it, then approve.")
    if trial not in (None, "off", "manual", "auto"):
        raise ApiError(400, "trial must be off, manual or auto")
    if gate == "video" and state == "approved" and publish and load_status(ep).get("posted_at"):
        raise ApiError(409, "already posted")
    if gate == "video" and state == "approved" and trial:
        update_status(ep, lambda s_: s_.setdefault("publish", {}).__setitem__("trial", trial), event="publish:trial", note=trial)

    def f(st):
        st[f"{gate}_review"] = {"state": state, "note": note, "at": now_iso()}
        if state == "rejected":
            st["rejected"] = {"gate": gate, "note": note, "at": now_iso()}
        if state in ("changes", "pending"):
            st.setdefault("notified", {}).pop("approve_storyboard" if gate == "script" else "review_video", None)
    out = update_status(ep, f, event=f"{gate}_review:{state}", note=note)
    if state == "rejected":
        skip_topic_for_episode(ep)
    out = dict(out)
    if schedule_at:
        out = dict(set_schedule(ep, schedule_at, via="approval"), **{k: v for k, v in out.items() if k != "ok"})
    if state == "approved" and is_purana(ep):
        rc = (load_settings().get("runner") or {})
        if gate == "video" and publish is None:
            publish = rc.get("auto_publish", True) or bool(auto_on() and load_status(ep).get("auto"))
        try:
            if gate == "script" and rc.get("auto_produce", True):
                JOBS.start({"action": "produce", "episode": ep})
            elif gate == "video" and publish and not load_status(ep).get("posted_at"):
                JOBS.start({"action": "publish", "episode": ep, "confirm": True})
                out["publishing"] = True
        except ApiError as e:
            runner_log(f"{ep}: auto step after {gate} approval not started: {e}")
            if gate == "video":
                out["publish_error"] = str(e)
    return out


def tg_approve(ep, gate, trial=None, publish=True):
    """trial ("off", "manual", "auto"): the owner's choice of normal or trial reel, made on the Telegram button.
    publish=False: the "Approve only" button (the video waits on the Publish tab)."""
    x = derive(ep)
    st = x["status"]
    if st.get("posted_at"):
        raise RuntimeError("already posted")
    if (st.get(f"{gate}_review") or {}).get("state") == "approved":
        raise RuntimeError("already approved")
    if gate == "script" and not x["frames_done"]:
        raise RuntimeError("storyboard frames are not ready")
    if gate == "video" and not x["videos"]:
        raise RuntimeError("no video rendered yet")
    if gate == "video" and trial in ("off", "manual", "auto"):
        update_status(ep, lambda s_: s_.setdefault("publish", {}).__setitem__("trial", trial), event="publish:trial", note=f"{trial}, via Telegram")
    review_episode(ep, gate, "approved", "via Telegram", publish=(publish if gate == "video" else None))


SCHEDULE_LATE_HOURS = 6        # a scheduled post the dashboard missed by more than this (it was off) is not posted late


def schedule_time(at):
    """Check an ISO time for a scheduled post and return it in this computer's time zone."""
    d = parse_iso(at)
    if not d:
        raise ApiError(400, "Choose a date and time for the post.")
    if d < now() + timedelta(minutes=2):
        raise ApiError(400, "Choose a time at least a few minutes from now.")
    if d > now() + timedelta(days=60):
        raise ApiError(400, "Choose a time within the next 60 days.")
    return d.astimezone(IST).isoformat(timespec="seconds")


def set_schedule(ep, at, trial=None, via="dashboard"):
    """Owner's scheduled post (owner, 15 Dec 2026): an approved video posts at publish.scheduled_at (schedule_loop).
    at=None cancels. The daily posting job and the automation leave a scheduled video alone."""
    if trial not in (None, "off", "manual", "auto"):
        raise ApiError(400, "trial must be off, manual or auto")
    st = load_status(ep)
    if st.get("posted_at"):
        raise ApiError(409, "Already posted.")
    if at is None:
        if (st.get("publish") or {}).get("scheduled_at"):
            update_status(ep, lambda s_: s_.setdefault("publish", {}).pop("scheduled_at", None), event="publish:unscheduled", note=via)
            runner_log(f"{ep}: scheduled post cancelled ({via})")
        return {"ok": True, "scheduled_at": None}
    if (st.get("video_review") or {}).get("state") != "approved" or st.get("rejected"):
        raise ApiError(400, "Approve the video first (Review tab).")
    when = schedule_time(at)

    def f(s_):
        p = s_.setdefault("publish", {})
        p["scheduled_at"] = when
        p.pop("schedule_missed", None)
        if trial:
            p["trial"] = trial
    update_status(ep, f, event="publish:scheduled", note=when + (f", {trial}" if trial and trial != "off" else "") + f" ({via})")
    runner_log(f"{ep}: post scheduled for {when} ({via})")
    return {"ok": True, "scheduled_at": when}


def parse_when(text, base=None):
    """The owner's typed time on Telegram, in this computer's time zone: "18:30", "6:30 pm", "tomorrow 9am",
    "16 Dec 18:30", "Dec 16 6pm", "2026-12-16 18:30". A bare time already past today means tomorrow."""
    t = base or now()
    s = re.sub(r"\s+", " ", str(text).strip().lower().replace(",", " ")).strip()
    m = re.search(r"(?:\bat )?(\d{1,2})(?:[:.](\d{2}))? ?(am|pm)?$", s)
    if not m or (m.group(2) is None and m.group(3) is None):
        return None
    hh, mm, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap:
        if not 1 <= hh <= 12:
            return None
        hh = hh % 12 + (12 if ap == "pm" else 0)
    if hh > 23 or mm > 59:
        return None
    day_s = s[:m.start()].strip()
    months = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    today = t.date()
    if day_s in ("", "today"):
        day, roll = today, day_s == ""
    elif day_s in ("tomorrow", "tmrw", "tom"):
        day, roll = today + timedelta(days=1), False
    else:
        roll = False
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day_s):
                day = datetime.strptime(day_s, "%Y-%m-%d").date()
            else:
                a = re.fullmatch(r"(\d{1,2}) ([a-z]{3})[a-z]*", day_s) or None
                b = re.fullmatch(r"([a-z]{3})[a-z]* (\d{1,2})", day_s) or None
                c = re.fullmatch(r"(\d{1,2})/(\d{1,2})", day_s) or None
                if a and a.group(2) in months:
                    dd, mo = int(a.group(1)), months.index(a.group(2)) + 1
                elif b and b.group(1) in months:
                    dd, mo = int(b.group(2)), months.index(b.group(1)) + 1
                elif c:
                    dd, mo = int(c.group(1)), int(c.group(2))
                else:
                    return None
                day = today.replace(month=mo, day=dd)
                if day < today:
                    day = day.replace(year=today.year + 1)
        except ValueError:
            return None
    d = datetime(day.year, day.month, day.day, hh, mm, tzinfo=IST)
    if roll and d <= t:
        d += timedelta(days=1)
    return d


def tg_schedule(ep, text):
    """Telegram "Approve & schedule": the owner replied with a time. Returns a line for the reply."""
    d = parse_when(text)
    if not d:
        raise RuntimeError("I could not read that time. Try “18:30”, “tomorrow 9am” or “16 Dec 18:30”.")
    st = load_status(ep)
    if st.get("posted_at"):
        raise RuntimeError("already posted")
    try:
        if (st.get("video_review") or {}).get("state") == "approved":
            set_schedule(ep, d.isoformat(), via="Telegram")
        else:
            if not derive(ep)["videos"]:
                raise RuntimeError("no video rendered yet")
            review_episode(ep, "video", "approved", "via Telegram", schedule_at=d.isoformat())
    except ApiError as e:
        raise RuntimeError(e.args[0] if e.args else str(e))
    tr = (load_status(ep).get("publish") or {}).get("trial") or (load_settings().get("publish") or {}).get("trial") or "off"
    kind = {"off": "normal reel", "manual": "trial reel (you share it later)", "auto": "trial reel (auto-share)"}[tr if tr in ("off", "manual", "auto") else "off"]
    return f"{d.strftime('%a %d %b, %H:%M')} {d.strftime('%Z') or ''}".strip() + f", as a {kind}"


_sched_waits = {}


def schedule_tick():
    """Post every approved video whose scheduled time has come (checked each minute by schedule_loop)."""
    t = now()
    for ep in list_episode_ids():
        st = load_status(ep)
        at = parse_iso((st.get("publish") or {}).get("scheduled_at") or "")
        if not at or at > t:
            continue
        if st.get("posted_at") or st.get("rejected") or st.get("archived") or (st.get("video_review") or {}).get("state") != "approved":
            update_status(ep, lambda s_: s_.setdefault("publish", {}).pop("scheduled_at", None), event="publish:unscheduled",
                          note="no longer an approved, unposted video")
            continue
        if t - at > timedelta(hours=SCHEDULE_LATE_HOURS):
            def miss(s_, at=at):
                p = s_.setdefault("publish", {})
                p.pop("scheduled_at", None)
                p["schedule_missed"] = at.isoformat(timespec="seconds")
            update_status(ep, miss, event="publish:schedule_missed", note=at.isoformat(timespec="seconds"))
            runner_log(f"{ep}: scheduled post at {at.isoformat(timespec='minutes')} missed (dashboard was not running); not posted")
            if TG and TG.status()["paired"]:
                TG.send(f"⏰ “{episode_title(ep, st)}” was scheduled for {at.strftime('%d %b %H:%M')}, but the dashboard was not running "
                        "then. It was not posted. Choose a new time on the dashboard's Publish tab.")
            continue
        try:
            JOBS.start({"action": "publish", "episode": ep, "confirm": True, "scheduled": True})
        except ApiError as e:                         # another job is running on this episode: try again next minute
            if _sched_waits.get(ep) != str(e):
                _sched_waits[ep] = str(e)
                runner_log(f"{ep}: scheduled post waits: {e}")
            continue
        _sched_waits.pop(ep, None)
        update_status(ep, lambda s_: s_.setdefault("publish", {}).pop("scheduled_at", None), event="publish:scheduled_start",
                      note=at.isoformat(timespec="seconds"))
        runner_log(f"{ep}: scheduled post started")


def schedule_loop():
    import time
    time.sleep(20)
    while True:
        try:
            schedule_tick()
        except Exception as e:  # never kill the dashboard over this
            print(f"schedule_loop: {e}", file=sys.stderr)
        time.sleep(60)


def tg_changes(ep, gate, note):
    review_episode(ep, gate, "changes", note)
    what = "storyboard" if gate == "script" else "video"
    if gate == "script":
        ask = (f"Changes requested on storyboard (owner, via Telegram): {note}\n\nRevise per CLAUDE.md and this channel's "
               "CHANNEL.md: update vo.txt / scenes.json / SCRIPT.md as needed and redo only the affected frames "
               "with python reel.py storyboard <episode> --scene N --note \"...\". Then stop for the storyboard review.")
    else:
        ask = (f"Changes requested on video (owner, via Telegram): {note}\n\nFix it within the story flow (redo clips with "
               "`python reel.py clips <episode id> --scene N --note ...`, adjust sounds in scenes.json + scene_sfx, re-voice only if "
               "the script changed, then build_story, fast_render and check_sync, which must say PASS). The owner pre-approved the credits for this episode. "
               "Stop when the new render is ready for review.")
    if load_status(ep).get("upload"):
        ask = f"Changes requested on video (owner, via Telegram): {note}\n\n{UPLOAD_CHANGES}"
    ctx = chat_ctx(f"Telegram change request · episode folder: {CH_REL}/{ep}/ · stage: {derive(ep)['stage']}" + upload_ctx(ep))
    if not CHAT.send(ep, ask, ctx):
        raise RuntimeError("Claude is busy on this episode; try again in a few minutes")
    runner_log(f"{ep}: {what} changes via Telegram: {note[:80]}")


def tg_waiting():
    return [f"{derive(e)['title']} ({derive(e)['needs_what']})" for e in list_episode_ids() if derive(e)["needs_you"]]


TG = None


def tg_notify(ep, what):
    """Send the right Telegram message in a background thread (video previews take a minute)."""
    if not TG or not TG.status()["paired"]:
        return

    def go():
        try:
            if what == "choose_style":
                TG.send(f"🎨 New topic: {episode_title(ep)}\n\nChoose the art style in the dashboard to start the storyboard.")
            elif what == "approve_storyboard":
                TG.storyboard_ready(ep)
            elif what == "review_video":
                fv = derive(ep)["final_video_name"]
                if fv:
                    TG.video_ready(ep, os.path.join(ROOT, ep, fv))
            elif what == "upload_texts":
                TG.send(f"✍️ “{episode_title(ep)}” is uploaded but has no caption yet. Open it in the dashboard: write one, or let Claude write it.")
            elif what == "published":
                st = load_status(ep)
                tr = {"manual": "\n\n🧪 Trial reel: only people who do not follow you see it. To share it with everyone, open it in the Instagram app.",
                      "auto": "\n\n🧪 Trial reel: Instagram shares it with everyone if it does well."}.get(st.get("trial"), "")
                TG.send(f"✅ Posted: {episode_title(ep, st)}\n{st.get('ig_url') or ''}{tr}\n\n"
                        + ("Pin the first comment in the app if you added one." if st.get("upload") and not (st["upload"].get("ai_made"))
                           else "Pin the sources comment and switch on the AI label in the app."))
        except Exception as e:
            runner_log(f"{ep}: telegram {what} failed: {e}")
    threading.Thread(target=go, daemon=True).start()


def runner_log(msg):
    try:
        with open(os.path.join(DATA, "runner.log"), "a", encoding="utf-8") as f:
            f.write(f"{now_iso()} {msg}\n")
    except OSError:
        pass


def runner_queue():
    data = load_shortlist()
    return sorted([x for x in data["items"] if isinstance(x, dict) and x.get("status") == "queued"], key=lambda x: x.get("queue_rank", 999))


def runner_status():
    rc = load_settings().get("runner") or {}
    mark = os.path.join(DATA, "runner_last")
    return {"enabled": rc.get("enabled", False), "time": rc.get("time", "07:00"), "max_open": rc.get("max_open", 2),
            "style": rc.get("style", "ask"),
            "last_run": open(mark).read().strip() if os.path.exists(mark) else None,
            "queue": [{"id": x.get("id"), "title": x.get("title"), "rank": x.get("queue_rank"), "post_by": x.get("post_by")} for x in runner_queue()]}


def runner_pick(force=False):
    """Take the top queued topic: create the episode and ask Claude (episode chat) for research + script + storyboard."""
    rc = load_settings().get("runner") or {}
    open_eps = [e for e in list_episode_ids() if is_purana(e) and derive(e)["stage"] in ("topic", "research", "script", "storyboard")]
    if not force and len(open_eps) >= int(rc.get("max_open", 2)):
        runner_log(f"skip: {len(open_eps)} storyboards still open ({', '.join(open_eps)})")
        return None
    q = runner_queue()
    if not q:
        runner_log("skip: queue is empty (order topics on the Topics page)")
        return None
    ep = pick_topic({"id": q[0]["id"]})["episode_id"]
    with TOPICS_LOCK:
        data = load_shortlist()
        for x in data["items"]:
            if isinstance(x, dict) and x.get("status") == "queued":
                x["queue_rank"] = max(1, x.get("queue_rank", 1) - 1)
        write_json_atomic(os.path.join(TOPICS, "shortlist.json"), data)
    style = rc.get("style", "ask")
    if style not in STYLE_MODES:                     # "ask": share the topic and wait for the founder's choice
        def f(st):
            st["await_style"] = now_iso()
        update_status(ep, f, event="runner:await_style", note=q[0].get("title", ""))
        runner_log(f"{ep}: picked '{q[0].get('title')}', waiting for the art style")
        return ep
    set_style(ep, style)
    return ep


TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
STYLE_LOCK = threading.Lock()


def start_storyboard(ep, style):
    ctx = chat_ctx(f"daily runner · episode folder: {CH_REL}/{ep}/ · stage: topic · art style: {style}")
    if not CHAT.send(ep, RUNNER_PROMPT + style_brief(style), ctx):
        runner_log(f"{ep}: chat busy, storyboard not started")
        return False
    runner_log(f"{ep}: art style {style}, storyboard started")
    return True


def set_style(ep, style):
    """Founder's art style for an episode (dashboard picker, or settings.runner.style). Saved in storyboard/style.txt.
    Free to change until a frame exists; after that only between styles that share the same frames (flat <-> flat-coded).
    If the runner was waiting for this choice, the storyboard starts now."""
    if style not in STYLE_MODES:
        raise ApiError(400, f"unknown style {style!r}")
    if (STYLE_MODES[style]["frames"] == "moda" or STYLE_MODES[style]["clips"] == "ai") and not moda_ready(wait=True):
        raise ApiError(409, "This style needs Moda (image frames or AI clips). Install the Moda CLI and log in, or pick a code-only style.")
    if STYLE_MODES[style]["frames"] == "blender" and not style_usable(style):
        raise ApiError(409, "This style needs Blender on this computer. The home page check list has the steps.")
    with STYLE_LOCK:
        x = derive(ep)
        old = x["style"] or STYLE_DEFAULT
        sb = os.path.join(ROOT, ep, "storyboard")
        has_frames = any(os.path.isfile(os.path.join(sb, s.get("image") or "-")) for s in story_scenes(ep))
        same_frames = {old, style} <= {"flat", "flat-coded"}
        if has_frames and style != old and not same_frames:
            raise ApiError(409, "This episode already has frames in another style. Only flat and flat-coded can be swapped now.")
        if x["clips_done"] and style != old:
            raise ApiError(409, "The clips are already made; the style cannot change now.")
        os.makedirs(sb, exist_ok=True)
        with open(os.path.join(sb, "style.txt"), "w", encoding="utf-8") as f:
            f.write(style + "\n")
        waiting = bool(x["status"].get("await_style"))

        def f(st):
            st.pop("await_style", None)
            st.setdefault("notified", {}).pop("choose_style", None)
        update_status(ep, f, event="style:set", note=style)
    started = start_storyboard(ep, style) if waiting else False
    return {"ok": True, "style": style, "started": started}


RESTYLE_PROMPT = (
    "The owner changed this episode's art style from {old} to {new} (they did not like the storyboard's look). The story, "
    "research, narration (vo.txt, SCRIPT.md), caption, sources and any recorded voice stay exactly as they are: do not "
    "rewrite them. Redraw only the picture side in the new style: read this channel's CHANNEL.md and brand/picture.json "
    "rules, then for every scene in storyboard/scenes.json rewrite `prompt` and `motion` for the new style (keep n, vo, en, "
    "sfx, seconds), redo the cast (storyboard/characters.txt for image styles, or the drawing code / film page the new style "
    "needs; the old frames, code and film page were moved to the channel's .trash/), and run "
    "`python reel.py storyboard <episode id>`. Look at every frame and fix what is wrong. Standing authorisation: the owner "
    "chose the new style for this episode, so do not ask for confirmation for its frames. {stop}")


def restyle(ep, style):
    """Owner, 10 Dec 2026: change the art style after the storyboard exists (also brings back a rejected episode).
    Keeps the story, narration, caption, sources and recorded voice; moves the old frames, drawing code, film page, clips
    and renders to the channel's .trash/ (never deleted); Claude redraws the storyboard in the new style."""
    if style not in STYLE_MODES:
        raise ApiError(400, f"unknown style {style!r}")
    if STYLE_MODES[style]["frames"] == "blender" and not style_usable(style):
        raise ApiError(409, "This style needs Blender on this computer. The home page check list has the steps.")
    if not style_usable(style):
        raise ApiError(409, "This style needs Moda (image frames or AI clips). Install the Moda CLI and log in, or pick a code-only style.")
    x = derive(ep)
    st = x["status"]
    if st.get("posted_at"):
        raise ApiError(409, "This episode is already posted; its style cannot change.")
    if CHAT.is_running(ep) or job_running(ep):
        raise ApiError(409, "Claude or a job is still working on this episode. Wait until it finishes, then change the style.")
    old = x["style"] or STYLE_DEFAULT
    if style == old and not st.get("rejected"):
        raise ApiError(400, "That is already this episode's style. To change the frames themselves, use Changes on the storyboard.")
    d = os.path.join(ROOT, ep)
    sb = os.path.join(d, "storyboard")
    moved = []

    def bin_(path, label):
        if os.path.lexists(path):
            if _paths.trash(path, f"{ep}-{label}"):
                moved.append(os.path.relpath(path, ROOT))
    with STYLE_LOCK:
        if os.path.isdir(sb):
            for n in os.listdir(sb):
                full = os.path.join(sb, n)
                if n in ("scenes.json", "style.txt", "characters.txt"):
                    continue                                  # the story's scene list and the cast description
                bin_(full, "old-style")
        bin_(os.path.join(d, "assets", "clips"), "old-style")
        bin_(os.path.join(d, "assets", "bg.mp4"), "old-style")
        for n in os.listdir(d):
            if re.match(rf"^{re.escape(ep)}-v\d+.*\.mp4$", n):
                bin_(os.path.join(d, n), "old-style")
        sp = os.path.join(sb, "scenes.json")
        scenes = read_json(sp, None)
        lst = scenes if isinstance(scenes, list) else (scenes or {}).get("scenes") if isinstance(scenes, dict) else None
        if isinstance(lst, list):
            for sc in lst:
                if isinstance(sc, dict):
                    sc.pop("image", None)
                    sc.pop("clip", None)
            write_json_atomic(sp, scenes)
        os.makedirs(sb, exist_ok=True)
        with open(os.path.join(sb, "style.txt"), "w", encoding="utf-8") as f:
            f.write(style + "\n")
        was_rejected = bool(st.get("rejected"))

        def f(s_):
            s_.pop("rejected", None)
            s_.pop("await_style", None)
            s_["script_review"] = {"state": "pending", "note": f"style changed: {old} → {style}", "at": now_iso()}
            s_["video_review"] = {"state": "pending", "note": "", "at": None}
            s_["final_video"] = None
            s_.setdefault("notified", {}).pop("approve_storyboard", None)
            s_["notified"].pop("review_video", None)
            if s_.get("auto"):
                s_["auto"].update(style=style, sb_tries=1, produce_tries=0, failed=None)
        update_status(ep, f, event="style:changed", note=f"{old} → {style}" + (" (brought back from rejected)" if was_rejected else ""))
    if was_rejected:                                     # the topic counts as made again, not skipped
        tj = read_json(os.path.join(d, "topic.json")) or {}
        with TOPICS_LOCK:
            data = load_shortlist()
            for it in data["items"]:
                if isinstance(it, dict) and (str(it.get("id")) == str(tj.get("shortlist_id")) or it.get("episode_id") == ep) \
                        and it.get("status") == "skipped":
                    it["status"], it["episode_id"] = "picked", ep
            write_json_atomic(os.path.join(TOPICS, "shortlist.json"), data)
    auto = bool(st.get("auto")) and auto_on()
    stop = ("FULL AUTOMATION is on: nobody reviews this storyboard, so check your own work and finish with it complete."
            if auto else "Then stop for the owner's storyboard review.")
    ctx = chat_ctx(f"style change · episode folder: {CH_REL}/{ep}/ · stage: storyboard · art style: {style}")
    msg = RESTYLE_PROMPT.format(old=old, new=style, stop=stop)
    if style == old:
        msg = msg.replace(f"changed this episode's art style from {old} to {style} (they did not like the storyboard's look)",
                          f"brought this rejected episode back to be redrawn from scratch in the same style, {style}")
    started = CHAT.send(ep, msg + style_brief(style), ctx,
                        display=f"Change the art style to {style}.")
    runner_log(f"{ep}: style {old} → {style}, {len(moved)} old file(s) to .trash/, redraw " + ("started" if started else "NOT started (chat busy)"))
    return {"ok": True, "style": style, "old": old, "moved": moved, "started": started, "restored": was_rejected}


def stopped_by_owner(ep, what):
    """After a Stop: an automated episode is paused, so the automation does not start the same work again."""
    runner_log(f"{ep or 'channel'}: {what} stopped by the owner")
    if ep and EP_RE.match(ep) and (load_status(ep).get("auto")):
        def f(st):
            st["auto"]["failed"] = {"at": now_iso(), "why": "stopped by you (press Resume to let the automation carry on)"}
        update_status(ep, f, event="automation:stopped", note=what)


def stop_episode(ep):
    out = {"chat": CHAT.stop(ep), "jobs": []}
    for j in JOBS.list():
        if j.get("state") == "running" and j.get("episode") == ep and JOBS.stop(j["job_id"]):
            out["jobs"].append(j["action"])
    if not out["chat"] and not out["jobs"]:
        raise ApiError(409, "Nothing is running on this episode")
    stopped_by_owner(ep, ", ".join((["chat"] if out["chat"] else []) + out["jobs"]))
    return out


def stop_all():
    out = {"chats": [], "jobs": []}
    with CHAT.lock:
        scopes = list(CHAT.running)
    for sc in scopes:
        if CHAT.stop(sc):
            out["chats"].append(sc)
            stopped_by_owner(sc if sc != "global" else None, "chat")
    for j in JOBS.list():
        if j.get("state") == "running" and JOBS.stop(j["job_id"]):
            out["jobs"].append(j["action"] + (f" ({j['episode']})" if j.get("episode") else ""))
            stopped_by_owner(j.get("episode"), f"job {j['action']}")
    return out


def auto_resume(ep):
    st = load_status(ep)
    if not st.get("auto"):
        raise ApiError(400, "This episode was not made by the automation")

    def f(s_):
        s_["auto"].update(failed=None, sb_tries=min(1, s_["auto"].get("sb_tries", 0)), produce_tries=0)
    update_status(ep, f, event="automation:resumed")
    return {"ok": True}


def save_schedule(body):
    """Dashboard Settings: daily runner (time, on/off, art style, open limit) and daily Instagram job (time, on/off)."""
    data = load_settings()
    for key, allowed in (("runner", ("time", "enabled", "style", "max_open")), ("publish", ("time", "enabled", "trial"))):
        new = body.get(key)
        if new is None:
            continue
        if not isinstance(new, dict):
            raise ApiError(400, f"{key} must be an object")
        cur = data.setdefault(key, {})
        for k in allowed:
            if k not in new:
                continue
            v = new[k]
            if k == "time" and not (isinstance(v, str) and TIME_RE.match(v)):
                raise ApiError(400, "time must be HH:MM (24 h)")
            if k == "enabled":
                v = bool(v)
            if k == "style" and v != "ask" and v not in STYLE_MODES:
                raise ApiError(400, f"unknown style {v!r}")
            if k == "max_open":
                v = max(1, min(5, int(v)))
            if k == "trial" and v not in ("off", "manual", "auto"):
                raise ApiError(400, "trial must be off, manual or auto")
            cur[k] = v
        cur["set_at"] = now_iso()
    write_json_atomic(os.path.join(ROOT, "settings.json"), data)
    return data


# ---------- Full automation (owner, 8 Dec 2026; schedule maths in dashboard/automation.py) ----------
# The only human step is the topic queue. Three makes a day at fixed times, each in a random style from the
# channel's pool, no storyboard or video approval; one post a day at a random time between 9:00 and 21:00 with a
# Telegram reminder 5 h before it (approve / changes / decline; no answer = posted as a normal reel). While it is on,
# this channel's daily runner and daily posting job stay idle. Turning it on is the owner's standing authorisation to
# spend the production credits of every episode it makes.
AUTO_LOCK = threading.Lock()
AUTO_STATE = os.path.join(DATA, "automation.json")

AUTO_PROMPT = RUNNER_PROMPT.replace(
    "Standing authorisation: the owner started this flow by choosing the art style, so do not ask for confirmation for "
    "the frames; stop after the frames for the storyboard review.",
    "FULL AUTOMATION is on for this channel (the owner's choice): nobody reviews this storyboard or the video; when your "
    "frames exist the episode goes straight to production and then to the posting queue. So you are the review: check the "
    "script against CHANNEL.md (facts sourced, respect rules, length OK), LOOK at every frame or still and redo any that is "
    "wrong, unclear, off-model or breaks a picture rule, before you finish. Standing authorisation: do not ask for "
    "confirmation for the frames, and do not wait for a review. Finish with the storyboard complete.")
AUTO_CONTINUE = ("Full automation: the storyboard of this episode is not complete yet (SCRIPT.md, vo.txt, storyboard/scenes.json "
                 "and every frame must exist, and `python reel.py script_len <episode id>` must say OK). Read what is there, "
                 "finish the missing parts the same way, run `python reel.py storyboard <episode id>`, look at every frame, "
                 "and stop when it is complete. Do not ask for confirmation; nobody reviews it.")


def auto_cfg():
    return automation.config(load_settings())


def auto_on():
    return bool(auto_cfg()["enabled"])


def auto_load():
    return read_json(AUTO_STATE, {}) or {}


def auto_save(s):
    write_json_atomic(AUTO_STATE, s)


def auto_log(msg):
    runner_log("automation: " + msg)


def job_running(ep):
    return any(j.get("state") == "running" and j.get("episode") == ep for j in JOBS.list()) if JOBS else False


def style_usable(sid):
    m = STYLE_MODES.get(sid)
    if not m:
        return False
    if m.get("kit") == "facecut":               # needs the film library and the channel's own face set
        try:
            import faces
            import lemo
            return lemo.ready() and bool(faces.sets())
        except (SystemExit, ImportError):
            return False
    if m["frames"] == "blender":
        import blender
        return blender.ready()
    return not (m["frames"] == "moda" or m["clips"] == "ai") or moda_ready(wait=True)


def tg_send(text):
    if TG and TG.status()["paired"]:
        threading.Thread(target=lambda: TG.send(text), daemon=True).start()
        return True
    return False


def take_top_topic():
    """The top queued topic becomes an episode (same as the daily runner)."""
    q = runner_queue()
    if not q:
        return None, None
    ep = pick_topic({"id": q[0]["id"]})["episode_id"]
    with TOPICS_LOCK:
        data = load_shortlist()
        for x in data["items"]:
            if isinstance(x, dict) and x.get("status") == "queued":
                x["queue_rank"] = max(1, x.get("queue_rank", 1) - 1)
        write_json_atomic(os.path.join(TOPICS, "shortlist.json"), data)
    return ep, q[0].get("title", "")


def auto_once_a_day(s, key, text):
    day = now().date().isoformat()
    seen = s.setdefault("said", {})
    if seen.get(key) == day:
        return
    seen[key] = day
    auto_log(text)
    tg_send("🤖 " + text)


def auto_make(s, slot, cfg):
    """One scheduled make: top queued topic → episode in a random pool style → Claude writes and draws it."""
    day = now().date().isoformat()
    mk = s.setdefault("makes", {}).setdefault(day, {})
    mk[str(slot)] = {"at": now_iso(), "ep": None, "note": "starting"}
    auto_save(s)
    if not runner_queue():
        mk[str(slot)]["note"] = "queue empty"
        auto_once_a_day(s, "queue_empty", f"{CHANNEL_NAME}: the topic queue is empty, so no video was made. Add topics on the Topics page.")
        return
    style = automation.choose_style(cfg["styles"], {sid for sid in STYLE_MODES if style_usable(sid)})
    if not style:
        mk[str(slot)]["note"] = "no usable style"
        auto_once_a_day(s, "no_style", f"{CHANNEL_NAME}: none of the automation styles can run now (empty pool, or they need Moda). "
                                       "Choose styles in Topics → Full automation.")
        return
    ep, title = take_top_topic()
    if not ep:
        mk[str(slot)]["note"] = "queue empty"
        return
    update_status(ep, lambda st: st.__setitem__("auto", {"at": now_iso(), "slot": slot, "style": style, "sb_tries": 0,
                                                          "produce_tries": 0, "failed": None}),
                  event="automation:make", note=f"{title} · {style}")
    try:
        set_style(ep, style)
    except ApiError as e:
        auto_fail(ep, f"style {style} could not be set: {e}")
        mk[str(slot)].update(ep=ep, note="style failed")
        return
    mk[str(slot)].update(ep=ep, note=style)
    auto_log(f"{ep}: made from '{title}' in {style} (slot {slot + 1})")
    auto_storyboard(ep)


def auto_storyboard(ep):
    st = load_status(ep)
    a = st.get("auto") or {}
    style = episode_style(ep) or a.get("style") or STYLE_DEFAULT
    first = not a.get("sb_tries")
    ctx = chat_ctx(f"full automation · episode folder: {CH_REL}/{ep}/ · stage: {derive(ep)['stage']} · art style: {style}")
    msg = (AUTO_PROMPT + style_brief(style)) if first else AUTO_CONTINUE
    if CHAT.send(ep, msg, ctx):
        update_status(ep, lambda s_: s_["auto"].__setitem__("sb_tries", a.get("sb_tries", 0) + 1),
                      event="automation:storyboard", note="started" if first else "continue")


def auto_fail(ep, why):
    def f(st):
        st.setdefault("auto", {})["failed"] = {"at": now_iso(), "why": why}
    update_status(ep, f, event="automation:failed", note=why)
    auto_log(f"{ep}: stopped: {why}")
    tg_send(f"⚠️ Automation stopped on “{episode_title(ep)}”: {why}. The other videos carry on. "
            "Open it in the dashboard to fix it, or leave it.")


def auto_advance(ep):
    """Move one automated episode on: storyboard done → produce; produce done → posting queue. Two tries per step."""
    x = derive(ep)
    st = x["status"]
    a = st.get("auto") or {}
    if not a or a.get("failed") or st.get("posted_at") or st.get("rejected") or st.get("archived"):
        return
    if CHAT.is_running(ep) or job_running(ep):
        return
    if (st.get("script_review") or {}).get("state") != "approved":
        if os.path.isfile(os.path.join(ROOT, ep, "SCRIPT.md")) and x["frames_done"]:
            def f(s_):
                s_["script_review"] = {"state": "approved", "note": "automation", "at": now_iso()}
                s_["auto"]["produce_tries"] = 1
            update_status(ep, f, event="script_review:approved", note="automation")
            try:
                JOBS.start({"action": "produce", "episode": ep})
                auto_log(f"{ep}: storyboard done, making the video")
            except ApiError as e:
                auto_log(f"{ep}: produce not started: {e}")
        elif a.get("sb_tries", 0) < 2:
            auto_storyboard(ep)
        else:
            auto_fail(ep, "the storyboard was not finished after two tries")
    elif not x["videos"]:
        if a.get("produce_tries", 0) < 2:
            update_status(ep, lambda s_: s_["auto"].__setitem__("produce_tries", a.get("produce_tries", 0) + 1),
                          event="automation:produce", note="retry")
            try:
                JOBS.start({"action": "produce", "episode": ep})       # paid clips already made are collected, not paid again
            except ApiError as e:
                auto_log(f"{ep}: produce not started: {e}")
        else:
            auto_fail(ep, "making the video failed twice (see the Jobs page)")


def auto_waiting():
    """Automated episodes that count against the backlog limit: being made, ready, or being fixed; not yet posted."""
    out = []
    for e in list_episode_ids():
        st = load_status(e)
        a = st.get("auto")
        if a and not a.get("failed") and not st.get("posted_at") and not st.get("rejected") and not st.get("archived"):
            out.append(e)
    return out


def auto_queue():
    """The posting pool, in the order the automation posts it (owner, 18 Dec 2026): every video that is approved but not
    posted (made by the automation or not), oldest approval first; then the automation's unreviewed videos, oldest render
    first. While the automation is on the daily posting job is idle, so an approved video waits here, not there.
    Scheduled videos (schedule_loop posts them), rejected ones, ones sent back for changes and ones still being worked
    on are left out."""
    items = []
    for e in list_episode_ids():
        st = load_status(e)
        a = st.get("auto")
        if (a or {}).get("failed") or st.get("posted_at") or st.get("rejected") or st.get("archived"):
            continue
        if (st.get("publish") or {}).get("scheduled_at"):
            continue
        fv = st.get("final_video")
        if not fv or not os.path.isfile(os.path.join(ROOT, e, fv)):
            continue
        rv = st.get("video_review") or {}
        rendered = os.path.getmtime(os.path.join(ROOT, e, fv))
        if rv.get("state") == "approved":
            at = parse_iso(rv.get("at") or "")
            approved_at = at.timestamp() if at else rendered
        elif a and rv.get("state") in (None, "", "pending"):
            approved_at = None
        else:
            continue
        if CHAT.is_running(e) or job_running(e):
            continue
        items.append({"id": e, "approved_at": approved_at, "rendered_at": rendered})
    return automation.posting_order(items)


def is_approved(ep):
    return (load_status(ep).get("video_review") or {}).get("state") == "approved"


def auto_remind(ep, post_at):
    when = post_at.strftime("%H:%M")
    auto_log(f"{ep}: reminder sent, posts at {when} unless you answer")
    if not TG or not TG.status()["paired"]:
        auto_log(f"{ep}: Telegram is not linked, so it posts at {when} without a reminder")
        return
    path = os.path.join(ROOT, ep, load_status(ep).get("final_video") or "-")

    def go():
        try:
            TG.post_reminder(ep, path, when)
        except Exception as e:
            auto_log(f"{ep}: telegram reminder failed: {e}")
    threading.Thread(target=go, daemon=True).start()


def auto_publish_now(ep, why):
    def f(st):
        st["video_review"] = {"state": "approved", "note": why, "at": now_iso()}
        st.setdefault("publish", {})["trial"] = "off"
    update_status(ep, f, event="video_review:approved", note=why)
    JOBS.start({"action": "publish", "episode": ep, "confirm": True, "trial": "off"})
    auto_log(f"{ep}: posting as a normal reel ({why})")


def auto_publish_approved(ep):
    """Post a video the owner approved earlier, as the reel type they chose (ig_publish.trial_mode: the episode's
    publish.trial, else the channel's)."""
    JOBS.start({"action": "publish", "episode": ep, "confirm": True})
    auto_log(f"{ep}: posting your approved video (next in the approved queue)")


def auto_post_tick(s, cfg, t):
    day = t.date()
    deadline = automation.post_deadline(day, cfg, IST)
    p = s.get("post")
    if not p or p.get("date") != day.isoformat():
        plan = automation.plan_post(day, t, cfg, IST)
        p = {"date": day.isoformat(), "post_at": plan and plan["post_at"].isoformat(timespec="seconds"),
             "remind_at": plan and plan["remind_at"].isoformat(timespec="seconds"), "ep": None, "tried": [],
             "outcome": None if plan else "skipped", "why": None if plan else "too late to fit a post today"}
        s["post"] = p
        auto_save(s)
        if plan:
            auto_log(f"today's post at {plan['post_at'].strftime('%H:%M')}, reminder at {plan['remind_at'].strftime('%H:%M')}")
    if p.get("outcome"):
        return
    if not p.get("ep"):
        if t < parse_iso(p["remind_at"]):
            return
        q = [e for e in auto_queue() if e not in p["tried"]]
        if not q:
            if t + timedelta(hours=float(cfg["window_hours"])) > deadline:
                p.update(outcome="skipped", why="no video was ready in time")
                auto_save(s)
                auto_once_a_day(s, "no_video", f"{CHANNEL_NAME}: no video was ready to post today.")
            return
        if t > parse_iso(p["remind_at"]) + timedelta(minutes=10):     # late: a fresh full window from now
            w = automation.window_from(t, cfg, deadline)
            if not w:
                p.update(outcome="skipped", why="too late for a full window")
                auto_save(s)
                return
            p.update(post_at=w["post_at"].isoformat(timespec="seconds"), remind_at=w["remind_at"].isoformat(timespec="seconds"))
        ep = q[0]
        pre = is_approved(ep)
        p.update(ep=ep, reminded_at=now_iso(), approved_before=pre)
        auto_save(s)

        def mark(st):
            if st.get("auto"):
                st["auto"]["post_at"] = p["post_at"]
        update_status(ep, mark, event="automation:reminder", note=p["post_at"])
        if pre:                                  # already approved: no question, only a note
            when = parse_iso(p["post_at"]).strftime("%H:%M")
            auto_log(f"{ep}: next in your approved queue, posts at {when}")
            tg_send(f"📅 Today's post: “{episode_title(ep)}” (you approved it) goes out at {when}. "
                    "To hold it, change it on the Publish tab before then.")
        else:
            auto_remind(ep, parse_iso(p["post_at"]))
        return
    ep = p["ep"]
    st = load_status(ep)
    rv = (st.get("video_review") or {}).get("state")
    if st.get("posted_at"):
        p.update(outcome="posted", posted_at=st["posted_at"])
        auto_save(s)
        return
    if rv == "approved":
        if job_running(ep):                      # "Post now" from the reminder, or our own publish: let it finish
            p["pub_seen"] = True
            auto_save(s)
            return
        if p.get("pub_started") or p.get("pub_seen"):  # a publish ran and the video is still not posted
            p["pub_wait"] = p.get("pub_wait") or now_iso()
            if t - parse_iso(p["pub_wait"]) > timedelta(minutes=3):
                p.update(outcome="failed", why="posting failed (see the Jobs page)")
                tg_send(f"⚠️ Posting “{episode_title(ep)}” failed. See the Jobs page in the dashboard.")
            auto_save(s)
            return
        if t >= parse_iso(p["post_at"]):         # approved earlier (or "Approve only" on the reminder): post on time
            p["pub_started"] = now_iso()
            try:
                auto_publish_approved(ep)
            except ApiError as e:
                p.update(outcome="failed", why=str(e))
            auto_save(s)
        return
    if st.get("rejected") or rv == "changes":   # declined, or changes asked: the next ready video gets its own window
        p["tried"].append(ep)
        w = automation.window_from(t, cfg, deadline)
        if w:
            p.update(ep=None, remind_at=w["remind_at"].isoformat(timespec="seconds"), post_at=w["post_at"].isoformat(timespec="seconds"))
        else:
            p.update(ep=None, outcome="skipped", why="declined, and no time left for another window today")
        auto_save(s)
        return
    if t >= parse_iso(p["post_at"]):
        p["pub_started"] = now_iso()
        try:
            auto_publish_now(ep, f"automation: no answer within {cfg['window_hours']:g} h")
        except ApiError as e:
            p.update(outcome="failed", why=str(e))
        auto_save(s)


def automation_tick():
    cfg = auto_cfg()
    if not cfg["enabled"]:
        return
    with AUTO_LOCK:
        s = auto_load()
        t = now()
        day = t.date()
        slots = automation.make_slots(day, cfg, IST)
        done = s.setdefault("makes", {}).setdefault(day.isoformat(), {})
        room = automation.backlog_room(len(auto_waiting()), cfg)
        s["backlog_full"] = room == 0
        if room:                     # a full backlog holds the due slot (not done, not missed) until a post frees a place
            i, missed = automation.due_make(t, slots, done)
            for k in missed:
                done[str(k)] = {"at": now_iso(), "ep": None, "note": "skipped (backlog was full, or the app was not running)"}
            if missed:
                auto_save(s)
            if i is not None:
                auto_make(s, i, cfg)
                auto_save(s)
        for ep in list_episode_ids():
            if (load_status(ep).get("auto")):
                auto_advance(ep)
        auto_post_tick(s, cfg, t)
        for old in sorted(s.get("makes", {}))[:-14]:                 # keep two weeks of make history
            s["makes"].pop(old, None)
        auto_save(s)


def automation_loop():
    import time
    time.sleep(45)
    while True:
        try:
            automation_tick()
        except Exception as e:  # never kill the dashboard over this
            print(f"automation_loop: {e}", file=sys.stderr)
            auto_log(f"error: {e}")
        time.sleep(60)


def automation_status():
    cfg = auto_cfg()
    s = auto_load()
    t = now()
    slots = automation.make_slots(t.date(), cfg, IST)
    done = (s.get("makes") or {}).get(t.date().isoformat(), {})
    makes = [{"at": x.strftime("%H:%M"), "done": done.get(str(i))} for i, x in enumerate(slots)]
    making, failed = [], []
    for e in list_episode_ids():
        st = load_status(e)
        a = st.get("auto")
        if not a or st.get("posted_at") or st.get("rejected") or st.get("archived"):
            continue
        if a.get("failed"):
            failed.append({"id": e, "title": episode_title(e, st), "why": a["failed"].get("why")})
        elif not st.get("final_video"):
            making.append({"id": e, "title": episode_title(e, st), "style": a.get("style"), "stage": derive(e)["stage"]})
    queue = [{"id": e, "title": episode_title(e), "style": "uploaded" if load_status(e).get("upload") else (load_status(e).get("auto") or {}).get("style"),
              "approved": is_approved(e)} for e in auto_queue()]
    log = (read_text(os.path.join(DATA, "runner.log")) or "").splitlines()
    post = s.get("post") if (s.get("post") or {}).get("date") == t.date().isoformat() else None
    return {"config": cfg, "makes": makes, "post": post, "making": making, "ready": queue, "failed": failed,
            "waiting": len(auto_waiting()), "backlog_full": automation.backlog_room(len(auto_waiting()), cfg) == 0,
            "queued_topics": len(runner_queue()), "telegram": bool(TG and TG.status()["paired"]),
            "log": [x for x in log if "automation:" in x][-12:]}


def save_automation(body):
    data = load_settings()
    cur = automation.config(data)
    new = dict(data.get("automation") or {})
    if "enabled" in body:
        new["enabled"] = bool(body["enabled"])
    if "max_waiting" in body:
        try:
            new["max_waiting"] = max(1, min(30, int(body["max_waiting"])))
        except (TypeError, ValueError):
            raise ApiError(400, "max_waiting must be a number from 1 to 30")
    for k in ("start", "post_from", "post_to"):
        if k in body:
            if not (isinstance(body[k], str) and TIME_RE.match(body[k])):
                raise ApiError(400, f"{k} must be HH:MM (24 h)")
            new[k] = body[k]
    if "styles" in body:
        if not isinstance(body["styles"], list) or any(sid not in STYLE_MODES for sid in body["styles"]):
            raise ApiError(400, "styles must be a list of known style ids")
        new["styles"] = list(dict.fromkeys(body["styles"]))
    merged = {**cur, **new}
    if merged["post_from"] >= merged["post_to"]:
        raise ApiError(400, "the posting window must start before it ends")
    if merged["enabled"] and not merged["styles"]:
        raise ApiError(400, "choose at least one style for the automation first")
    new["set_at"] = now_iso()
    data["automation"] = new
    write_json_atomic(os.path.join(ROOT, "settings.json"), data)
    if "enabled" in body:
        auto_log("switched " + ("on" if new["enabled"] else "off"))
    return automation_status()


def runner_loop():
    """Daily runner (founder, 17 Nov 2026): at settings.runner.time take the next queued topic and make its storyboard;
    every 2 min send a macOS notification when an episode newly needs the founder."""
    import time
    mark = os.path.join(DATA, "runner_last")
    time.sleep(30)
    while True:
        try:
            rc = load_settings().get("runner") or {}
            hh, mm = (rc.get("time") or "07:00").split(":")
            t = now()
            last = open(mark).read().strip() if os.path.exists(mark) else ""
            if rc.get("enabled") and not auto_on() and last != t.date().isoformat() and (t.hour, t.minute) >= (int(hh), int(mm)):
                with open(mark, "w") as f:
                    f.write(t.date().isoformat())
                runner_pick()
            for ep in list_episode_ids():
                x = derive(ep)
                w = x["needs_what"]
                if w in ("choose_style", "approve_storyboard", "review_video", "confirm_voice", "make_clips", "upload_texts"):
                    st = x["status"]
                    if (st.get("notified") or {}).get(w):
                        continue
                    tg_notify(ep, w)

                    def f(s, w=w):
                        s.setdefault("notified", {})[w] = now_iso()
                    update_status(ep, f, event=f"notified:{w}")
        except Exception as e:
            print(f"runner_loop: {e}", file=sys.stderr)
        time.sleep(120)


COMMENT_DEFAULTS = {"enabled": False, "public_reply": True, "mention": True, "dm": True, "days": 14, "every_minutes": 5, "keywords": []}


def comments_cfg():
    return {**COMMENT_DEFAULTS, **(load_settings().get("comments") or {})}


def comments_run(dry=False, retry=False):
    """One pass of tools/ig_comments.py; returns its summary line."""
    with open(os.path.join(DATA, "comments.log"), "a", encoding="utf-8") as log:
        log.write(f"--- {now_iso()} ---\n")
        r = subprocess.run([PY, TOOL("ig_comments.py")] + (["--dry"] if dry else []) + (["--retry-dm"] if retry else []), cwd=ROOT, env=ENV,
                           capture_output=True, text=True, timeout=600)
        log.write(r.stdout + r.stderr)
    try:
        return json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
    except ValueError:
        return {"ok": False, "error": (r.stderr or r.stdout)[-300:]}


def comments_loop():
    """Comment replies (owner, 8 Dec 2026): every few minutes, answer keyword comments under this channel's recent
    reels (tools/ig_comments.py). Telegram hears once a day when Instagram refuses the private messages."""
    import time
    time.sleep(60)
    said = {}
    while True:
        cfg = {}
        try:
            cfg = comments_cfg()
            if cfg["enabled"]:
                out = comments_run()
                day = now().date().isoformat()
                if out.get("dm_blocked") and said.get("dm") != day:
                    said["dm"] = day
                    tg_send("💬 Comment replies: Instagram refused the private messages, so people who commented the keyword "
                            "got the public reply only. They get the message when it works again (within 7 days). "
                            f"Instagram said: {out['dm_blocked'][:300]}\nSee the Instagram token guide on the home page: "
                            "messaging needs its own permission and Meta's approval.")
                if out.get("messaged") or out.get("replied"):
                    runner_log(f"comments: replied {out.get('replied', 0)}, messaged {out.get('messaged', 0)}")
        except Exception as e:  # never kill the dashboard over this
            print(f"comments_loop: {e}", file=sys.stderr)
        time.sleep(max(2, int(cfg.get("every_minutes") or 5)) * 60)


def comments_status():
    cfg = comments_cfg()
    st = read_json(os.path.join(DATA, "comments-state.json"), {}) or {}
    reels = []
    for e in list_episode_ids():
        ar = read_json(os.path.join(ROOT, e, "auto-reply.json"), None) or {}
        rec = read_json(os.path.join(ROOT, e, "comments.json"), {}) or {}
        if not ar.get("keyword") and not rec.get("counts"):        # no own keyword and no channel-keyword hits
            continue
        s_ = load_status(e)
        reels.append({"id": e, "title": episode_title(e, s_), "keyword": ar.get("keyword") or "channel keywords", "posted_at": s_.get("posted_at"),
                      "counts": rec.get("counts") or {}, "checked_at": rec.get("checked_at"),
                      "has_resource": bool((ar.get("resource_message") or "").strip())})
    by_kw = {}
    for e in list_episode_ids():
        for kw, n in ((read_json(os.path.join(ROOT, e, "comments.json"), {}) or {}).get("by_keyword") or {}).items():
            agg = by_kw.setdefault(kw.lower(), {"matched": 0, "replied": 0, "messaged": 0})
            for k in agg:
                agg[k] += int(n.get(k) or 0)
    cfg["keyword_counts"] = by_kw
    return {"config": cfg, "last_run": st.get("last_run"), "dm_error": st.get("dm_error"), "dm_works_since": st.get("dm_works_since"),
            "reels": sorted(reels, key=lambda r: r["posted_at"] or "~", reverse=True)[:30]}


KEYWORD_RE = re.compile(r"^[^\W_]{2,30}$")      # one word: letters or digits of any script, 2 to 30


def clean_reply_rule(d, channel=False):
    """A keyword and what it sends, as typed in the dashboard (episode Post tab, or the channel list on Tracking)."""
    if not isinstance(d, dict):
        raise ApiError(400, "each keyword must be an object")
    kw = str(d.get("keyword") or "").strip()
    if not KEYWORD_RE.match(kw):
        raise ApiError(400, f"keyword {kw!r}: one word, letters or digits only, 2 to 30 characters")
    replies = [str(x).strip()[:300] for x in (d.get("public_replies") or []) if str(x).strip()][:10]
    msg = str(d.get("resource_message") or "").strip()
    link = str(d.get("resource_link") or "").strip()
    if link and not re.match(r"^https?://\S+$", link):
        raise ApiError(400, f"{kw}: the link must start with https:// and have no spaces")
    if not replies and not msg:
        raise ApiError(400, f"{kw}: write a public reply, a message, or both")
    if len(msg) + (len(link) + 2 if link else 0) > 1000:
        raise ApiError(400, f"{kw}: the message and link together must stay under 1,000 characters (Instagram's limit)")
    out = {"keyword": kw, "public_replies": replies, "resource_message": msg, "resource_link": link,
           "button_title": str(d.get("button_title") or "").strip()[:20]}
    if channel:
        out["enabled"] = bool(d.get("enabled", True))
    return out


def live_episode_keywords(skip=None):
    """Keywords of episodes still collecting comments (not posted yet, or posted within comments.days)."""
    days = float(comments_cfg().get("days", 14))
    out = {}
    for e in list_episode_ids():
        if e == skip:
            continue
        ar = read_json(os.path.join(ROOT, e, "auto-reply.json"), None) or {}
        st = load_status(e)
        if not ar.get("keyword") or st.get("rejected") or st.get("archived"):
            continue
        pa = parse_iso(st.get("posted_at")) if st.get("posted_at") else None
        if pa and now() - pa > timedelta(days=days):
            continue
        out[ar["keyword"].lower()] = e
    return out


def save_auto_reply(ep, body):
    """The owner's keyword and texts for one episode (Post tab). Keeps Claude's other fields (follow texts, caption line)."""
    rule = clean_reply_rule(body)
    clash = live_episode_keywords(skip=ep).get(rule["keyword"].lower())
    if clash:
        raise ApiError(409, f"{rule['keyword']} is already the keyword of {clash}, which is still collecting comments. Choose another word.")
    path = os.path.join(ROOT, ep, "auto-reply.json")
    old = read_json(path, {}) or {}
    new = {**old, **rule}
    write_json_atomic(path, new)
    update_status(ep, lambda st: None, event="auto_reply:set", note=rule["keyword"])
    warn = []
    cap = read_text(os.path.join(ROOT, ep, "caption.txt")) or ""
    if cap and rule["keyword"].lower() not in cap.lower():
        warn.append(f"The caption does not mention {rule['keyword']} yet: add the line that asks people to comment it.")
    if any(k["keyword"].lower() == rule["keyword"].lower() for k in (comments_cfg().get("keywords") or [])):
        warn.append(f"{rule['keyword']} is also a channel keyword; on this reel the episode's texts are used.")
    return {"ok": True, "auto_reply": new, "warnings": warn}


def save_comments(body):
    data = load_settings()
    cur = dict(data.get("comments") or {})
    for k in ("enabled", "public_reply", "dm"):
        if k in body:
            cur[k] = bool(body[k])
    if "days" in body:
        cur["days"] = max(1, min(60, int(body["days"])))
    if "keywords" in body:
        if not isinstance(body["keywords"], list) or len(body["keywords"]) > 30:
            raise ApiError(400, "keywords must be a list (at most 30)")
        rules = [clean_reply_rule(k, channel=True) for k in body["keywords"]]
        seen = set()
        for r_ in rules:
            if r_["keyword"].lower() in seen:
                raise ApiError(400, f"{r_['keyword']} is in the list twice")
            seen.add(r_["keyword"].lower())
        cur["keywords"] = rules
    cur["set_at"] = now_iso()
    data["comments"] = cur
    write_json_atomic(os.path.join(ROOT, "settings.json"), data)
    return comments_status()


def metrics_sync():
    """Instagram insights sync (founder, 17 Nov 2026): pull views/reach/shares/saves/watch time for every posted reel
    with tools/ig_metrics.py on start-up and then every settings.json metrics.every_hours (default 6). Read-only,
    free; independent of the paused auto-posting. Runs inside the dashboard (macOS blocks launchd on the Desktop)."""
    import time
    mark = os.path.join(DATA, "metrics_last")
    py = PY
    time.sleep(20)
    while True:
        try:
            cfg = (read_json(os.path.join(ROOT, "settings.json"), {}) or {}).get("metrics", {})
            every = float(cfg.get("every_hours", 6)) * 3600
            last = os.path.getmtime(mark) if os.path.exists(mark) else 0
            if cfg.get("enabled", True) and datetime.now().timestamp() - last >= every:
                with open(mark, "w") as f:
                    f.write(now_iso())
                with open(os.path.join(DATA, "metrics.log"), "a", encoding="utf-8") as log:
                    log.write(f"--- {now_iso()} ---\n")
                    log.flush()
                    subprocess.run([py, TOOL("ig_metrics.py")], cwd=ROOT, env=ENV, stdout=log, stderr=subprocess.STDOUT, timeout=900)
        except Exception as e:  # never kill the dashboard over this
            print(f"metrics_sync: {e}", file=sys.stderr)
        time.sleep(600)


def daily_instagram():
    """Daily Instagram job (founder, 16 Nov 2026: automate posting, 1 reel per day). From settings.json
    publish.time (default 20:30 IST) until midnight, once per day: tools/daily_ig.sh posts the next approved reel
    (tools/ig_publish.py --auto; it refuses if something was posted today) and pulls stats. Runs inside the dashboard
    because macOS blocks launchd jobs from the Desktop folder, so the dashboard must be running at that time.
    publish.enabled = false in settings.json pauses it."""
    import time
    mark = os.path.join(DATA, "daily_ig_last")
    while True:
        try:
            cfg = (read_json(os.path.join(ROOT, "settings.json"), {}) or {}).get("publish", {})
            hh, mm = (cfg.get("time") or "20:30").split(":")
            t = now()
            last = open(mark).read().strip() if os.path.exists(mark) else ""
            if cfg.get("enabled", True) and not auto_on() and last != t.date().isoformat() and (t.hour, t.minute) >= (int(hh), int(mm)):
                with open(mark, "w") as f:
                    f.write(t.date().isoformat())
                with open(os.path.join(DATA, "publish.log"), "a", encoding="utf-8") as log:
                    subprocess.run([PY, TOOL("ig_publish.py"), "--auto"], cwd=ROOT, env=ENV, timeout=1500, stdout=log, stderr=subprocess.STDOUT)
                    subprocess.run([PY, TOOL("ig_metrics.py")], cwd=ROOT, env=ENV, timeout=900, stdout=log, stderr=subprocess.STDOUT)
        except Exception as e:  # never kill the dashboard over this
            print(f"daily_instagram: {e}", file=sys.stderr)
        time.sleep(300)


def main():
    global JOBS, CHAT
    ap = argparse.ArgumentParser(description="Reelsmith channel dashboard")
    ap.add_argument("--channel", required=False, help="channel slug (already read at import)")
    ap.add_argument("--port", type=int, default=8781)
    ap.add_argument("--no-loops", action="store_true", help="HTTP only: no runner, no Telegram, no Instagram jobs (for testing)")
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    os.makedirs(os.path.join(DATA, "chats"), exist_ok=True)
    os.makedirs(JOBS_DIR, exist_ok=True)
    JOBS = Jobs()
    CHAT = chat.ChatManager(ENGINE, DATA, env=ENV)
    srv = Server((a.host, a.port), Handler)
    global TG
    TG = telegram_bot.TelegramBot(ROOT, DATA, {"approve": tg_approve, "changes": tg_changes, "log": runner_log, "schedule": tg_schedule,
                                               "decline": lambda e: review_episode(e, "video", "rejected", "declined via Telegram"),
                                               "title": lambda e: episode_title(e, load_status(e)), "waiting": tg_waiting},
                                  name=CHANNEL_NAME, engine=ENGINE)
    if not a.no_loops:
        threading.Thread(target=daily_instagram, daemon=True).start()
        threading.Thread(target=schedule_loop, daemon=True).start()
        threading.Thread(target=metrics_sync, daemon=True).start()
        threading.Thread(target=runner_loop, daemon=True).start()
        threading.Thread(target=TG.loop, daemon=True).start()
        threading.Thread(target=automation_loop, daemon=True).start()
        threading.Thread(target=comments_loop, daemon=True).start()
    if a.host not in ("127.0.0.1", "localhost", "::1"):
        print(f"Listening on {a.host}: other devices on this network can open the dashboard after entering the pass code "
              f"(tools/lan.py). With it they can approve, post and drive Claude Code in {ROOT}.", file=sys.stderr)
    print(f"Reelsmith · {CHANNEL_NAME}: http://{'127.0.0.1' if a.host in ('0.0.0.0', '') else a.host}:{a.port}  (ROOT {ROOT})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
