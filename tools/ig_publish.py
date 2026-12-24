"""Publish the next approved reel to the channel's Instagram account: at most one post per day.

usage: python tools/ig_publish.py [--dry] [--auto] [--episode eNNN-slug [--manual]]
  --dry      show what would be posted, post nothing
  --auto     the daily scheduled run: posts only if nothing was posted today and logs to
             dashboard-data/publish.log
  --episode  post this episode instead of the next in the queue (still needs an approved video)
  --manual   the dashboard Publish button: the owner clicked, so skip the 1-per-day limit and publish.hold

Only reels the owner approved are ever posted: status.json video_review.state == "approved", not rejected,
not posted, not on hold (status.publish.hold = true). The daily run also skips a reel the owner scheduled for a set
time (status.publish.scheduled_at): the dashboard posts that one with --manual when its time comes. Queue order: a `today` item whose post_by has not passed
first (earliest post_by), then settings.json publish.queue order if set, then episode number.
Posts: final_video (the -ig.mp4) + caption.txt as the caption, then first-comment.txt as the first comment.
The video is offered to Instagram through Tailscale Funnel when this computer has it switched on (a fixed public name),
else through a temporary Cloudflare quick tunnel (needs the `cloudflared` program). Then it sets posted_at and ig_url,
adds history "posted:api", and runs tools/cleanup.py like the dashboard does.
Trial reels: status.json publish.trial of the episode, else settings.json publish.trial of the channel: "off" (a normal
reel), "manual" (a trial reel shown to non-followers only; the owner shares it with everyone in the Instagram app) or
"auto" (a trial reel that Instagram shares with everyone by itself if it does well). It can only be chosen before
posting. If Instagram refuses the trial, nothing is posted: it never falls back to a normal reel.
Token: IG_TOKEN and IG_USER_ID in the channel .env (needs instagram_content_publish and
instagram_manage_comments). Never printed.
"""
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, funnel_host, load_env, thumb, trash  # noqa: F401
load_env()
API = "https://graph.facebook.com/v27.0"
RUPLOAD = "https://rupload.facebook.com/ig-api-upload/v27.0"
IG_ID = os.environ.get("IG_USER_ID", "")   # the channel's Instagram account id, in the channel .env
IST = dt.datetime.now().astimezone().tzinfo   # this computer's time zone
LOG = ROOT / "dashboard-data" / "publish.log"


def log(msg):
    line = f"{dt.datetime.now(IST).isoformat(timespec='seconds')} {msg}"
    print(line)
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a") as f:
        f.write(line + "\n")


def call(method, path, data=None, base=API, headers=None, body=None):
    url = f"{base}/{path}"
    hdr = {"Authorization": f"OAuth {os.environ['IG_TOKEN']}", **(headers or {})}
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method=method, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            j = json.loads(raw)
            err = j.get("error") or j.get("debug_info") or {}
        except Exception:
            err = {"message": raw[:300].decode("utf-8", "replace")}
        raise RuntimeError(f"HTTP {e.code}: {err.get('message', 'error')} ({err.get('type') or ''} code {err.get('code')}, "
                           f"subcode {err.get('error_subcode')})") from None


def load(ep):
    return json.loads((ROOT / ep / "status.json").read_text())


def resolve_account():
    """IG_USER_ID must be the account's number. If the file holds the handle instead (a common slip), look the number
    up from the token (read-only) so posting still works, and say so."""
    global IG_ID
    if IG_ID.isdigit():
        return True
    want = IG_ID.lstrip("@").lower()
    try:
        accts = call("GET", "me/assigned_instagram_accounts?fields=id,username").get("data", [])
    except RuntimeError as e:
        log(f"IG_USER_ID is not a number and the account could not be looked up ({e}). Open the home page, "
            "Instagram token, and press Test: it saves the right number.")
        return False
    hit = next((a for a in accts if (a.get("username") or "").lower() == want), accts[0] if accts else None)
    if not hit:
        log("IG_USER_ID is not a number and no Instagram account is assigned to this token. Home page, Instagram token: follow step 7.")
        return False
    log(f"IG_USER_ID holds a name, not the account number; using the number of @{hit.get('username')} for this run. "
        "To fix it for good: home page, Instagram token, press Test.")
    IG_ID = hit["id"]
    return True


TRIAL = {"manual": "MANUAL", "auto": "SS_PERFORMANCE"}       # our word -> Instagram's graduation_strategy


def trial_mode(st):
    """"off", "manual" or "auto": the episode's own choice, else the channel's default."""
    v = (st.get("publish") or {}).get("trial")
    if v is None:
        try:
            v = json.loads((ROOT / "settings.json").read_text()).get("publish", {}).get("trial")
        except (OSError, ValueError):
            v = None
    return v if v in TRIAL else "off"


def save(ep, st):
    p = ROOT / ep / "status.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2))
    tmp.replace(p)


def eligible(ep, manual=False):
    """Return (ok, reason)."""
    try:
        st = load(ep)
    except FileNotFoundError:
        return False, "no status.json"
    if st.get("posted_at"):
        return False, "already posted"
    if st.get("rejected"):
        return False, "rejected"
    if (st.get("video_review") or {}).get("state") != "approved":
        return False, "video not approved"
    if (st.get("publish") or {}).get("hold") and not manual:
        return False, "on hold"
    if (st.get("publish") or {}).get("scheduled_at") and not manual:
        return False, f"scheduled for {st['publish']['scheduled_at']} (the dashboard posts it then)"
    vid = st.get("final_video")
    if not vid or not (ROOT / ep / vid).is_file():
        return False, "final video file missing"
    if not (ROOT / ep / "caption.txt").is_file():
        return False, "caption.txt missing"
    n = len((ROOT / ep / "caption.txt").read_text(encoding="utf-8").strip())
    if n > 2200:
        return False, f"caption.txt is {n} characters; Instagram allows 2,200"
    return True, "ready"


def queue():
    eps = sorted(p.parent.name for p in ROOT.glob("e[0-9][0-9][0-9]-*/status.json"))
    ready = [e for e in eps if eligible(e)[0]]
    try:
        order = json.loads((ROOT / "settings.json").read_text()).get("publish", {}).get("queue") or []
    except Exception:
        order = []
    today = dt.datetime.now(IST).date().isoformat()

    def key(e):
        t = json.loads((ROOT / e / "topic.json").read_text()) if (ROOT / e / "topic.json").exists() else {}
        pb = t.get("post_by")
        urgent = 0 if (pb and pb >= today) else 1
        return (urgent, pb or "9999", order.index(e) if e in order else len(order), e)
    return sorted(ready, key=key)


def posted_today():
    today = dt.datetime.now(IST).date()
    for p in ROOT.glob("e[0-9][0-9][0-9]-*/status.json"):
        pa = json.loads(p.read_text()).get("posted_at")
        if pa and dt.datetime.fromisoformat(pa).astimezone(IST).date() == today:
            return p.parent.name
    return None


CLOUDFLARED = exe("cloudflared")


class TempLink:
    """Serve ONE file at a random path on a public link, so Instagram can fetch it by URL. (Instagram's
    direct/resumable upload fails with ProcessingFailedError for reels over ~40 s; fetching by video_url works.)
    The link is Tailscale Funnel when this computer has it switched on (its fixed name needs no new DNS record, owner,
    15 Dec 2026: Cloudflare quick tunnels started failing with 429 and names that never resolved), else a temporary
    Cloudflare quick tunnel. Only the one random path answers; the link closes as soon as publishing ends."""

    def __init__(self, path):
        import http.server
        import secrets
        import shutil as _sh
        import tempfile
        import threading
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="iglink-"))
        self.name = secrets.token_urlsafe(24) + ".mp4"
        try:
            (self.dir / self.name).symlink_to(pathlib.Path(path).resolve())
        except OSError:                          # Windows without the symlink right: use a copy
            _sh.copyfile(path, self.dir / self.name)
        d = str(self.dir)

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **k):
                super().__init__(*a, directory=d, **k)

            def list_directory(self, path):  # never list
                self.send_error(404)

            def log_message(self, *a):
                pass
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.proc, self.via = None, ""
        try:
            host = funnel_host()
            if host:
                try:
                    self._funnel(host)
                    self.via = "Tailscale Funnel"
                    return
                except RuntimeError as e:
                    self._stop()
                    log(f"Tailscale Funnel link did not work ({e}); trying a Cloudflare link")
            self._cloudflare()
            self.via = "Cloudflare"
        except Exception:
            self.close()
            raise

    def _funnel(self, host):
        # Foreground `tailscale funnel`: the public route exists only while this process runs, and is removed when it
        # stops. Needs Funnel switched on for this machine and this user as Tailscale operator. One machine has one Funnel
        # address: a lock keeps a second channel publishing at the same time from replacing the first one's route.
        try:
            import fcntl
            (ENGINE / ".cache").mkdir(exist_ok=True)
            self.lock = open(ENGINE / ".cache" / "funnel.lock", "w")
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            pass
        except OSError:
            raise RuntimeError("another channel is publishing through it right now") from None
        self.proc = subprocess.Popen([exe("tailscale"), "funnel", f"http://127.0.0.1:{self.port}"],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self._drain()
        self.url = f"https://{host}/{self.name}"
        self._wait_public(host, tries=20)

    def _cloudflare(self):
        self.proc = subprocess.Popen([CLOUDFLARED, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.port}"],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        base = None
        t0 = time.time()
        import re
        while time.time() - t0 < 60 and base is None:
            line = self.proc.stdout.readline()
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line or "")
            if m and not m.group(0).startswith("https://api."):
                base = m.group(0)
        if not base:
            raise RuntimeError("cloudflared tunnel did not start")
        self._drain()
        self.url = f"{base}/{self.name}"
        self._wait_public(base.split("//", 1)[1], tries=45)

    def _drain(self):
        import threading
        p = self.proc
        threading.Thread(target=lambda: [None for _ in p.stdout], daemon=True).start()

    def _wait_public(self, host, tries):
        # Readiness: this computer's own DNS can lag (negative cache) behind public DNS for a new hostname, and on a
        # Tailscale machine its own DNS answers with the private tailnet route. Instagram resolves through public DNS:
        # ask Cloudflare's DoH for the address, then fetch through it.
        for _ in range(tries):
            if self.proc.poll() is not None:
                raise RuntimeError(f"{pathlib.Path(self.proc.args[0]).name} stopped")
            try:
                q = urllib.request.Request(f"https://cloudflare-dns.com/dns-query?name={host}&type=A",
                                           headers={"accept": "application/dns-json"})
                ips = [x["data"] for x in json.load(urllib.request.urlopen(q, timeout=10)).get("Answer", []) if x.get("type") == 1]
                if ips:
                    r = subprocess.run([exe("curl"), "-s", "-o", os.devnull, "-w", "%{http_code}", "-m", "15", "-I",
                                        "--resolve", f"{host}:443:{ips[0]}", self.url], capture_output=True, text=True)
                    if r.stdout.strip() == "200":
                        return
            except Exception:
                pass
            time.sleep(2)
        raise RuntimeError("tunnel link did not become reachable")

    def _stop(self):
        p, self.proc = self.proc, None
        if p is not None:
            try:
                p.terminate()
                p.wait(timeout=10)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        lock, self.lock = getattr(self, "lock", None), None
        if lock:
            lock.close()          # closing the file releases the lock

    def close(self):
        self._stop()
        try:
            self.httpd.shutdown()
        except Exception:
            pass
        import shutil as _sh
        _sh.rmtree(self.dir, ignore_errors=True)


def video_kbps(src):
    """9 Mbps, or less for a long video so that the file stays under Instagram's 300 MB (uploaded videos can be minutes long)."""
    r = subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                       capture_output=True, text=True)
    try:
        return max(1000, min(9000, int(270 * 8000 / float(r.stdout.strip()) - 192)))
    except (ValueError, ZeroDivisionError):
        return 9000


def publish(ep):
    st = load(ep)
    src = ROOT / ep / st["final_video"]
    # Instagram-compliant copy (error 2207077 = Meta fetched the file but rejected its encoding): H.264 High, closed
    # GOP every 2 s, constant 30 fps, ~9 Mbps, yuv420p, AAC 48 kHz stereo, moov at the start, no edit lists.
    video = ROOT / "dashboard-data" / f"ig-upload-{ep}.mp4"
    rate = video_kbps(src)
    log(f"{ep}: preparing the Instagram copy")
    subprocess.run([exe("ffmpeg"), "-y", "-loglevel", "error", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0",
                    "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
                    "-r", "30", "-fps_mode", "cfr", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0", "-flags", "+cgop",
                    "-b:v", f"{rate}k", "-maxrate", f"{rate * 10 // 9}k", "-bufsize", f"{rate * 2}k",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart", "-use_editlist", "0", str(video)], check=True)
    caption = (ROOT / ep / "caption.txt").read_text().strip()
    comment_f = ROOT / ep / "first-comment.txt"
    comment = comment_f.read_text().strip() if comment_f.exists() else ""
    topic = json.loads((ROOT / ep / "topic.json").read_text()) if (ROOT / ep / "topic.json").exists() else {}
    if st.get("upload"):                          # made outside Reelsmith: the owner says whether it is AI-made
        ai = bool(st["upload"].get("ai_made"))
    else:
        ai = topic.get("format") == "purana" or (ROOT / ep / "storyboard").is_dir()
    log(f"{ep}: opening a temporary link for Instagram ({video.stat().st_size / 1e6:.1f} MB)")
    link = TempLink(video)
    log(f"{ep}: link ready ({link.via})")
    try:
        params = {"media_type": "REELS", "video_url": link.url, "caption": caption, "share_to_feed": "true",
                  "thumb_offset": "0"}
        if ai:
            params["is_ai_generated"] = "true"  # Instagram's "AI info" label, set automatically
        trial = trial_mode(st)
        if trial != "off":
            params["trial_params"] = json.dumps({"graduation_strategy": TRIAL[trial]})
            log(f"{ep}: posting as a TRIAL reel ({'you share it later in the app' if trial == 'manual' else 'shared automatically if it does well'})")
        try:
            c = call("POST", f"{IG_ID}/media", params)
        except RuntimeError as e:
            if "does not exist" in str(e) or "subcode 33" in str(e):      # the account id or the token is wrong, whatever the reel type
                raise RuntimeError(f"Instagram does not know this account id or the token may not use it ({e}). Nothing was posted. "
                                   "Home page, Instagram token: press Test.") from None
            if trial != "off" and "is_ai_generated" not in str(e):
                # never fall back to a normal reel: that cannot be undone
                raise RuntimeError(f"Instagram refused this as a trial reel ({e}). Nothing was posted. Check that trial reels are "
                                   "enabled for the account and that its trial limit is not used up, or choose 'Normal reel'.") from None
            if ai and "is_ai_generated" in str(e):
                log(f"{ep}: AI label not accepted by the API ({e}); posting without it, add it in the app")
                params.pop("is_ai_generated")
                ai = False
                c = call("POST", f"{IG_ID}/media", params)
            else:
                raise
        cid = c["id"]
        log(f"{ep}: Instagram is fetching and processing the video")
        for _ in range(90):  # up to ~15 min
            s_ = call("GET", f"{cid}?fields=status_code,status")
            if s_.get("status_code") == "FINISHED":
                break
            if s_.get("status_code") in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"processing failed: {s_.get('status')}")
            time.sleep(10)
        else:
            raise RuntimeError("processing timed out")
    finally:
        link.close()
        video.unlink(missing_ok=True)
    m = call("POST", f"{IG_ID}/media_publish", {"creation_id": cid})
    mid = m["id"]
    permalink = call("GET", f"{mid}?fields=permalink").get("permalink")
    now = dt.datetime.now(IST).isoformat(timespec="seconds")
    st = load(ep)
    st["posted_at"], st["ig_url"] = now, permalink
    st["ig_media_id"] = mid                       # tools/ig_comments.py reads the reel's comments by this id
    if ai:
        st["ai_label"] = "set via API"
    if trial != "off":
        st["trial"] = trial
    st.setdefault("history", []).append({"at": now, "event": "posted:api" + (":trial" if trial != "off" else ""), "note": permalink or mid})
    save(ep, st)
    log(f"{ep}: POSTED {permalink}" + (" (AI label set)" if ai else "") + (f" (trial reel, {trial})" if trial != "off" else ""))
    if comment:
        try:
            call("POST", f"{mid}/comments", {"message": comment})
            log(f"{ep}: first comment posted (pin it in the app)")
        except RuntimeError as e:
            log(f"{ep}: first comment failed: {e}")
    r = subprocess.run([sys.executable, str(ENGINE / "tools/cleanup.py"), ep], cwd=ROOT, capture_output=True, text=True)
    log(f"{ep}: cleanup {'ok' if r.returncode == 0 else 'failed'}")
    return permalink


def main(args):
    dry, auto, manual = "--dry" in args, "--auto" in args, "--manual" in args and "--episode" in args
    ep = args[args.index("--episode") + 1] if "--episode" in args else None
    if not os.environ.get("IG_TOKEN") or not IG_ID:
        log("IG_TOKEN or IG_USER_ID missing in the channel .env")
        return 2
    if not resolve_account():
        return 2
    done = posted_today()
    if done and not dry and not manual:
        log(f"skip: already posted today ({done}); 1 post per day")
        return 0
    if ep:
        ok, why = eligible(ep, manual)
        if not ok:
            log(f"skip: {ep} {why}")
            return 1
    else:
        q = queue()
        print("queue: " + (", ".join(q) if q else "(empty)"))
        if not q:
            log("skip: nothing approved to post (approve a video in the dashboard)")
            return 0
        ep = q[0]
    if dry:
        tm = trial_mode(load(ep))
        print(f"would post {ep}: {load(ep)['final_video']}" + ("" if tm == "off" else f" as a TRIAL reel ({tm})") + (f" (note: {done} already posted today)" if done else ""))
        return 0
    try:
        publish(ep)
        return 0
    except Exception as e:
        log(f"{ep}: FAILED {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
