"""Claude Code headless chat runner for a Reelsmith channel dashboard.

One Claude Code session per scope ("global" or an episode id), stored in
dashboard-data/chats/<scope>.json as {session_id, session_started, messages}.
Each run is a detached process writing to <scope>.run/{out,err,meta.json}; if the server restarts mid-run,
the new server finds the run on start-up and collects the reply when the process finishes.
Python 3 stdlib only. Used by server.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

IST = datetime.now().astimezone().tzinfo   # this computer's time zone
TIMEOUT_S = 45 * 60
TIMEOUT_BLENDER_S = 120 * 60   # building ten 3D sets and looking at test frames of each takes longer
ALLOWED_TOOLS = [
    "Read", "Glob", "Grep", "Edit", "Write", "WebSearch", "WebFetch", "Skill",
    "Bash(python:*)", "Bash(python3:*)", "Bash(py:*)",
    "Bash(npx --yes hyperframes@0.9.12:*)", "Bash(ffmpeg:*)", "Bash(ffprobe:*)",
    "Bash(ls:*)", "Bash(mkdir:*)", "Bash(cp:*)", "Bash(curl:*)",
    "mcp__firecrawl__firecrawl_search", "mcp__firecrawl__firecrawl_scrape",
]
CONFIRM_RE = re.compile(r"\[\[CONFIRM:\s*(.+?)\s*\]\]", re.S)
SCOPE_RE = re.compile(r"^(global|e\d{3}-[a-z0-9-]+)$")


def now_iso():
    return datetime.now(IST).isoformat(timespec="seconds")


# Every Claude run (dashboard chat, daily runner, full automation, setup) uses this one model and nothing else (owner,
# 12 Dec 2026): the main run, its subagents and Claude Code's background helper model are all pinned to it.
MODEL = "claude-opus-5-5"
MODEL_ENV = {"ANTHROPIC_MODEL": MODEL, "ANTHROPIC_DEFAULT_OPUS_MODEL": MODEL, "ANTHROPIC_DEFAULT_SONNET_MODEL": MODEL,
             "ANTHROPIC_DEFAULT_HAIKU_MODEL": MODEL, "CLAUDE_CODE_SUBAGENT_MODEL": MODEL}


def claude_bin():
    return shutil.which("claude") or "claude"


def write_json_atomic(path, data):
    tmp = f"{path}.tmp-{os.getpid()}-{threading.get_ident()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def kill_tree(pid, grace=5.0):
    """Stop a process and everything it started (owner, 10 Dec 2026: a Stop button for Claude runs and jobs). Runs and
    jobs start in their own process group, so the whole group goes: Claude, the tools it ran, ffmpeg, the browser."""
    if not pid:
        return False
    if os.name == "nt":
        r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        return r.returncode == 0
    import signal
    try:
        pg = os.getpgid(pid)
    except OSError:
        return False
    try:
        os.killpg(pg, signal.SIGTERM)
    except OSError:
        return False
    end = time.time() + grace
    while time.time() < end:
        try:
            os.killpg(pg, 0)
        except OSError:
            return True
        time.sleep(0.2)
    try:
        os.killpg(pg, signal.SIGKILL)
    except OSError:
        pass
    return True


def tail(text, n=40):
    lines = (text or "").strip().splitlines()
    return "\n".join(lines[-n:])


class ChatManager:
    def __init__(self, root, data_dir, env=None):
        self.root = root
        self.dir = os.path.join(data_dir, "chats")
        os.makedirs(self.dir, exist_ok=True)
        self.env = env or os.environ.copy()
        self.system_file = os.path.join(root, "dashboard", "chat-system.md")
        self.lock = threading.Lock()
        self.running = set()
        self.stopped = set()          # scopes the owner stopped: their run ends with a "stopped" note, not an error
        self._recover()

    # ---------- storage ----------
    def _path(self, scope):
        return os.path.join(self.dir, f"{scope}.json")

    def _load(self, scope):
        try:
            with open(self._path(scope), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        d.setdefault("session_id", None)
        d.setdefault("session_started", bool(d.get("session_id")))
        d.setdefault("messages", [])
        return d

    def _save(self, scope, d):
        write_json_atomic(self._path(scope), d)

    def _append(self, scope, msg, **session):
        with self.lock:
            d = self._load(scope)
            d["messages"].append(msg)
            d.update(session)
            self._save(scope, d)

    # ---------- public API ----------
    @staticmethod
    def valid_scope(scope):
        return bool(SCOPE_RE.match(scope or ""))

    def get(self, scope):
        with self.lock:
            d = self._load(scope)
            return {"messages": d["messages"], "running": scope in self.running}

    def is_running(self, scope):
        with self.lock:
            return scope in self.running

    def reset(self, scope):
        """Archive the current conversation; next message starts a new session."""
        with self.lock:
            if scope in self.running:
                return False
            p = self._path(scope)
            if os.path.exists(p):
                ts = datetime.now(IST).strftime("%Y%m%d-%H%M%S")
                os.replace(p, os.path.join(self.dir, f"{scope}-{ts}.json"))
            return True

    def stop(self, scope):
        """The owner's Stop button: end this scope's Claude run now. Work it already saved stays."""
        with self.lock:
            if scope not in self.running:
                return False
            self.stopped.add(scope)
        try:
            with open(os.path.join(self._rundir(scope), "meta.json"), encoding="utf-8") as f:
                pid = int(json.load(f).get("pid") or 0)
        except (OSError, ValueError):
            pid = 0
        return kill_tree(pid)

    def send(self, scope, message, context_line, display=None):
        """Start a background run. Returns False if this scope is already running.
        display: what the chat shows as the user's line when the real message is a long instruction."""
        with self.lock:
            if scope in self.running:
                return False
            self.running.add(scope)
            d = self._load(scope)
            d["messages"].append({"role": "user", "text": display or message, "at": now_iso(), "confirm": None})
            self._save(scope, d)
        t = threading.Thread(target=self._run, args=(scope, message, context_line), daemon=True)
        t.start()
        return True

    # ---------- runner ----------
    def _blender(self, scope):
        """True when this chat belongs to an episode in the `blender` art style and the connection is set up."""
        try:
            with open(os.path.join(os.path.dirname(os.path.dirname(self.dir)), scope, "storyboard", "style.txt"), encoding="utf-8") as f:
                if f.read().strip() != "blender":
                    return False
            import blender
            return blender.mcp_ready()
        except (OSError, ImportError):
            return False

    def _cmd(self, scope, prompt, session_id, resume, system_mode):
        cmd = [claude_bin(), "-p", prompt, "--model", MODEL, "--output-format", "json", "--permission-mode", "dontAsk"]
        cmd += ["--resume", session_id] if resume else ["--session-id", session_id]
        if system_mode == "file":
            cmd += ["--append-system-prompt-file", self.system_file]
        elif system_mode == "inline":
            with open(self.system_file, encoding="utf-8") as f:
                cmd += ["--append-system-prompt", f.read()]
        tools = list(ALLOWED_TOOLS)
        if self._blender(scope):                 # a live Blender of its own for this run (tools/blender.py mcp)
            cmd += ["--mcp-config", json.dumps({"mcpServers": {"blender": {
                "command": sys.executable, "args": [os.path.join(self.root, "tools", "blender.py"), "mcp"]}}})]
            tools.append("mcp__blender")
        cmd += ["--allowedTools", ",".join(tools)]
        cmd += ["--settings", json.dumps(self.isolation())]
        return cmd

    def isolation(self):
        """Keep each channel's chat to its own context (owner, 8 Dec 2026). Claude Code would otherwise load every
        CLAUDE.md above the Reelsmith folder (on this machine: another project's brand rules) and share one memory
        folder across all channels, since every chat runs in the same folder. Channel knowledge lives in the channel's
        own files (CHANNEL.md, topics/LEARNINGS.json) instead."""
        excl, d = [], os.path.dirname(os.path.abspath(self.root))
        while True:
            excl += [os.path.join(d, "CLAUDE.md"), os.path.join(d, "CLAUDE.local.md"), os.path.join(d, ".claude", "CLAUDE.md")]
            up = os.path.dirname(d)
            if up == d:
                break
            d = up
        mine = os.path.join(os.path.expanduser("~"), ".claude", "CLAUDE.md")    # the owner's own preferences stay
        return {"claudeMdExcludes": [p for p in excl if p != mine], "autoMemoryEnabled": False,
                "model": MODEL, "env": dict(MODEL_ENV)}

    def _rundir(self, scope):
        return os.path.join(self.dir, f"{scope}.run")

    @staticmethod
    def _alive(pid):
        if os.name == "nt":                      # Windows: ask the system whether the process is still running
            import ctypes
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(h)
            return bool(ok) and code.value == 259                              # STILL_ACTIVE
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        # a finished child we never reaped is a zombie: treat as done
        try:
            done, _ = os.waitpid(pid, os.WNOHANG)
            return done == 0
        except ChildProcessError:
            return True  # not our child (started by an earlier server) and still running

    def _launch(self, scope, cmd, session_id):
        """Start claude detached (own session, so a server restart does not kill it); output goes to files."""
        rd = self._rundir(scope)
        os.makedirs(rd, exist_ok=True)
        out = open(os.path.join(rd, "out"), "w", encoding="utf-8")
        err = open(os.path.join(rd, "err"), "w", encoding="utf-8")
        try:
            env = dict(self.env if self.env is not None else os.environ, **MODEL_ENV)   # one model only (MODEL above)
            proc = subprocess.Popen(cmd, cwd=self.root, env=env, stdout=out, stderr=err,
                                    stdin=subprocess.DEVNULL, text=True, start_new_session=True)
        finally:
            out.close()
            err.close()
        write_json_atomic(os.path.join(rd, "meta.json"), {"pid": proc.pid, "session_id": session_id, "started": time.time(),
                                                         "timeout": TIMEOUT_BLENDER_S if self._blender(scope) else TIMEOUT_S})
        return proc

    def _wait_files(self, scope, proc=None, pid=None):
        """Wait for the run to finish (Popen object, or a bare pid from an earlier server). Returns (rc, out, err)."""
        rd = self._rundir(scope)
        meta = {}
        try:
            with open(os.path.join(rd, "meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            pass
        deadline = (meta.get("started") or time.time()) + (meta.get("timeout") or TIMEOUT_S)
        rc = None
        if proc is not None:
            try:
                rc = proc.wait(timeout=max(1, deadline - time.time()))
            except subprocess.TimeoutExpired:
                proc.kill()
                rc = "timeout"
        else:
            while self._alive(pid):
                if time.time() > deadline:
                    try:
                        os.kill(pid, 9)
                    except OSError:
                        pass
                    rc = "timeout"
                    break
                time.sleep(2)
        def rd_text(n):
            try:
                with open(os.path.join(rd, n), encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return ""
        return rc, rd_text("out"), rd_text("err")

    def _clear_run(self, scope):
        rd = self._rundir(scope)
        for n in ("out", "err", "meta.json"):
            try:
                os.remove(os.path.join(rd, n))
            except OSError:
                pass
        try:
            os.rmdir(rd)
        except OSError:
            pass

    def _ingest(self, scope, rc, stdout, stderr, session_id):
        with self.lock:
            stopped = scope in self.stopped
            self.stopped.discard(scope)
        if stopped:
            # a run killed before its first save leaves no conversation to resume: the next message starts a new one
            with self.lock:
                d = self._load(scope)
                if not d.get("session_started"):
                    d["session_id"] = None
                self._save(scope, d)
            self._append(scope, {"role": "stopped", "text": "Stopped by you. What Claude had already written or made stays; "
                                 "send a new message to carry on or to do something else.", "at": now_iso(), "confirm": None})
            return
        if rc == "timeout":
            self._append(scope, {"role": "error", "text": "Claude Code ran out of time and was stopped. What it saved stays; send a message to carry on.", "at": now_iso(), "confirm": None})
            return
        data = None
        try:
            data = json.loads(stdout)
        except (ValueError, TypeError):
            for line in reversed((stdout or "").strip().splitlines()):
                try:
                    data = json.loads(line)
                    break
                except ValueError:
                    continue
        if isinstance(data, list):
            data = next((x for x in reversed(data) if isinstance(x, dict) and x.get("type") == "result"), None)
        if not isinstance(data, dict):
            err = tail(stderr) or tail(stdout) or (f"exit code {rc}" if rc is not None else "The run was cut off: Reelsmith or the computer "
                                                   "restarted while Claude was working. What was written so far is saved. Send \"continue\" to carry on.")
            self._append(scope, {"role": "error", "text": f"Claude Code failed:\n{err}", "at": now_iso(), "confirm": None})
            return
        sid = data.get("session_id") or session_id
        text = data.get("result") or ""
        if data.get("is_error") or (isinstance(rc, int) and rc not in (0, None) and not text):
            err = text or tail(stderr) or f"exit code {rc}"
            self._append(scope, {"role": "error", "text": str(err), "at": now_iso(), "confirm": None},
                         session_id=sid, session_started=True)
            return
        confirm = None
        m = CONFIRM_RE.search(text)
        if m:
            confirm = {"label": m.group(1).strip()}
            text = CONFIRM_RE.sub("", text).strip()
        self._append(scope, {"role": "assistant", "text": text, "at": now_iso(), "confirm": confirm},
                     session_id=sid, session_started=True)

    def _run(self, scope, message, context_line):
        try:
            with self.lock:
                d = self._load(scope)
            resume = bool(d["session_id"] and d["session_started"])
            session_id = d["session_id"] if resume else str(uuid.uuid4())
            if not resume:
                with self.lock:
                    d = self._load(scope)
                    d["session_id"], d["session_started"] = session_id, False
                    self._save(scope, d)
            prompt = f"{context_line}\n\n{message}"
            system_mode = "file" if os.path.exists(self.system_file) else None
            try:
                proc = self._launch(scope, self._cmd(scope, prompt, session_id, resume, system_mode), session_id)
                rc, out, err = self._wait_files(scope, proc=proc)
                if system_mode == "file" and rc not in (0, "timeout") and "append-system-prompt-file" in err:
                    proc = self._launch(scope, self._cmd(scope, prompt, session_id, resume, "inline"), session_id)
                    rc, out, err = self._wait_files(scope, proc=proc)
            except OSError as e:
                self._append(scope, {"role": "error", "text": f"Could not start claude: {e}", "at": now_iso(), "confirm": None})
                return
            self._ingest(scope, rc, out, err, session_id)
            self._clear_run(scope)
        except Exception as e:  # never leave a scope stuck in "running"
            try:
                self._append(scope, {"role": "error", "text": f"dashboard error: {e}", "at": now_iso(), "confirm": None})
            except Exception:
                pass
        finally:
            with self.lock:
                self.running.discard(scope)

    # ---------- restart recovery ----------
    def _recover(self):
        for name in os.listdir(self.dir):
            if not name.endswith(".run"):
                continue
            scope = name[:-4]
            if not self.valid_scope(scope):
                continue
            try:
                with open(os.path.join(self.dir, name, "meta.json"), encoding="utf-8") as f:
                    meta = json.load(f)
            except (OSError, ValueError):
                self._clear_run(scope)
                continue
            self.running.add(scope)
            threading.Thread(target=self._adopt, args=(scope, meta), daemon=True).start()

    def _adopt(self, scope, meta):
        """Collect the reply of a run started by an earlier server process."""
        try:
            rc, out, err = self._wait_files(scope, pid=int(meta.get("pid") or 0))
            self._ingest(scope, rc, out, err, meta.get("session_id"))
            self._clear_run(scope)
        except Exception as e:
            try:
                self._append(scope, {"role": "error", "text": f"dashboard error while recovering a chat: {e}", "at": now_iso(), "confirm": None})
            except Exception:
                pass
        finally:
            with self.lock:
                self.running.discard(scope)
