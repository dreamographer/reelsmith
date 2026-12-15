"""Telegram approvals for one Reelsmith channel. Stdlib only.

The dashboard long-polls the Telegram Bot API (no public URL needed). Token: TELEGRAM_BOT_TOKEN in the channel's .env
(read here, never logged). Only the founder's paired chat is obeyed: the dashboard shows a 6-digit pairing code; the
founder sends it to the bot once and that chat_id is saved in dashboard-data/telegram.json. Everything else is ignored.

Sends: storyboard ready (album of frames + script + buttons), video ready (preview mp4 + caption + buttons),
published (link). Buttons call back into the dashboard's own review logic, exactly like the dashboard buttons.
"Changes" asks for a note; the next text message becomes the change request (saved + sent to Claude).
"""
import json
import os
import random
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid

API = "https://api.telegram.org/bot{token}/{method}"


class TelegramBot:
    def __init__(self, root, data_dir, hooks, name="this channel", engine=None):
        """hooks: dict of callables: approve(ep, gate), changes(ep, gate, note), title(ep) -> str,
        log(msg), schedule(ep, typed time) -> str (when it posts; raises if the time cannot be used)."""
        self.root, self.data = root, data_dir
        self.name, self.engine = name, engine
        self.hooks = hooks
        self.state_path = os.path.join(data_dir, "telegram.json")
        self.lock = threading.Lock()
        self.state = self._load()
        if not self.state.get("pair_code") and not self.state.get("chat_id"):
            self.state["pair_code"] = f"{random.SystemRandom().randint(0, 999999):06d}"
            self._save()

    # ---------- config / state ----------
    def token(self):
        """TELEGRAM_BOT_TOKEN from the channel's .env, else the shared .env. Each channel needs its own bot."""
        for base in (self.root, self.engine):
            if not base:
                continue
            try:
                for line in open(os.path.join(base, ".env"), encoding="utf-8"):
                    if line.startswith("TELEGRAM_BOT_TOKEN=") and line.split("=", 1)[1].strip().strip('"').strip("'"):
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
            except OSError:
                pass
        return None

    def _load(self):
        try:
            return json.load(open(self.state_path, encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.state_path)

    def status(self):
        return {"configured": bool(self.token()), "paired": bool(self.state.get("chat_id")),
                "pair_code": None if self.state.get("chat_id") else self.state.get("pair_code"),
                "bot": self.state.get("bot_username")}

    def unpair(self):
        with self.lock:
            self.state.pop("chat_id", None)
            self.state["pair_code"] = f"{random.SystemRandom().randint(0, 999999):06d}"
            self._save()

    # ---------- HTTP ----------
    def call(self, method, params=None, files=None, timeout=60):
        tok = self.token()
        if not tok:
            raise RuntimeError("TELEGRAM_BOT_TOKEN missing in the channel .env")
        url = API.format(token=tok, method=method)
        if files:
            boundary = uuid.uuid4().hex
            body = b""
            for k, v in (params or {}).items():
                body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n").encode() + \
                        (v if isinstance(v, bytes) else str(v).encode()) + b"\r\n"
            for k, (fname, data, ctype) in files.items():
                body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fname}\"\r\n"
                         f"Content-Type: {ctype}\r\n\r\n").encode() + data + b"\r\n"
            body += f"--{boundary}--\r\n".encode()
            req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        else:
            req = urllib.request.Request(url, data=urllib.parse.urlencode(
                {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in (params or {}).items()}).encode())
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            try:
                d = json.load(e)
            except Exception:
                d = {"ok": False, "description": f"HTTP {e.code}"}
        if not d.get("ok"):
            raise RuntimeError(f"telegram {method}: {d.get('description')}")
        return d.get("result")

    def send(self, text, buttons=None):
        cid = self.state.get("chat_id")
        if not cid:
            return None
        p = {"chat_id": cid, "text": text[:4000], "disable_web_page_preview": "true"}
        if buttons:
            p["reply_markup"] = {"inline_keyboard": buttons}
        return self.call("sendMessage", p)

    # ---------- outgoing notifications ----------
    def storyboard_ready(self, ep):
        cid = self.state.get("chat_id")
        if not cid:
            return False
        d = os.path.join(self.root, ep)
        scenes = json.load(open(os.path.join(d, "storyboard", "scenes.json"), encoding="utf-8"))
        title = self.hooks["title"](ep)
        thumbs = [(s["n"], os.path.join(d, "storyboard", f"thumb{s['n']:02d}.jpg")) for s in scenes]
        thumbs = [(n, p) for n, p in thumbs if os.path.isfile(p)]
        for i in range(0, len(thumbs), 10):
            chunk = thumbs[i:i + 10]
            media, files = [], {}
            for n, p in chunk:
                key = f"f{n}"
                media.append({"type": "photo", "media": f"attach://{key}", "caption": f"Scene {n}"})
                files[key] = (f"scene{n}.jpg", open(p, "rb").read(), "image/jpeg")
            if i == 0:
                media[0]["caption"] = f"📖 Storyboard ready: {title}\nScene 1"
            self.call("sendMediaGroup", {"chat_id": cid, "media": json.dumps(media)}, files=files, timeout=120)
        lines = []
        for s in scenes:
            lines.append(f"{s['n']}. {s.get('vo', '')}")
        script = "\n\n".join(lines)
        for k in range(0, len(script), 3500):
            self.send(script[k:k + 3500])
        self.send(f"Approve the storyboard for “{title}”? Approving makes the video (clips, sounds, voice, render).",
                  [[{"text": "✅ Approve storyboard", "callback_data": f"ap:script:{ep}"}],
                   [{"text": "✏️ Changes", "callback_data": f"ch:script:{ep}"}]])
        return True

    def _send_preview(self, ep, video_path, caption):
        """A 720p preview of the final (bots may upload up to 50 MB), then the post caption as text."""
        cid = self.state.get("chat_id")
        prev = os.path.join(self.data, f"tg-preview-{ep}.mp4")
        subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error", "-i", video_path, "-vf", "scale=720:-2",
                        "-c:v", "libx264", "-preset", "veryfast", "-b:v", "2500k", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-b:a", "128k", "-movflags", "+faststart", prev], timeout=900)
        self.call("sendVideo", {"chat_id": cid, "caption": caption[:1000], "supports_streaming": "true"},
                  files={"video": (f"{ep}.mp4", open(prev, "rb").read(), "video/mp4")}, timeout=600)
        try:
            os.remove(prev)
        except OSError:
            pass
        cp = os.path.join(self.root, ep, "caption.txt")
        if os.path.isfile(cp):
            self.send("Caption:\n\n" + open(cp, encoding="utf-8").read())

    def post_reminder(self, ep, video_path, when):
        """Full automation: today's post, 5 h before it goes out. No answer = posted at `when` as a normal reel."""
        if not self.state.get("chat_id") or not os.path.isfile(video_path):
            return False
        title = self.hooks["title"](ep)
        self._send_preview(ep, video_path, f"⏰ Today's post: {title}")
        self.send(f"“{title}” posts at {when} as a normal reel unless you choose now. Approving posts it right away. "
                  "Declining drops it, and the next ready video gets its own window if it can still post by the end of the day.",
                  [[{"text": "✅ Post now (normal reel)", "callback_data": f"ap:video:{ep}"}],
                   [{"text": "🧪 Post now as trial, I share it later", "callback_data": f"at:video:{ep}"}],
                   [{"text": "🧪 Post now as trial, auto-share if it does well", "callback_data": f"aa:video:{ep}"}],
                   [{"text": "✏️ Changes", "callback_data": f"ch:video:{ep}"}],
                   [{"text": "❌ Don't post this one", "callback_data": f"dn:video:{ep}"}]])
        return True

    def video_ready(self, ep, video_path):
        cid = self.state.get("chat_id")
        if not cid or not os.path.isfile(video_path):
            return False
        title = self.hooks["title"](ep)
        prev = os.path.join(self.data, f"tg-preview-{ep}.mp4")
        # bots may upload up to 50 MB: a 720p preview of the final
        subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error", "-i", video_path, "-vf", "scale=720:-2",
                        "-c:v", "libx264", "-preset", "veryfast", "-b:v", "2500k", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-b:a", "128k", "-movflags", "+faststart", prev], timeout=900)
        cap = ""
        cp = os.path.join(self.root, ep, "caption.txt")
        if os.path.isfile(cp):
            cap = open(cp, encoding="utf-8").read()
        self.call("sendVideo", {"chat_id": cid, "caption": f"🎬 Video ready: {title}"[:1000], "supports_streaming": "true"},
                  files={"video": (f"{ep}.mp4", open(prev, "rb").read(), "video/mp4")}, timeout=600)
        try:
            os.remove(prev)
        except OSError:
            pass
        if cap:
            self.send("Caption:\n\n" + cap)
        self.send(f"Approve “{title}”? Approve & post publishes it to Instagram right away; Approve & schedule posts it "
                  "at a time you choose; Approve only keeps it ready to post later from the dashboard's Publish tab. "
                  "A trial reel is shown only to people who do not follow you, and this cannot be changed after posting.",
                  [[{"text": "✅ Approve & post (normal reel)", "callback_data": f"ap:video:{ep}"}],
                   [{"text": "🧪 Approve & post as trial, I share it later", "callback_data": f"at:video:{ep}"}],
                   [{"text": "🧪 Approve & post as trial, auto-share if it does well", "callback_data": f"aa:video:{ep}"}],
                   [{"text": "🕒 Approve & schedule a time", "callback_data": f"as:video:{ep}"}],
                   [{"text": "👍 Approve only, post later", "callback_data": f"ao:video:{ep}"}],
                   [{"text": "✏️ Changes", "callback_data": f"ch:video:{ep}"}]])
        return True

    # ---------- incoming ----------
    def handle(self, up):
        msg = up.get("message") or {}
        cb = up.get("callback_query")
        chat = (msg.get("chat") or (cb or {}).get("message", {}).get("chat") or {}).get("id")
        paired = self.state.get("chat_id")
        if msg and not paired:
            text = (msg.get("text") or "").strip()
            code = self.state.get("pair_code")
            if code and re.search(rf"\b{code}\b", text):
                with self.lock:
                    self.state["chat_id"] = chat
                    self.state.pop("pair_code", None)
                    self._save()
                self.send(f"✅ Linked to the {self.name} dashboard. Storyboards and videos waiting for you will come here.")
                self.hooks["log"]("telegram paired")
            return
        if chat != paired:
            return  # strangers are ignored
        if cb:
            data = cb.get("data") or ""
            try:
                self.call("answerCallbackQuery", {"callback_query_id": cb["id"]})
            except Exception:
                pass
            m = re.fullmatch(r"(ap|at|aa|ao|as|ch|dn):(script|video):(e\d{3}-[a-z0-9-]+)", data)
            if not m or (m.group(1) in ("at", "aa", "ao", "as", "dn") and m.group(2) != "video"):
                return
            kind, gate, ep = m.groups()
            label = "storyboard" if gate == "script" else "video"
            if kind == "dn":
                try:
                    self.hooks["decline"](ep)
                    self.send(f"❌ Not posting “{self.hooks['title'](ep)}”. The next ready video comes next.")
                except Exception as e:
                    self.send(f"Could not decline: {e}")
            elif kind == "as":
                if not self.hooks.get("schedule"):
                    return
                with self.lock:
                    self.state.pop("pending_note", None)
                    self.state["pending_schedule"] = {"ep": ep, "at": time.time()}
                    self._save()
                self.send(f"🕒 When should “{self.hooks['title'](ep)}” go up? Reply with a time, for example “18:30”, "
                          "“tomorrow 9am”, “16 Dec 18:30” or “2026-12-16 18:30” (this computer's time zone). "
                          "It posts as the reel type set on the dashboard's Publish tab (normal unless you chose trial).")
            elif kind == "ao":
                try:
                    self.hooks["approve"](ep, gate, None, False)
                    self.send(f"👍 Video approved: {self.hooks['title'](ep)}. Not posted: it waits on the dashboard's Publish tab.")
                except Exception as e:
                    self.send(f"Could not approve: {e}")
            elif kind in ("ap", "at", "aa"):
                trial = {"ap": "off", "at": "manual", "aa": "auto"}[kind] if gate == "video" else None
                how = {"off": "Publishing now as a normal reel.", "manual": "Publishing now as a trial reel. Share it with everyone later in the Instagram app.",
                       "auto": "Publishing now as a trial reel. Instagram shares it with everyone if it does well.", None: ""}[trial]
                try:
                    self.hooks["approve"](ep, gate, trial)
                    self.send(f"✅ {label.capitalize()} approved: {self.hooks['title'](ep)}. " +
                              ("Making the video now; I'll send it when it's ready." if gate == "script" else how))
                except Exception as e:
                    self.send(f"Could not approve: {e}")
            else:
                with self.lock:
                    self.state.pop("pending_schedule", None)
                    self.state["pending_note"] = {"ep": ep, "gate": gate, "at": time.time()}
                    self._save()
                self.send(f"✏️ What should change in the {label} of “{self.hooks['title'](ep)}”? Reply with your note "
                          "(e.g. “scene 4: the face looks off, redo it” or “make the ending softer”).")
            return
        text = (msg.get("text") or "").strip()
        pn = self.state.get("pending_note")
        ps = self.state.get("pending_schedule")
        if text and ps and time.time() - ps.get("at", 0) < 86400 and not text.startswith("/"):
            try:
                when = self.hooks["schedule"](ps["ep"], text)
            except Exception as e:
                self.send(f"Not scheduled: {e}")     # the question stays open: the owner can reply again
                return
            with self.lock:
                self.state.pop("pending_schedule", None)
                self._save()
            self.send(f"🕒 Scheduled: {self.hooks['title'](ps['ep'])} posts {when}. "
                      "Change or cancel it on the dashboard's Publish tab.")
        elif text and pn and time.time() - pn.get("at", 0) < 86400 and not text.startswith("/"):
            with self.lock:
                self.state.pop("pending_note", None)
                self._save()
            try:
                self.hooks["changes"](pn["ep"], pn["gate"], text)
                self.send("👍 Got it. Claude is working on the changes; you'll get the new version here.")
            except Exception as e:
                self.send(f"Could not send the changes: {e}")
        elif text == "/status":
            self.send("Dashboard is running. " + ("Waiting on you: " + ", ".join(self.hooks["waiting"]()) if self.hooks.get("waiting") else ""))

    def loop(self):
        while True:
            try:
                if not self.token():
                    time.sleep(60)
                    continue
                if not self.state.get("bot_username"):
                    me = self.call("getMe")
                    self.state["bot_username"] = me.get("username")
                    self._save()
                ups = self.call("getUpdates", {"timeout": 50, "offset": self.state.get("offset", 0),
                                               "allowed_updates": ["message", "callback_query"]}, timeout=70)
                for up in ups or []:
                    with self.lock:
                        self.state["offset"] = up["update_id"] + 1
                        self._save()
                    try:
                        self.handle(up)
                    except Exception as e:
                        self.hooks["log"](f"telegram handle error: {e}")
            except Exception as e:
                self.hooks["log"](f"telegram poll error: {e}")
                time.sleep(15)
