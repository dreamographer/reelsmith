"""Channels: list them, create one from channel-template/, check the machine's integrations. Used by hub.py and reel.py.

A channel is a folder channels/<slug>/ with its own channel.json, CHANNEL.md (identity and rules), settings.json,
.env (its keys), topics/, brand/ (its own overrides), episodes eNNN-.../ and dashboard-data/. Nothing in it is in git.
"""
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import unicodedata

ENGINE = pathlib.Path(__file__).resolve().parent.parent
CHANNELS = ENGINE / "channels"
TEMPLATE = ENGINE / "channel-template"
FIRST_PORT = 8781

# Languages offered when a channel is made, with the two-letter code the voice service wants. Nobody types the code.
LANGUAGES = {
    "English": "en", "Hindi": "hi", "Malayalam": "ml", "Tamil": "ta", "Telugu": "te", "Kannada": "kn", "Marathi": "mr",
    "Bengali": "bn", "Gujarati": "gu", "Punjabi": "pa", "Urdu": "ur", "Odia": "or", "Assamese": "as", "Nepali": "ne",
    "Sinhala": "si", "Arabic": "ar", "Persian": "fa", "Turkish": "tr", "Spanish": "es", "Portuguese": "pt",
    "French": "fr", "German": "de", "Italian": "it", "Dutch": "nl", "Polish": "pl", "Russian": "ru", "Ukrainian": "uk",
    "Indonesian": "id", "Malay": "ms", "Filipino": "fil", "Vietnamese": "vi", "Thai": "th", "Japanese": "ja",
    "Korean": "ko", "Chinese": "zh", "Swahili": "sw",
}


def language_code(language, given=""):
    """The code for a language name. A code that was given wins; an unknown language gets none (the voice service then
    detects the language from the text, and CHANNEL.md asks the owner to confirm)."""
    if (given or "").strip():
        return given.strip().lower()
    want = (language or "").strip().lower()
    for name, code in LANGUAGES.items():
        if name.lower() == want:
            return code
    return ""


def slugify(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:40] or "channel"


def read(slug):
    try:
        d = json.loads((CHANNELS / slug / "channel.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    d["slug"] = slug
    return d


def all_channels():
    if not CHANNELS.is_dir():
        return []
    out = [read(p.name) for p in sorted(CHANNELS.iterdir()) if (p / "channel.json").is_file()]
    return [c for c in out if c]


def port_free(port):
    with socket.socket() as s:
        if os.name != "nt":                       # as the server does: a port just released is free again at once
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def next_port():
    used = {c.get("port") for c in all_channels()}
    p = FIRST_PORT
    while p in used:
        p += 1
    return p


def create(name, handle="", language="", language_code="", niche="", about=""):
    """New channel folder from the template. Returns its channel.json content."""
    name = (name or "").strip()
    if not name:
        raise ValueError("a channel needs a name")
    slug = slugify(handle.lstrip("@") or name)
    base, k = slug, 2
    while (CHANNELS / slug).exists():
        slug, k = f"{base}-{k}", k + 1
    d = CHANNELS / slug
    shutil.copytree(TEMPLATE, d)
    language_code_for = globals()["language_code"](language.strip() or "English", language_code)
    info = {"name": name, "handle": handle.strip(), "language": language.strip() or "English",
            "language_code": language_code_for, "niche": niche.strip(), "about": about.strip(),
            "port": next_port(), "autostart": True, "setup": "draft",
            "created_at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
    (d / "channel.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    md = (d / "CHANNEL.md").read_text(encoding="utf-8")
    for k_, v in (("{{NAME}}", name), ("{{HANDLE}}", handle or "(not set)"), ("{{LANGUAGE}}", info["language"]),
                  ("{{LANGUAGE_CODE}}", info["language_code"] or "not in the list: ASK the owner and write the code into channel.json"), ("{{NICHE}}", niche or "(not set)"), ("{{ABOUT}}", about or "(not set)")):
        md = md.replace(k_, v)
    (d / "CHANNEL.md").write_text(md, encoding="utf-8")
    if (d / "env.example").exists():
        shutil.copy(d / "env.example", d / ".env")
    info["slug"] = slug
    return info


def env_has(path, key):
    """True when KEY=<something> is in an env file. The value is never returned."""
    try:
        for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip().startswith(key + "=") and line.split("=", 1)[1].strip().strip('"').strip("'"):
                return True
    except OSError:
        pass
    return False


def doctor(slug=None):
    """What is installed and connected on this machine. Booleans and short hints only; no key is ever shown."""
    def which(n):
        return bool(shutil.which(n))
    moda = False
    if which("moda"):
        try:
            r = subprocess.run([shutil.which("moda"), "account", "status", "--json"], capture_output=True, text=True, timeout=25)
            moda = bool(json.loads(r.stdout or "{}").get("ok"))
        except (subprocess.TimeoutExpired, ValueError, OSError):
            moda = False
    try:
        import importlib.util as iu
        libs = all(iu.find_spec(m) for m in ("numpy", "PIL", "scipy", "elevenlabs", "dotenv"))
    except Exception:
        libs = False
    chrome = True
    try:
        os.environ.setdefault("REELSMITH_CHANNEL", slug or "")
        import _paths
        _paths.chrome()
    except SystemExit:
        chrome = False
    except Exception:
        chrome = False
    ch = CHANNELS / slug if slug else None
    has = lambda k: env_has(ENGINE / ".env", k) or bool(ch and env_has(ch / ".env", k))
    checks = [
        ("python libraries", libs, "run: python start.py   (it installs them into .venv)", True),
        ("ffmpeg", which("ffmpeg") and which("ffprobe"), "install ffmpeg and make sure it is on PATH", True),
        ("Chrome / Chromium / Edge", chrome, "install one, or set CHROME_PATH in .env (captions are rendered with it)", True),
        ("Claude Code CLI", which("claude"), "install Claude Code and log in; the dashboard chat and the daily runner use it", True),
        ("node + npx", which("node") and which("npx"), "install Node.js 20+ (only for the old explainer render)", False),
        ("Moda CLI, logged in", moda, "install the moda CLI and log in: needed for image styles and AI clips. Code-only styles work without it", False),
        ("ELEVENLABS_API_KEY", has("ELEVENLABS_API_KEY"), "put it in .env: needed for the narration voice", True),
    ]
    out = [{"name": n, "ok": bool(ok), "hint": h, "required": req} for n, ok, h, req in checks]
    return out + (channel_checks(slug) if slug else [])


def channel_checks(slug):
    """One channel's own keys: set or not set. They live in channels/<slug>/.env (a shared .env value also counts)."""
    ch = CHANNELS / slug
    has = lambda k: env_has(ch / ".env", k) or env_has(ENGINE / ".env", k)
    where = f"channels/{slug}/.env"
    checks = [
        ("Instagram token (IG_TOKEN)", has("IG_TOKEN"), f"put it in {where}: needed to post and to pull view counts"),
        ("Instagram account id (IG_USER_ID)", has("IG_USER_ID"), f"put it in {where}: the numeric id of the channel's account"),
        ("cloudflared", bool(shutil.which("cloudflared")), "install Cloudflare's cloudflared (free, no account): needed to post from this computer"),
        ("Telegram bot (TELEGRAM_BOT_TOKEN)", has("TELEGRAM_BOT_TOKEN"), f"put it in {where}: approve storyboards and videos from the phone"),
    ]
    return [{"name": n, "ok": bool(ok), "hint": h, "required": False} for n, ok, h in checks]
