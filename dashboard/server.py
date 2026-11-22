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
import re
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


CH_REL = "channels/" + os.path.basename(ROOT)


def chat_ctx(what):
    """First line of every chat message: which channel and what scope. Claude runs in the repository root."""
    return f"[Reelsmith · channel: {CHANNEL_NAME} · channel folder: {CH_REL}/ · {what}]"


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
    if st.get("title"):
        return st["title"]
    tj = read_json(os.path.join(ROOT, ep_id, "topic.json"), {})
    if isinstance(tj, dict) and tj.get("title"):
        return tj["title"]
    md = read_text(os.path.join(ROOT, ep_id, "research", "RESEARCH.md"))
    if md:
        for line in md.splitlines():
            if line.startswith("# "):
                return line[2:].strip()
    return ep_id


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
    elif videos:
        if video_ok:
            stage = "ready"
            needs_what = "publish"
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
    fv = final_video_name(ep_id, st, videos)
    return {"id": ep_id, "title": episode_title(ep_id, st), "stage": stage, "stage_index": STAGES.index(stage) if stage in STAGES else -1,
            "needs_you": needs_what is not None, "needs_what": needs_what, "metrics_due": due,
            "status": st, "videos": videos, "final_video_name": fv, "purana": purana,
            "frames_done": frames_done, "clips_done": clips_done, "n_scenes": len(scenes),
            "style": episode_style(ep_id)}


def episode_style(ep_id):
    """The episode's art style id: storyboard/style.txt, or None while nothing is chosen (tools then use the default)."""
    name = (read_text(os.path.join(ROOT, ep_id, "storyboard", "style.txt")) or "").strip()
    return name if name in STYLE_MODES else None


def styles_payload():
    base = os.path.join(ENGINE, "brand", "style-samples")
    moda = moda_ready(wait=True)
    out = []
    for it in STYLE_INFO:
        img, vid = os.path.join(base, it["id"] + ".jpg"), os.path.join(base, it["id"] + ".mp4")
        needs_moda = "moda" in (STYLE_MODES[it["id"]]["frames"], ) or STYLE_MODES[it["id"]]["clips"] == "ai"
        poster = it.get("poster")              # a film style: the library's own poster of its demo film
        if poster and not os.path.isfile(img) and os.path.isfile(os.path.join(ENGINE, "vendor", "lemo-opuscar", "styles", poster, "poster.jpg")):
            out.append({**it, **STYLE_MODES[it["id"]], "sample": f"/lemo-poster/{poster}.jpg", "sample_video": None,
                        "needs_moda": False, "available": True})
            continue
        out.append({**it, **STYLE_MODES[it["id"]], "sample": media_url(img) if os.path.isfile(img) else None,
                    "sample_video": media_url(vid) if os.path.isfile(vid) else None,
                    "needs_moda": needs_moda, "available": moda or not needs_moda})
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
                "drawing until each scene reads clearly before you stop. If storyboard/code/preview.py exists (the style "
                "preview drawn for this topic), reuse its figures: move them into cast.py rather than drawing the cast again.")
    elif how["frames"] == "film":
        lib = "vendor/lemo-opuscar"
        txt += (f" This is a FILM style from the Lemo-Opuscar library: NO image model, skip storyboard/characters.txt and Moda. "
                f"Every scene is drawn in one web page and captured frame by frame. Read, in this order: {lib}/styles/{how['slug']}/STYLE.md "
                f"(the look: follow its materials, colour, motion, camera and pitfalls sections), {lib}/DIRECTOR.md sections on camera and "
                f"performance, {lib}/TECHNIQUE.md section on frame-by-frame rendering, and {lib}/core/README.md (the page contract). "
                f"For a worked example run `python reel.py lemo demo {how['slug']}` and read {lib}/styles/{how['slug']}/demo/ (do not copy "
                "its story, characters or drawings: write this episode's own). Use only the picture side of those guides: voice, "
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
            "thumb": thumb_url(ep_id), "purana": x["purana"], "style": x["style"], "archived": bool(x["status"].get("archived")),
            "final_video": media_url(os.path.join(ROOT, ep_id, fv)) if fv else None,
            "posted_at": x["status"].get("posted_at"),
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


def effective_voice(ep_id, st):
    ev = (st.get("voice") or {})
    if ev.get("id"):
        return {"id": ev["id"], "name": ev.get("name"), "source": "episode"}
    cv = load_settings()["voice"]
    return {"id": cv["id"], "name": cv.get("name"), "source": "channel"}


def voiced_with(ep_id):
    meta = read_json(os.path.join(ROOT, ep_id, "data", "vo-meta.json"), {}) or {}
    return meta.get("voice") if os.path.isfile(os.path.join(ROOT, ep_id, "assets", "audio", "vo.mp3")) else None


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
    trial_default = ((load_settings().get("publish") or {}).get("trial")) or "off"
    photos = [media_url(p) for p in sorted(glob.glob(os.path.join(d, "assets", "photos", "*.jpg")))]
    videos = [{"name": v["name"], "url": media_url(v["path"]), "size_mb": round(v["size"] / 1048576, 1),
               "mtime": iso_from_ts(v["mtime"])} for v in x["videos"]]
    kit = os.path.join(ROOT, "ready-to-post", ep_id)
    kit_files = []
    if os.path.isdir(kit):
        kit_files = [{"name": n, "url": media_url(os.path.join(kit, n))} for n in sorted(os.listdir(kit))
                     if not n.startswith(".") and os.path.isfile(os.path.join(kit, n))]
    fv = x["final_video_name"]
    return {"trial_default": trial_default, "id": ep_id, "title": x["title"], "stage": x["stage"], "stage_index": x["stage_index"],
            "needs_you": x["needs_you"], "needs_what": x["needs_what"], "metrics_due": x["metrics_due"],
            "style": x["style"], "clips_done_flag": x["clips_done"],
            "status": x["status"], "files": files, "credits": credits, "photos": photos, "videos": videos,
            "final_video": media_url(os.path.join(d, fv)) if fv else None,
            "post_kit": {"exists": os.path.isfile(os.path.join(kit, "reel.mp4")),
                         "dir_url": media_url(kit) + "/", "files": kit_files},
            "voice": effective_voice(ep_id, x["status"]), "voiced_with": voiced_with(ep_id),
            "voice_en": load_settings().get("voice_en"),
            "has_build": os.path.isfile(os.path.join(d, "tools", "build.py")),
            "has_index": os.path.isfile(os.path.join(d, "index.html")),
            "vo_chars": sum(len((files.get(k) or "").strip()) for k in ("vo_txt", "cta_txt")),
            "purana": x["purana"], "frames_done": x["frames_done"], "clips_done": x["clips_done"],
            "storyboard": storyboard_detail(ep_id) if x["purana"] else None,
            "style_previews": style_previews(ep_id), "style_preview_clips": style_preview_clips(ep_id), "chat_running": CHAT.is_running(ep_id),
            "costs": {"frame_moda": 10, "clip_moda": 99, "voice_eleven": sum(len((files.get(k) or "")) for k in ("vo_txt", "cta_txt"))},
            "ig_url": x["status"].get("ig_url"),
            "audio": episode_audio(ep_id)}


def music_beds():
    """The channel's music library (tools/music.py): name, mood, credit and a link to listen."""
    lib = os.path.join(ROOT, "brand", "music")
    items = read_json(os.path.join(lib, "library.json"), []) or []
    out = []
    shared = os.path.join(ENGINE, "brand", "music")
    if os.path.isfile(os.path.join(shared, "tanpura.mp3")):
        t = read_json(os.path.join(shared, "tanpura.json"), {}) or {}
        out.append({"name": "tanpura", "track": t.get("track"), "mood": "calm, devotional, neutral: the default",
                    "credit": t.get("credit"), "url": media_url(os.path.join(shared, "tanpura.mp3"))})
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
    music = os.path.join(d, "assets", "sfx", "music.mp3")
    if not os.path.isfile(music):
        music = str(_paths.brand("music/tanpura.mp3"))
    vo_meta = read_json(os.path.join(d, "data", "vo-meta.json"), {}) or {}
    return {"vo": u("assets/audio/vo.mp3"), "vo_at": iso_from_ts(os.stat(os.path.join(d, "assets/audio/vo.mp3")).st_mtime)
            if os.path.isfile(os.path.join(d, "assets/audio/vo.mp3")) else None,
            "vo_seconds": vo_meta.get("duration") or vo_meta.get("seconds"),
            "mix": u("assets/audio/mix.wav"), "music": u(music), "beds": music_beds(),
            "bed": (read_json(os.path.join(d, "data", "music.json"), {}) or {}).get("track") if os.path.isfile(os.path.join(d, "assets", "sfx", "music.mp3")) else None,
            "endcredit": u(str(_paths.brand("endcredit/assets/audio/vo.mp3")))}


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


def pick_topic(body):
    with TOPICS_LOCK:
        data = load_shortlist()
        it = find_item(data, body.get("id"))
        if it.get("status") == "picked" and it.get("episode_id") and os.path.isdir(os.path.join(ROOT, it["episode_id"])):
            return {"episode_id": it["episode_id"]}
        slug = slugify(body.get("slug") or it.get("title", ""))
        nums = [int(n[1:4]) for n in os.listdir(ROOT) if EP_RE.match(n)]
        n = max(nums) + 1 if nums else 1
        if n > 999:
            raise ApiError(409, "episode numbers are exhausted (e999 reached)")
        ep_id = f"e{n:03d}-{slug}"
        os.makedirs(os.path.join(ROOT, ep_id), exist_ok=False)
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
JOB_ACTIONS.add("produce")
GLOBAL_ACTIONS = {"scout_fetch", "metrics"}


class Jobs:
    def __init__(self):
        os.makedirs(JOBS_DIR, exist_ok=True)
        self.lock = threading.Lock()
        self.jobs = {}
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
                    log.write(f"$ (cd {os.path.relpath(cwd, ROOT) or '.'}) {' '.join(cmd)}\n")
                    log.flush()
                    p = subprocess.run(cmd, cwd=cwd, env=ENV, stdout=log, stderr=subprocess.STDOUT,
                                       stdin=subprocess.DEVNULL)
                    log.write(f"[exit {p.returncode}]\n")
                    log.flush()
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
                elif action == "produce":
                    # founder approved the storyboard: clips → voice → build → render, no further prompts (17 Nov 2026)
                    py = PY
                    run([py, TOOL("clips.py"), ep], ROOT)
                    run([py, TOOL("scene_sfx.py"), ep], ROOT)
                    vo, vt = os.path.join(d, "assets", "audio", "vo.mp3"), os.path.join(d, "vo.txt")
                    if not os.path.isfile(vo) or os.path.getmtime(vo) < os.path.getmtime(vt):
                        run([py, TOOL("vo_elevenlabs.py"), ep], ROOT)
                    run([py, TOOL("build_story.py"), ep], ROOT)
                    run([py, TOOL("fast_render.py"), ep], ROOT)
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
                        st["cleanup"] = {"at": now_iso(), "freed_mb": res.get("freed_mb"), "trash_dir": res.get("trash_dir"),
                                         "moved": [m["path"] for m in res.get("moved", [])]}
                    update_status(ep, f, event="cleanup", note=f"{res.get('freed_mb')} MB moved to Trash")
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
        except Exception as e:
            try:
                with open(log_path, "a", encoding="utf-8") as log:
                    log.write(f"\n[failed] {e}\n")
            except OSError:
                pass
            self._finish(job_id, "failed", error=str(e))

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

    def read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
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
            if path.startswith("/api/"):
                body = self.read_body() if method == "POST" else None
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

    def api(self, method, parts, body):
        G, P = method == "GET", method == "POST"
        n = len(parts)
        if G and parts == ["episodes"]:
            return [episode_summary(e) for e in list_episode_ids()]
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
        if parts[0] == "chat":
            if P and n == 1:
                return self.chat_post(body)
            if n >= 2:
                scope = parts[1]
                if not chat.ChatManager.valid_scope(scope):
                    raise ApiError(400, f"bad scope {scope!r}")
                if G and n == 2:
                    return CHAT.get(scope)
                if P and n == 3 and parts[2] == "reset":
                    if not CHAT.reset(scope):
                        raise ApiError(409, "chat is running; wait for it to finish")
                    return {"ok": True}
        raise ApiError(404 if G or P else 405, f"no route: {method} /api/{'/'.join(parts)}")

    def episode_post(self, ep, what, body):
        if what == "style":
            return set_style(ep, str(body.get("style") or ""))
        if what == "review":
            return review_episode(ep, body.get("gate"), body.get("state"), str(body.get("note") or ""))
        if what == "style-preview":                       # draw this topic in each code style
            return start_preview(ep)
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
            try:  # tidy the episode once it is live (files go to the macOS Trash, recoverable)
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
            ctx = chat_ctx(f"scope: {scope} · episode folder: {CH_REL}/{scope}/ · stage: {derive(scope)['stage']}")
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
    "`python reel.py script_len <episode id>` must say OK. Write storyboard/scenes.json (n, vo, en, motion, prompt, and sfx: "
    "the real sounds each frame implies, see tools/scene_sfx.py) and storyboard/characters.txt, research/RESEARCH.md, SCRIPT.md, "
    "caption.txt and first-comment.txt (sources; say the art is AI-made when it is), and auto-reply.json when CHANNEL.md "
    "has comment replies switched on (docs/PRODUCTION.md). Then run "
    "`python reel.py storyboard <episode id>` to make the frames. Standing authorisation: the owner started this flow by "
    "choosing the art style, so do not ask for confirmation for the frames; stop after the frames for the storyboard review.")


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
    "write the channel's brand/STORYTELLING.md if the language is not Malayalam, and set \"setup\" to \"ready\" in "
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


def review_episode(ep, gate, state, note=""):
    """One place for review decisions: dashboard buttons and Telegram both call this."""
    if gate not in ("script", "video"):
        raise ApiError(400, "gate must be script or video")
    if state not in ("approved", "changes", "pending", "rejected"):
        raise ApiError(400, "state must be approved, changes or rejected")

    def f(st):
        st[f"{gate}_review"] = {"state": state, "note": note, "at": now_iso()}
        if state == "rejected":
            st["rejected"] = {"gate": gate, "note": note, "at": now_iso()}
        if state in ("changes", "pending"):
            st.setdefault("notified", {}).pop("approve_storyboard" if gate == "script" else "review_video", None)
    out = update_status(ep, f, event=f"{gate}_review:{state}", note=note)
    if state == "rejected":
        skip_topic_for_episode(ep)
    if state == "approved" and is_purana(ep):
        rc = (load_settings().get("runner") or {})
        try:
            if gate == "script" and rc.get("auto_produce", True):
                JOBS.start({"action": "produce", "episode": ep})
            elif gate == "video" and rc.get("auto_publish", True) and not load_status(ep).get("posted_at"):
                JOBS.start({"action": "publish", "episode": ep, "confirm": True})
        except ApiError as e:
            runner_log(f"{ep}: auto step after {gate} approval not started: {e}")
    return out


def tg_approve(ep, gate, trial=None):
    """trial ("off", "manual", "auto"): the owner's choice of normal or trial reel, made on the Telegram button."""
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
    review_episode(ep, gate, "approved", "via Telegram")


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
               "the script changed, then build_story and fast_render). The owner pre-approved the credits for this episode. "
               "Stop when the new render is ready for review.")
    ctx = chat_ctx(f"Telegram change request · episode folder: {CH_REL}/{ep}/ · stage: {derive(ep)['stage']}")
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
            elif what == "published":
                st = load_status(ep)
                tr = {"manual": "\n\n🧪 Trial reel: only people who do not follow you see it. To share it with everyone, open it in the Instagram app.",
                      "auto": "\n\n🧪 Trial reel: Instagram shares it with everyone if it does well."}.get(st.get("trial"), "")
                TG.send(f"✅ Posted: {episode_title(ep, st)}\n{st.get('ig_url') or ''}{tr}\n\nPin the sources comment and switch on the AI label in the app.")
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
        if rc.get("style_previews", True):               # show the code styles on this very topic while the owner decides
            try:
                start_preview(ep)
            except ApiError as e:
                runner_log(f"{ep}: style previews not started: {e}")
        return ep
    set_style(ep, style)
    return ep


TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
STYLE_LOCK = threading.Lock()


PREVIEW_PROMPT = (
    "Style previews for this new topic, so the owner can see their own story in each drawn-in-code art style before choosing. "
    "Do ONLY this, nothing else: no research, no script, no scenes.json, no style.txt. Read topic.json in the episode folder and "
    "this channel's CHANNEL.md (respect rules for pictures). Pick the one moment that shows what this story is about. Draw it as "
    "ONE scene module for tools/puppet.py at storyboard/code/preview.py (pattern: brand/examples/code-scene-s03.py; rules: the "
    "'drawn in code' section of brand/ART-STYLE.md). Make it read in every look: clear silhouettes with limbs away from the "
    "body, the main figure large (at least a third of the frame height), each figure's body, head and arms on their own layers "
    "at different depths, light-coloured details, a simple backdrop. Then run `python reel.py style_preview <this episode id>` "
    "(it renders the drawing in every code style into storyboard/preview/, and returns once the pictures are done; the moving clips follow on their own in the background, do not wait for them). LOOK at storyboard/preview/code.jpg and "
    "storyboard/preview/shadow.jpg, fix the drawing once if the moment does not read, run the command again, and stop. "
    "Reply with one line saying what moment you drew.")


def style_previews(ep):
    """{style id: url} of the previews drawn from this episode's own topic (tools/style_preview.py)."""
    out = {}
    for p in glob.glob(os.path.join(ROOT, ep, "storyboard", "preview", "*.jpg")):
        sid = os.path.splitext(os.path.basename(p))[0]
        if sid in STYLE_MODES:
            out[sid] = media_url(p) + f"?v={int(os.stat(p).st_mtime)}"
    return out


def style_preview_clips(ep):
    """{style id: url} of the moving previews. A clip older than its picture shows an earlier drawing and is left out."""
    out = {}
    for p in glob.glob(os.path.join(ROOT, ep, "storyboard", "preview", "*.mp4")):
        sid = os.path.splitext(os.path.basename(p))[0]
        jpg = p[:-4] + ".jpg"
        if sid in STYLE_MODES and os.path.isfile(jpg) and os.stat(p).st_mtime >= os.stat(jpg).st_mtime:
            out[sid] = media_url(p) + f"?v={int(os.stat(p).st_mtime)}"
    return out


def start_preview(ep):
    """Ask Claude for one drawing of the topic and render it in every code style. Costs no credits."""
    if any(os.path.isfile(os.path.join(ROOT, ep, "storyboard", s.get("image") or "-")) for s in story_scenes(ep)):
        raise ApiError(409, "The storyboard already exists; previews are for choosing a style before it is made.")
    ctx = chat_ctx(f"style previews · episode folder: {CH_REL}/{ep}/ · stage: topic")
    if not CHAT.send(ep, PREVIEW_PROMPT, ctx, display="Draw this topic in each code style, so I can choose."):
        raise ApiError(409, "Claude is already working on this episode. Try again when it has finished.")
    update_status(ep, lambda st: None, event="style_preview:start")
    return {"ok": True}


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
    if derive(ep)["status"].get("await_style") and CHAT.is_running(ep):
        raise ApiError(409, "Claude is still drawing the style previews for this topic. It takes a few minutes; choose again when they appear.")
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
            if rc.get("enabled") and last != t.date().isoformat() and (t.hour, t.minute) >= (int(hh), int(mm)):
                with open(mark, "w") as f:
                    f.write(t.date().isoformat())
                runner_pick()
            for ep in list_episode_ids():
                x = derive(ep)
                w = x["needs_what"]
                if w in ("choose_style", "approve_storyboard", "review_video", "confirm_voice", "make_clips"):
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
            if cfg.get("enabled", True) and last != t.date().isoformat() and (t.hour, t.minute) >= (int(hh), int(mm)):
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
    TG = telegram_bot.TelegramBot(ROOT, DATA, {"approve": tg_approve, "changes": tg_changes, "log": runner_log,
                                               "title": lambda e: episode_title(e, load_status(e)), "waiting": tg_waiting},
                                  name=CHANNEL_NAME, engine=ENGINE)
    if not a.no_loops:
        threading.Thread(target=daily_instagram, daemon=True).start()
        threading.Thread(target=metrics_sync, daemon=True).start()
        threading.Thread(target=runner_loop, daemon=True).start()
        threading.Thread(target=TG.loop, daemon=True).start()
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
