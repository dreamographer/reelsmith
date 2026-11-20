#!/usr/bin/env python3
"""Reelsmith home page: the list of channels, a form to add one, and the processes behind them.

Normally started by start.py. usage: python hub.py [--port 8780] [--no-browser] [--no-autostart]
Every channel gets its own dashboard process (dashboard/server.py --channel <slug>) on its own port, so channels
never share state: own runner, own Telegram bot, own jobs. The hub starts them, watches them and stops them on exit.
Python standard library only.
"""
import argparse
import atexit
import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENGINE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ENGINE, "tools"))
import channels  # noqa: E402
import lan  # noqa: E402

PROCS = {}            # slug -> Popen
LOCK = threading.Lock()
HUB_URL = "http://127.0.0.1:8780"
LAN = False           # python start.py --lan: other devices on the same Wi-Fi may open it, with the pass code
PORT = 8780
LOGS = os.path.join(ENGINE, ".cache", "logs")


def url_of(c):
    return f"http://127.0.0.1:{c.get('port')}"


def alive(c):
    try:
        with urllib.request.urlopen(url_of(c) + "/api/ping", timeout=2.5) as r:
            return json.load(r).get("slug") == c["slug"]
    except Exception:
        return False


def start(slug):
    c = channels.read(slug)
    if not c:
        raise ValueError(f"no channel {slug!r}")
    with LOCK:
        p = PROCS.get(slug)
        if (p and p.poll() is None) or alive(c):
            return c
        for _ in range(24):                           # a dashboard that is just stopping needs a moment to let go
            if channels.port_free(c["port"]):
                break
            time.sleep(0.5)
        if not channels.port_free(c["port"]):
            raise RuntimeError(f"port {c['port']} is in use by something else; change \"port\" in channels/{slug}/channel.json")
        os.makedirs(LOGS, exist_ok=True)
        log = open(os.path.join(LOGS, f"{slug}.log"), "a", encoding="utf-8")
        env = dict(os.environ, REELSMITH_HUB_URL=HUB_URL, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        PROCS[slug] = subprocess.Popen([sys.executable, os.path.join(ENGINE, "dashboard", "server.py"), "--channel", slug,
                                        "--port", str(c["port"])] + (["--host", "0.0.0.0"] if LAN else []), cwd=ENGINE, env=env, stdout=log, stderr=subprocess.STDOUT,
                                       stdin=subprocess.DEVNULL)
    for _ in range(40):
        if alive(c):
            break
        time.sleep(0.25)
    return c


def stop(slug):
    with LOCK:
        p = PROCS.pop(slug, None)
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()


def summary(c):
    out = {k: c.get(k) for k in ("slug", "name", "handle", "language", "niche", "port", "setup")}
    out["url"] = url_of(c)
    out["running"] = alive(c)
    out["needs"], out["episodes"], out["posted"] = 0, 0, 0
    if out["running"]:
        try:
            with urllib.request.urlopen(url_of(c) + "/api/episodes", timeout=4) as r:
                eps = [e for e in json.load(r) if not e.get("archived")]
            out["episodes"] = len(eps)
            out["needs"] = sum(1 for e in eps if e.get("needs_you"))
            out["posted"] = sum(1 for e in eps if e.get("stage") == "posted")
        except Exception:
            pass
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "ReelsmithHub/1.0"

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path.split("?")[0]
        if lan.guard(self, "GET", path):
            return
        try:
            if path == "/api/lan":                    # the pass code is told to this computer only
                local = lan.is_local(self)
                return self.send(200, {"on": LAN, "local": local, "urls": lan.addresses(PORT) if LAN else [],
                                       "code": lan.shown() if LAN and local else None})
            if path in ("/", "/index.html"):
                with open(os.path.join(ENGINE, "hub", "index.html"), "rb") as f:
                    return self.send(200, f.read(), "text/html; charset=utf-8")
            if path == "/static/style.css":           # one stylesheet shared with the channel dashboards
                with open(os.path.join(ENGINE, "dashboard", "static", "style.css"), "rb") as f:
                    return self.send(200, f.read(), "text/css; charset=utf-8")
            if path.startswith("/engine/fonts/"):
                name = os.path.basename(path)
                fp = os.path.join(ENGINE, "brand", "fonts", name)
                if name.endswith(".ttf") and os.path.isfile(fp):
                    with open(fp, "rb") as f:
                        return self.send(200, f.read(), "font/ttf")
                return self.send(404, {"error": "not found"})
            if path == "/api/channels":
                return self.send(200, [summary(c) for c in channels.all_channels()])
            if path == "/api/languages":
                return self.send(200, sorted(channels.LANGUAGES))
            if path == "/api/doctor":
                return self.send(200, channels.doctor())
            if path == "/api/keys":                   # per channel: which of its own keys are set (never the values)
                return self.send(200, [{"slug": c["slug"], "name": c.get("name"), "file": f"channels/{c['slug']}/.env",
                                        "checks": channels.channel_checks(c["slug"])} for c in channels.all_channels()])
            self.send(404, {"error": "not found"})
        except Exception as e:
            self.send(500, {"error": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        if lan.guard(self, "POST", self.path.split("?")[0]):
            return
        path = self.path.split("?")[0].strip("/").split("/")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            if path == ["api", "shutdown"]:            # python start.py --stop / --restart
                self.send(200, {"ok": True})
                threading.Thread(target=lambda: (time.sleep(0.3), os.kill(os.getpid(), signal.SIGTERM)), daemon=True).start()
                return
            if path == ["api", "keys", "set"]:        # the value goes into the .env file and is never sent back
                channels.env_set(str(body.get("key", "")), str(body.get("value", "")), body.get("slug") or None)
                return self.send(200, {"ok": True})
            if path == ["api", "keys", "test"]:
                return self.send(200, channels.key_test(str(body.get("what", "")), body.get("slug") or None))
            if path == ["api", "channels"]:
                c = channels.create(body.get("name", ""), body.get("handle", ""), body.get("language", ""),
                                    body.get("language_code", ""), body.get("niche", ""), body.get("about", ""))
                start(c["slug"])
                return self.send(200, summary(channels.read(c["slug"])))
            if len(path) == 4 and path[:2] == ["api", "channels"] and path[3] in ("start", "stop"):
                (start if path[3] == "start" else stop)(path[2])
                return self.send(200, summary(channels.read(path[2])))
            self.send(404, {"error": "not found"})
        except (ValueError, RuntimeError) as e:
            self.send(400, {"error": str(e)})
        except Exception as e:
            self.send(500, {"error": f"{type(e).__name__}: {e}"})


def main():
    global HUB_URL
    ap = argparse.ArgumentParser(description="Reelsmith home page")
    ap.add_argument("--port", type=int, default=8780)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-autostart", action="store_true", help="do not start the channel dashboards")
    ap.add_argument("--lan", action="store_true", help="let other devices on the same Wi-Fi open it, with the pass code")
    a = ap.parse_args()
    global LAN, PORT
    LAN, PORT = a.lan, a.port
    HUB_URL = f"http://127.0.0.1:{a.port}"
    srv = ThreadingHTTPServer(("0.0.0.0" if LAN else "127.0.0.1", a.port), Handler)
    srv.daemon_threads = True
    if not a.no_autostart:
        for c in channels.all_channels():
            if c.get("autostart", True):
                try:
                    start(c["slug"])
                    print(f"  {c.get('name')}: {url_of(c)}", flush=True)
                except Exception as e:
                    print(f"  {c.get('name')}: not started ({e})", flush=True)
    def stop_all(*_):
        for slug in list(PROCS):
            stop(slug)

    def on_term(*_):                              # a plain "kill" must also stop the channel dashboards
        raise KeyboardInterrupt
    atexit.register(stop_all)
    for sig in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, sig):
            signal.signal(getattr(signal, sig), on_term)
    print(f"Reelsmith: {HUB_URL}   (Ctrl-C to stop everything)", flush=True)
    if LAN:
        lan.code()
        print("On the same Wi-Fi: " + "  or  ".join(lan.addresses(a.port)) +
              "   (the pass code is on the home page of this computer, under \"Open on your phone\")", flush=True)
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(HUB_URL)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_all()
        srv.server_close()


if __name__ == "__main__":
    main()
