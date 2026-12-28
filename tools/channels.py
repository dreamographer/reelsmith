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


def env_number(path, key):
    """True when KEY is set and its value is digits only. The value is never returned."""
    try:
        for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip().startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'").isdigit()
    except OSError:
        pass
    return False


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
        ("libs", "Python libraries", libs, "run: python start.py   (it installs them into .venv)", True),
        ("ffmpeg", "ffmpeg", which("ffmpeg") and which("ffprobe"), "install ffmpeg and make sure it is on PATH", True),
        ("chrome", "Chrome / Chromium / Edge", chrome, "install one, or set CHROME_PATH in .env (captions are rendered with it)", True),
        ("claude", "Claude Code", which("claude"), "install Claude Code and log in; the dashboard chat and the daily runner use it", True),
        ("node", "Node.js", which("node") and which("npx"), "install Node.js 20+ (only for the old explainer render)", False),
        ("moda", "Moda, logged in", moda, "needed for image styles and AI clips. Code-only styles work without it", False),
        ("lemo", "Film-style library", (ENGINE / "vendor" / "lemo-opuscar" / "node_modules" / "playwright-core").is_dir(),
         "14 more all-code art styles; optional", False),
        ("blender", "Blender", _blender("ready"), "the realistic 3D art style; optional", False),
        ("blender_mcp", "Blender connected to Claude", _blender("mcp_ready"), "lets Claude look at its 3D scenes while it builds them; optional", False),
        ("blender_people", "People for the Blender style", _blender("people_ready"), "characters with real-looking faces in the 3D style; optional", False),
        ("elevenlabs", "ElevenLabs key", has("ELEVENLABS_API_KEY"), "needed for the narration voice", True),
    ]
    return [_check(*c) for c in checks] + (channel_checks(slug) if slug else [])


def _blender(what):
    try:
        import blender
        return getattr(blender, what)()
    except Exception:
        return False


def _check(gid, name, ok, hint, required):
    """One line of a check list. Its guide must exist: a key or tool without instructions cannot be listed."""
    from guides import GUIDES
    g = GUIDES[gid]
    return {"id": gid, "name": name, "ok": bool(ok), "hint": hint, "required": required,
            "guide": {"why": g["why"], "time": g.get("time", ""), "steps": g["steps"], "key": g.get("key"),
                      "scope": g.get("scope"), "test": g.get("test"), "after": g.get("after", "")}}


def funnel_ok():
    """True when Tailscale Funnel is switched on for this computer (tools/ig_publish.py then posts through it)."""
    try:
        import _paths
        return bool(_paths.funnel_host())
    except Exception:
        return False


def channel_checks(slug):
    """One channel's own keys: set or not set. They live in channels/<slug>/.env (a shared .env value also counts)."""
    ch = CHANNELS / slug
    has = lambda k: env_has(ch / ".env", k) or env_has(ENGINE / ".env", k)
    checks = [
        ("ig_token", "Instagram token", has("IG_TOKEN"), "needed to post and to pull view counts"),
        ("ig_user_id", "Instagram account id", env_number(ch / ".env", "IG_USER_ID") or (not env_has(ch / ".env", "IG_USER_ID") and env_number(ENGINE / ".env", "IG_USER_ID")),
         "must be the account's number, not its name: press Test on the Instagram token and it is saved for you"
         if has("IG_USER_ID") else "found for you when you test the token"),
        ("cloudflared", "cloudflared", bool(shutil.which("cloudflared")), "free, no account: needed to post from this computer when Tailscale Funnel is not set up"),
        ("funnel", "Tailscale Funnel", funnel_ok(), "optional: a steadier posting link than cloudflared"),
        ("telegram", "Telegram bot", has("TELEGRAM_BOT_TOKEN"), "approve storyboards and videos from the phone"),
    ]
    return [_check(gid, n, ok, h, False) for gid, n, ok, h in checks]


# Keys the home page may save, and where each lives. Nothing else can be written through it.
SAVABLE = {"ELEVENLABS_API_KEY": "shared", "IG_TOKEN": "channel", "IG_USER_ID": "channel", "TELEGRAM_BOT_TOKEN": "channel"}


def env_set(key, value, slug=None):
    """Save KEY=value in the right .env (the channel's, or the shared one). Other lines are kept as they are.
    The value is never returned or logged."""
    if key not in SAVABLE:
        raise ValueError("this key cannot be saved from here")
    value = (value or "").strip().strip('"').strip("'")
    if not value or len(value) > 800 or any(c in value for c in "\r\n\0 \t#"):
        raise ValueError("That does not look like a key: it must be one line with no spaces. Copy it again.")
    if key == "IG_USER_ID" and not value.isdigit():
        raise ValueError("The account id is a number only.")
    if SAVABLE[key] == "channel":
        if not slug or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug) or not (CHANNELS / slug / "channel.json").is_file():
            raise ValueError("unknown channel")
        path = CHANNELS / slug / ".env"
    else:
        path = ENGINE / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    done = False
    for n, line in enumerate(lines):
        if line.strip().startswith(key + "=") or line.strip().lstrip("#").strip().startswith(key + "="):
            if not done:
                lines[n] = f"{key}={value}"
                done = True
            elif line.strip().startswith(key + "="):
                lines[n] = "# " + key + "= (an older line, replaced above)"
    if not done:
        lines.append(f"{key}={value}")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    return True


def key_test(what, slug=None):
    """Run tools/key_check.py for one service. Read-only. On a working Instagram token the account id is saved too."""
    import sys
    if what not in ("elevenlabs", "instagram", "telegram"):
        raise ValueError("unknown test")
    if slug and not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        raise ValueError("unknown channel")
    if what != "elevenlabs" and (not slug or not (CHANNELS / slug / "channel.json").is_file()):
        raise ValueError("unknown channel")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    for k in SAVABLE:                              # test what is in the files now, not what this process started with
        env.pop(k, None)
    if slug:
        env["REELSMITH_CHANNEL"] = slug
    else:
        env.pop("REELSMITH_CHANNEL", None)
    try:
        r = subprocess.run([sys.executable, str(ENGINE / "tools" / "key_check.py"), what], capture_output=True, text=True,
                           timeout=90, env=env, cwd=str(ENGINE))
        out = json.loads((r.stdout or "").strip().splitlines()[-1])
    except (subprocess.TimeoutExpired, ValueError, IndexError, OSError):
        return {"ok": False, "detail": "The test did not finish. Try again in a moment."}
    if what == "instagram" and out.get("ok") and str(out.get("id") or "").isdigit() and not env_number(CHANNELS / slug / ".env", "IG_USER_ID"):
        env_set("IG_USER_ID", str(out["id"]), slug)
        out["detail"] += " The account id was saved for you."
    return {"ok": bool(out.get("ok")), "detail": out.get("detail", "")}
