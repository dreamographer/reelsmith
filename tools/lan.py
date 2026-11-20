"""Open the home page and the channel dashboards to other devices on the same Wi-Fi, behind a pass code.

Off by default: everything listens on this computer only. `python start.py --lan` makes the home page and every
channel dashboard listen on the network. A request from this computer itself is trusted as before. A request from
any other device must first enter the pass code (kept in .cache/lan-code, shown on the home page of this computer
only); it then gets a cookie that lasts 30 days. Saving keys and stopping Reelsmith stay possible on this computer
only, because the connection is plain http and a key would cross the Wi-Fi unencrypted.

Used by hub.py and dashboard/server.py: call guard(handler, method, path) first; True means it has answered.
Python standard library only.
"""
import hashlib
import hmac
import html
import ipaddress
import os
import secrets
import socket
import threading
import time
import urllib.parse

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ENGINE, ".cache", "lan-code")
COOKIE = "rs_lan"
LOCAL_ONLY = ("/api/keys/set", "/api/shutdown")      # never from another device
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"         # no 0/O, 1/I/L
_fails = {}                                          # ip -> [count, locked until]
_lock = threading.Lock()


def is_local(h):
    try:
        return ipaddress.ip_address(h.client_address[0].split("%")[0]).is_loopback
    except ValueError:
        return False


def code():
    """The pass code, made on first use. Delete .cache/lan-code to get a new one (every device must sign in again)."""
    try:
        with open(FILE, encoding="utf-8") as f:
            c = f.read().strip()
        if len(c) == 8:
            return c
    except OSError:
        pass
    c = "".join(secrets.choice(ALPHABET) for _ in range(8))
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    fd = os.open(FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(c)
    return c


def shown(c=None):
    c = c or code()
    return c[:4] + "-" + c[4:]


def _token():
    return hashlib.sha256(("reelsmith-lan:" + code()).encode()).hexdigest()


def _cookie(h):
    for part in (h.headers.get("Cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE:
            return v
    return ""


def authed(h):
    return is_local(h) or hmac.compare_digest(_cookie(h), _token())


def _host(value):
    try:
        return (urllib.parse.urlparse(value if "//" in value else "//" + value).hostname or "").lower()
    except ValueError:
        return ""


def origin_ok(h):
    """A POST must come from our own pages: this computer's address, or (other devices) the address they opened."""
    o = h.headers.get("Origin")
    if not o:
        return True
    if _host(o) in ("127.0.0.1", "localhost", "::1"):
        return True
    return not is_local(h) and _host(o) == _host(h.headers.get("Host") or "")


def addresses(port):
    """Addresses another device on the same Wi-Fi can open: the computer's local name and its network number."""
    out = []
    name = socket.gethostname().split(".")[0]
    if name and name != "localhost":
        out.append(f"http://{name}.local:{port}")
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))                  # nothing is sent; this only asks which network card would be used
        ip = s.getsockname()[0]
        s.close()
        if not ipaddress.ip_address(ip).is_loopback:
            out.append(f"http://{ip}:{port}")
    except OSError:
        pass
    return out


def _reply(h, status, body, ctype="text/html; charset=utf-8", headers=()):
    data = body.encode("utf-8")
    h.send_response(status)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(data)))
    h.send_header("Cache-Control", "no-store")
    for k, v in headers:
        h.send_header(k, v)
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(data)
    h.close_connection = True


def _page(msg=""):
    note = f'<p class="err" role="alert">{html.escape(msg)}</p>' if msg else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Reelsmith</title>
<style>
:root {{ color-scheme: light dark; --bg: #f6f3ee; --ink: #1c1a17; --mute: #6b655c; --line: #cfc8bc; --go: #1c1a17; --go-ink: #f6f3ee; --err: #a3321f; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg: #151412; --ink: #ece7de; --mute: #a39c90; --line: #3a3732; --go: #ece7de; --go-ink: #151412; --err: #ff9d8a; }} }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px 16px; background: var(--bg); color: var(--ink);
  font: 17px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }}
form {{ width: 100%; max-width: 360px; }}
h1 {{ font-size: 26px; line-height: 1.2; margin: 0 0 8px; }}
p {{ margin: 0 0 20px; color: var(--mute); }}
.err {{ color: var(--err); }}
label {{ display: block; font-size: 15px; margin-bottom: 6px; }}
input {{ width: 100%; padding: 14px; font: 600 22px/1 ui-monospace, Menlo, monospace; letter-spacing: 0.12em; text-transform: uppercase;
  color: var(--ink); background: transparent; border: 1.5px solid var(--line); border-radius: 10px; }}
input:focus-visible, button:focus-visible {{ outline: 3px solid var(--ink); outline-offset: 2px; }}
button {{ width: 100%; margin-top: 14px; padding: 14px; font: 600 17px/1 inherit; color: var(--go-ink); background: var(--go); border: 0; border-radius: 10px; }}
</style></head><body>
<form method="post" action="/lan/login">
<h1>Reelsmith</h1>
<p>Enter the pass code. It is on the Reelsmith home page of the computer that runs it, under "Open on your phone".</p>
{note}
<label for="code">Pass code</label>
<input id="code" name="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="12" required autofocus>
<button type="submit">Open the dashboard</button>
</form></body></html>"""


def _login(h):
    ip = h.client_address[0]
    now = time.time()
    with _lock:
        n, until = _fails.get(ip, [0, 0])
    if now < until:
        return _reply(h, 429, _page(f"Too many wrong tries. Wait {int(until - now) + 1} seconds and try again."))
    try:
        size = min(int(h.headers.get("Content-Length") or 0), 400)
    except ValueError:
        size = 0
    form = urllib.parse.parse_qs(h.rfile.read(size).decode("utf-8", "replace")) if size else {}
    given = "".join(ch for ch in (form.get("code") or [""])[0].upper() if ch.isalnum())
    if hmac.compare_digest(given.encode(), code().encode()):
        with _lock:
            _fails.pop(ip, None)
        return _reply(h, 303, "", headers=[("Location", "/"),
                                           ("Set-Cookie", f"{COOKIE}={_token()}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax")])
    time.sleep(0.6)
    with _lock:
        n += 1
        _fails[ip] = [n, now + (60 * (n - 4) if n >= 5 else 0)]      # 5th wrong try: wait 1 minute, then longer each time
    return _reply(h, 401, _page("That code is not right. Check it on the computer and try again."))


def guard(h, method, path):
    """Call first in every request. True: the request has been answered here (sign-in page, refusal)."""
    if method == "POST" and not origin_ok(h):
        _reply(h, 403, '{"error": "This request did not come from a Reelsmith page."}', "application/json; charset=utf-8")
        return True
    if is_local(h):
        return False
    if path == "/lan/login" and method == "POST":
        _login(h)
        return True
    if not authed(h):
        if method == "GET" and not path.startswith(("/api/", "/media/", "/engine/", "/static/", "/lemo-poster/")):
            _reply(h, 200, _page())
        else:
            _reply(h, 401, '{"error": "Sign in first: open this address in the browser and enter the pass code."}',
                   "application/json; charset=utf-8")
        return True
    if path.rstrip("/") in LOCAL_ONLY:
        _reply(h, 403, '{"error": "For safety this can only be done on the computer that runs Reelsmith, not from another device."}',
               "application/json; charset=utf-8")
        return True
    return False
