/* Reelsmith channel dashboard: single-page app (vanilla JS, no build step). */
(function () {
  "use strict";

  // ---------- constants ----------
  const STAGES = ["topic", "research", "script", "storyboard", "clips", "voice", "video", "review", "ready", "posted"];
  const STAGE_LABEL = {
    topic: "Topic", research: "Research", script: "Script", storyboard: "Storyboard", clips: "Clips", voice: "Voice", archived: "Archived",
    video: "Video", review: "Review", ready: "Ready", posted: "Posted", rejected: "Rejected",
  };
  const NEEDS_LABEL = {
    choose_style: "Choose the art style",
    approve_script: "Approve the script",
    approve_storyboard: "Approve the storyboard",
    make_clips: "Make the motion clips",
    confirm_voice: "Confirm the voice",
    publish: "Publish",
    review_video: "Review the video",
    upload_texts: "Add the caption",
    upload_failed: "Upload needs a look",
    metrics_24h: "Add 24-hour numbers",
    metrics_72h: "Add 72-hour numbers",
    metrics_7d: "Add 7-day numbers",
  };
  const NEEDS_TAB = {
    choose_style: "story", approve_script: "review", review_video: "review", upload_texts: "review", upload_failed: "review", approve_storyboard: "story", make_clips: "clips", confirm_voice: "build", publish: "post",
    metrics_24h: "tracking", metrics_72h: "tracking", metrics_7d: "tracking",
  };
  const PURANA_TABS = [
    ["story", "Storyboard"], ["clips", "Clips"], ["review", "Review"], ["build", "Voice & build"], ["post", "Publish"], ["tracking", "Tracking"], ["script", "Script"], ["research", "Research"],
  ];
  const UPLOAD_TABS = [["review", "Review"], ["post", "Publish"], ["tracking", "Tracking"]];   // a video made outside Reelsmith
  const UPLOAD_STAGES = ["video", "review", "ready", "posted"];
  const TABS = [
    ["review", "Review"], ["script", "Script"], ["research", "Research"],
    ["post", "Post"], ["tracking", "Tracking"], ["build", "Build"],
  ];
  const REVIEW_LABEL = { pending: "Waiting for you", approved: "Approved", changes: "Changes requested", rejected: "Rejected" };
  const JOB_LABEL = {
    scout_fetch: "Find topics", build: "Build", check: "Check", snapshot: "Snapshots",
    render: "Render video", postkit: "Make post kit", cleanup: "Clean up",
    storyboard: "Make storyboard frames", frame_redo: "Redo frame", clips: "Make motion clips", clip_redo: "Redo clip",
    voice: "Record voice", publish: "Publish to Instagram", metrics: "Pull Instagram stats",
    import: "Prepare the uploaded video",
  };
  const METRIC_FIELDS = ["views", "reach", "likes", "comments", "shares", "saves", "follows"];
  const SCORE_LABEL = { story: "Story", lesser_known: "Lesser known", calendar: "Calendar", wow: "Wow", visual: "Visual", facts: "Facts", malayali: "Malayali", evergreen: "Evergreen", reach: "IG reach", hook: "Hook", fresh: "Fresh" };
  const PILLAR_LABEL = { itihasa: "Itihasa (Mahabharata · Ramayana)", purana: "Purana", gita: "Bhagavad Gita", aithihyam: "Aithihyam (Kerala legends)", temple: "Temple legend", festival: "Festival story", fact: "Do you know", animal: "Animals & birds", culture: "Culture", history: "History", paradox: "Paradoxes & puzzles", mystery: "Unsolved mysteries", people: "People", today: "Today / trending" };
  const FORMAT_LABEL = { short: "Short · 20–35 s", story: "Story · up to 60 s", purana: "Purana story · up to ~100 s" };
  const PICK_PROMPT = "Research this topic and write the narration exactly as this channel's CHANNEL.md says (read it first, then its own brand/STORYTELLING.md and reference script if it names one; write natively in the channel's language, never translated from English), one vo.txt line per scene, plus storyboard/scenes.json (n, vo, en, motion, prompt, sfx), storyboard/characters.txt and storyboard/music.json (docs/PRODUCTION.md, Background music), following CLAUDE.md. Then run `python reel.py storyboard <episode>` to make the frames and stop for my storyboard approval.";
  const SCORE_PROMPT = "Find topics for this channel, the way docs/TOPICS.md says. Read CHANNEL.md first (what a good topic is here, where topics come from, what never to cover). topics/candidates.json was just refreshed from this channel's own source list (topics/sources.json); it can be empty, and its \"note\" and \"errors\" say why. If there is no sources.json, or it does not fit what this channel is about, write one that does (docs/TOPICS.md, \"Source list\") and run `python reel.py scout` once. Use only candidates that fit this channel, add your own research from the sources CHANNEL.md names, and write the scored topics into topics/shortlist.json, keeping every item that is already there. Reply with the top three, one line each.";

  // ---------- state ----------
  const state = {
    episodes: [],
    episodesKey: "",
    route: { view: "board" },
    detail: null,        // current episode detail
    detailKey: "",
    staleDetail: false,
    chatScope: "global",
    chat: { messages: [], running: false },
    chatKey: "",
    chatTimer: null,
    drafts: loadDrafts(),
    jobPollers: {},      // job_id -> timer
    jobCache: {},        // job_id -> job (with log_tail)
    episodeJobs: [],     // jobs for current episode
  };

  // ---------- helpers ----------
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function safeUrl(u) {
    u = String(u || "").trim();
    if (/^(https?:|mailto:)/i.test(u) || u.startsWith("/") || u.startsWith("#")) return u;
    if (!/^[a-z][a-z0-9+.-]*:/i.test(u)) return u; // relative
    return "#";
  }
  function fmtDate(iso, withTime) {
    if (!iso) return "";
    const d = new Date(iso);
    if (isNaN(d)) return String(iso);
    const opts = { day: "numeric", month: "short", year: "numeric" };
    if (withTime !== false) { opts.hour = "numeric"; opts.minute = "2-digit"; }
    return d.toLocaleString("en-IN", opts);
  }
  function ago(iso) {
    if (!iso) return "";
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (isNaN(s)) return "";
    if (s < 60) return "just now";
    if (s < 3600) return Math.round(s / 60) + " min ago";
    if (s < 86400) return Math.round(s / 3600) + " h ago";
    return Math.round(s / 86400) + " d ago";
  }
  function pad(n) { return String(n).padStart(2, "0"); }
  // Scheduled posts: a datetime-local box, read in the viewer's own time zone and sent with its offset.
  function localInputValue(d) {
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes());
  }
  function defaultScheduleValue(hhmm) {
    const p = String(hhmm || "18:00").split(":").map(Number);
    const d = new Date();
    d.setHours(p[0] || 18, p[1] || 0, 0, 0);
    if (d - Date.now() < 30 * 60000) d.setDate(d.getDate() + 1);
    return localInputValue(d);
  }
  function scheduleBoxHtml(id, hhmm, label, cur) {
    return "<div class=\"sched-box\" id=\"" + id + "\" hidden><label for=\"" + id + "-at\">Post on</label>" +
      "<div class=\"inline-input\"><input type=\"datetime-local\" id=\"" + id + "-at\" value=\"" + (cur ? localInputValue(new Date(cur)) : defaultScheduleValue(hhmm)) + "\" min=\"" + localInputValue(new Date(Date.now() + 5 * 60000)) + "\">" +
      "<button class=\"btn btn-gold\" type=\"button\" id=\"" + id + "-go\">" + label + "</button>" +
      "<button class=\"btn btn-ghost\" type=\"button\" id=\"" + id + "-cancel\">Cancel</button></div>" +
      "<small class=\"muted\">Your device's time zone. The dashboard posts it at that time, within a minute.</small></div>";
  }
  function readSchedule(el, id) {
    const v = ($("#" + id + "-at", el) || {}).value;
    const w = v ? new Date(v) : null;
    if (!w || isNaN(w)) { toast("Choose a date and time."); return null; }
    if (w - Date.now() < 2 * 60000) { toast("Choose a time at least a few minutes from now."); return null; }
    return isoLocal(w);
  }
  function isoLocal(d) {
    const off = -d.getTimezoneOffset();
    const sign = off >= 0 ? "+" : "-";
    const a = Math.abs(off);
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" +
      pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds()) +
      sign + pad(Math.floor(a / 60)) + ":" + pad(a % 60);
  }
  function dtLocalValue(d) {
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes());
  }
  function num(n) { return n == null || n === "" ? "–" : Number(n).toLocaleString("en-IN"); }
  function loadDrafts() { try { return JSON.parse(localStorage.getItem("la-drafts") || "{}"); } catch (e) { return {}; } }
  function saveDrafts() { try { localStorage.setItem("la-drafts", JSON.stringify(state.drafts)); } catch (e) { /* ignore */ } }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } }
  function mediaName(url) { return decodeURIComponent(String(url || "").split("/").pop()); }

  // ---------- API ----------
  async function api(method, path, body) {
    const opts = { method, headers: {} };
    if (body !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
    let res;
    for (let attempt = 0; ; attempt++) {
      try { res = await fetch(path, opts); break; }
      catch (e) {
        // one quiet retry for idempotent reads (server busy / restarting)
        if (method === "GET" && attempt === 0) { await new Promise((r) => setTimeout(r, 700)); continue; }
        const err = new Error("Can't reach the dashboard server. Is it still running?"); err.status = 0; throw err;
      }
    }
    let data = null;
    const text = await res.text();
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = null; }
    if (!res.ok) {
      const err = new Error((data && data.error) || ("Request failed (" + res.status + ")"));
      err.status = res.status;
      throw err;
    }
    return data;
  }
  const GET = (p) => api("GET", p);
  const POST = (p, b) => api("POST", p, b || {});

  // ---------- toast ----------
  function toast(msg, kind) {
    const box = $("#toasts");
    const el = document.createElement("div");
    el.className = "toast " + (kind || "error");
    el.innerHTML = "<span>" + esc(msg) + "</span><button type='button' aria-label='Dismiss'>✕</button>";
    el.querySelector("button").onclick = () => el.remove();
    box.appendChild(el);
    setTimeout(() => el.remove(), kind === "ok" ? 3500 : 7000);
  }

  // ---------- inline confirm (never window.confirm) ----------
  function confirmInline(btn, question, onYes, opts) {
    opts = opts || {};
    const wrap = document.createElement("span");
    wrap.className = "confirm-inline" + (opts.calm ? " calm" : "");
    wrap.innerHTML = "<span>" + esc(question) + "</span>" +
      "<button type='button' class='btn btn-small " + (opts.calm ? "btn-gold" : "btn-red") + "'>" + esc(opts.yes || "Yes") + "</button>" +
      "<button type='button' class='btn btn-small btn-ghost'>Cancel</button>";
    const [yes, no] = wrap.querySelectorAll("button");
    btn.replaceWith(wrap);
    no.onclick = () => wrap.replaceWith(btn);
    yes.onclick = async () => {
      yes.disabled = no.disabled = true;
      try { await onYes(); } finally { if (wrap.isConnected) wrap.replaceWith(btn); }
    };
    yes.focus();
  }

  // ---------- copy ----------
  async function copyText(text, btn) {
    let ok = false;
    try {
      if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); ok = true; }
    } catch (e) { ok = false; }
    if (!ok) {
      const ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", "");
      ta.style.position = "fixed"; ta.style.top = "-1000px"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select(); ta.setSelectionRange(0, text.length);
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove();
    }
    if (btn) {
      const old = btn.textContent;
      btn.textContent = ok ? "Copied ✓" : "Copy failed";
      setTimeout(() => { btn.textContent = old; }, 1600);
    }
    if (!ok) toast("Couldn't copy. Select the text and copy by hand.");
  }

  // ---------- markdown (escape first, then a small safe subset) ----------
  function mdInline(src) {
    let s = esc(src);
    const stash = [];
    const keep = (html) => "\u0000" + (stash.push(html) - 1) + "\u0000";
    s = s.replace(/`([^`]+)`/g, (m, c) => keep("<code>" + c + "</code>"));
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, t, u) => {
      const url = safeUrl(u.replace(/&amp;/g, "&"));
      return keep("<a href=\"" + esc(url) + "\" target=\"_blank\" rel=\"noopener noreferrer\">" + t + "</a>");
    });
    s = s.replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:!?'"])/g, (m, pre, u) => {
      const url = u.replace(/&amp;/g, "&");
      return pre + keep("<a href=\"" + esc(url) + "\" target=\"_blank\" rel=\"noopener noreferrer\">" + u + "</a>");
    });
    s = s.replace(/\*\*([^*]+?)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/__([^_]+?)__/g, "<strong>$1</strong>");
    s = s.replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\w)/g, "$1<em>$2</em>");
    s = s.replace(/(^|[^_\w])_([^_\s][^_]*?)_(?!\w)/g, "$1<em>$2</em>");
    s = s.replace(/~~([^~]+)~~/g, "<del>$1</del>");
    s = s.replace(/\u0000(\d+)\u0000/g, (m, i) => stash[+i]);
    return s;
  }
  function splitRow(line) {
    let l = line.trim();
    if (l.startsWith("|")) l = l.slice(1);
    if (l.endsWith("|") && !l.endsWith("\\|")) l = l.slice(0, -1);
    const cells = []; let cur = "";
    for (let i = 0; i < l.length; i++) {
      if (l[i] === "\\" && l[i + 1] === "|") { cur += "|"; i++; continue; }
      if (l[i] === "|") { cells.push(cur.trim()); cur = ""; continue; }
      cur += l[i];
    }
    cells.push(cur.trim());
    return cells;
  }
  function md(src, cls) {
    const lines = String(src || "").replace(/\r\n?/g, "\n").split("\n");
    const out = [];
    let i = 0;
    const isTableSep = (l) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l || "");
    const listRe = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
    while (i < lines.length) {
      const line = lines[i];
      if (/^\s*```/.test(line)) {
        const buf = []; i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) { buf.push(lines[i]); i++; }
        i++;
        out.push("<pre><code>" + esc(buf.join("\n")) + "</code></pre>");
        continue;
      }
      if (!line.trim()) { i++; continue; }
      let m = /^(#{1,6})\s+(.*?)\s*#*\s*$/.exec(line);
      if (m) { const n = m[1].length; out.push("<h" + n + ">" + mdInline(m[2]) + "</h" + n + ">"); i++; continue; }
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { out.push("<hr>"); i++; continue; }
      if (line.includes("|") && isTableSep(lines[i + 1])) {
        const head = splitRow(line);
        const aligns = splitRow(lines[i + 1]).map((c) => /^:-+:$/.test(c) ? "center" : /-+:$/.test(c) ? "right" : "");
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim() && lines[i].includes("|")) { rows.push(splitRow(lines[i])); i++; }
        const al = (k) => aligns[k] ? " style=\"text-align:" + aligns[k] + "\"" : "";
        let t = "<div class=\"table-wrap\"><table><thead><tr>" + head.map((c, k) => "<th" + al(k) + ">" + mdInline(c) + "</th>").join("") + "</tr></thead><tbody>";
        rows.forEach((r) => {
          t += "<tr>" + head.map((_, k) => "<td" + al(k) + ">" + mdInline(r[k] || "") + "</td>").join("") + "</tr>";
        });
        out.push(t + "</tbody></table></div>");
        continue;
      }
      if (/^\s*>/.test(line)) {
        const buf = [];
        while (i < lines.length && /^\s*>/.test(lines[i])) { buf.push(lines[i].replace(/^\s*>\s?/, "")); i++; }
        out.push("<blockquote>" + md(buf.join("\n")) + "</blockquote>");
        continue;
      }
      if (listRe.test(line)) {
        // nested lists by indentation
        const stack = [];
        let html = "";
        while (i < lines.length && (listRe.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && stack.length))) {
          const lm = listRe.exec(lines[i]);
          if (!lm) { html += " " + mdInline(lines[i].trim()); i++; continue; }
          const indent = lm[1].replace(/\t/g, "    ").length;
          const type = /\d/.test(lm[2]) ? "ol" : "ul";
          while (stack.length && indent < stack[stack.length - 1].indent) { html += "</li></" + stack.pop().type + ">"; }
          const top = stack[stack.length - 1];
          if (!top || indent > top.indent) {
            stack.push({ indent, type });
            html += "<" + type + ">";
          } else {
            html += "</li>";
          }
          let body = lm[3];
          const cb = /^\[([ xX])\]\s+(.*)$/.exec(body);
          if (cb) body = (cb[1] === " " ? "☐ " : "☑ ") + cb[2];
          html += "<li>" + mdInline(body);
          i++;
        }
        while (stack.length) html += "</li></" + stack.pop().type + ">";
        out.push(html);
        continue;
      }
      const buf = [line];
      i++;
      while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|\s*```|\s*>|\s*([-*_])(\s*\2){2,}\s*$)/.test(lines[i]) &&
        !listRe.test(lines[i]) && !(lines[i].includes("|") && isTableSep(lines[i + 1]))) { buf.push(lines[i]); i++; }
      out.push("<p>" + buf.map(mdInline).join("<br>") + "</p>");
    }
    return "<div class=\"md" + (cls ? " " + cls : "") + "\">" + out.join("\n") + "</div>";
  }

  // ---------- small render helpers ----------
  function needsBadge(what) { return what ? "<span class=\"badge\">" + esc(NEEDS_LABEL[what] || what) + "</span>" : ""; }
  function reviewChip(r) {
    const st = (r && r.state) || "pending";
    const cls = st === "approved" ? "green" : (st === "changes" || st === "rejected") ? "red" : "gold";
    return "<span class=\"chip " + cls + "\">" + esc(REVIEW_LABEL[st] || st) + "</span>";
  }
  function jobChip(st) {
    const cls = st === "done" ? "green" : st === "failed" ? "red" : st === "stopped" ? "" : "gold";
    const label = st === "done" ? "Done" : st === "failed" ? "Failed" : st === "stopped" ? "Stopped" : "Running";
    return "<span class=\"chip " + cls + "\">" + label + "</span>";
  }
  function setMain(html) { $("#main").innerHTML = html; }
  function epLink(id, tab) { return "#/episode/" + encodeURIComponent(id) + (tab ? "/" + tab : ""); }

  // ---------- routing ----------
  function parseRoute() {
    const h = (location.hash || "#/board").replace(/^#\/?/, "");
    const parts = h.split("/").map((p) => { try { return decodeURIComponent(p); } catch (e) { return p; } });
    if (parts[0] === "episode" && parts[1]) {
      const tab = TABS.concat(PURANA_TABS).some((t) => t[0] === parts[2]) ? parts[2] : "review";
      return { view: "episode", id: parts[1], tab };
    }
    if (["board", "topics", "tracking", "jobs", "setup", "faces", "upload"].includes(parts[0])) return { view: parts[0] };
    return { view: "board" };
  }

  // ---------- channel setup: Claude asks in the chat, the page shows what it has written down ----------
  async function renderSetup(quiet) {
    let st;
    try { st = await GET("/api/setup"); } catch (e) { if (!quiet) setMain("<div class=\"empty\">Couldn't load the setup: " + esc(e.message) + "</div>"); return; }
    if (state.route.view !== "setup") return;
    const key = st.setup + "|" + st.started + "|" + st.profile.length;
    if (quiet && key === state.setupKey) return;
    state.setupKey = key;
    const c = state.channel || {};
    const done = st.setup !== "draft";
    const step = (n, t, d, on) => "<li class=\"" + (on ? "on" : "") + "\"><span class=\"setup-n\">" + n + "</span><span><b>" + t + "</b><small>" + d + "</small></span></li>";
    setMain("<div class=\"page-head\"><div><h1>" + (done ? "This channel is set up" : "Set up " + esc(c.name || "this channel")) + "</h1>" +
      "<p class=\"lede\">" + (done ? "Claude knows what this channel is for. You can change any of it later: ask in the chat, or edit the notes below."
        : "Claude asks a few questions in the chat, tells you what it understood, and saves it once you say it is right. Nothing here is final: all of it can be changed later.") + "</p></div>" +
      "<div class=\"btn-row\">" + (done ? "<a class=\"btn btn-gold\" href=\"#/board\">Go to the channel home</a>" : (st.started ? "" : "<button class=\"btn btn-gold\" id=\"setup-go\" type=\"button\">Start the conversation</button>")) + "</div></div>" +
      "<ol class=\"setup-steps\">" +
        step(1, "Answer a few questions", "What you want from the channel, who it is for, what kinds of videos to try.", !done && st.started) +
        step(2, "Check what Claude understood", "It sends a short summary. Say what to change, or that it is right.", false) +
        step(3, "Saved", "Claude writes the channel notes below and uses them for every episode.", done) + "</ol>" +
      "<section class=\"panel\"><div class=\"box-head\"><h3>Channel notes</h3><span class=\"chip" + (done ? " green" : " gold") + "\">" + (done ? "Saved" : "Draft") + "</span></div>" +
      "<p class=\"muted small\" style=\"margin-top:0\">This is the file Claude reads before making anything for this channel (CHANNEL.md). Lines marked ASK are still open.</p>" +
      md(st.profile) + "</section>");
    document.body.classList.toggle("setup-mode", !done);
    openChat();
    const go = $("#setup-go");
    const start = async () => { try { await POST("/api/setup/start", {}); state.setupKey = ""; loadChat(); renderSetup(true); } catch (e) { toast(e.message); } };
    if (go) go.onclick = start;
    if (!done && !st.started && !state.setupAuto) { state.setupAuto = true; start(); }   // arriving from "Add channel": begin at once
    clearInterval(state.setupTimer);
    state.setupTimer = setInterval(() => { if (state.route.view === "setup") renderSetup(true); else { clearInterval(state.setupTimer); document.body.classList.remove("setup-mode"); } }, 4000);
  }

  async function route() {
    const prev = state.route;
    state.route = parseRoute();
    if (state.route.view !== "setup") document.body.classList.remove("setup-mode");
    $$("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.nav === (state.route.view === "episode" ? "board" : state.route.view)));
    const scope = state.route.view === "episode" ? state.route.id : "global";
    if (scope !== state.chatScope) setChatScope(scope);
    const sameEp = prev && prev.view === "episode" && state.route.view === "episode" && prev.id === state.route.id;
    if (!sameEp) { state.detail = null; state.detailKey = ""; }
    state.routeError = false;
    try {
      switch (state.route.view) {
        case "setup": await renderSetup(); break;
        case "board": await renderBoard(); break;
        case "topics": await renderTopics(); break;
        case "tracking": await renderTracking(); break;
        case "jobs": await renderJobs(); break;
        case "faces": await renderFacesPage(); break;
        case "upload": renderUploadPage(); break;
        case "episode": await renderEpisode(!sameEp); break;
      }
    } catch (e) {
      state.routeError = true;
      setMain("<div class=\"empty\">Couldn't load this page: " + esc(e.message) + " It will retry in a few seconds.</div>");
    }
    if (!sameEp) window.scrollTo(0, 0);
  }

  // ---------- episodes (polled) ----------
  async function loadEpisodes() {
    const eps = await GET("/api/episodes");
    state.episodes = Array.isArray(eps) ? eps : [];
    const key = JSON.stringify(state.episodes);
    const changed = key !== state.episodesKey;
    state.episodesKey = key;
    const n = state.episodes.filter((e) => e.needs_you).length;
    $("#needs-num").textContent = n;
    $(".needs-label").textContent = " waiting for you";
    $("#needs-count").classList.toggle("has", n > 0);
    $("#needs-count").title = n ? n + " thing(s) waiting for you" : "Nothing waiting for you";
    return changed;
  }

  function userIsBusy() {
    const a = document.activeElement;
    if (a && $("#main").contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) return true;
    if ($("#main .confirm-inline") || unsavedTexts()) return true;
    if ($$("#main .note-box").some((b) => !b.hidden)) return true;
    const v = $("#main video");
    if (v && !v.paused) return true;
    return false;
  }

  async function pollEpisodes() {
    let changed = false;
    try { changed = await loadEpisodes(); } catch (e) { return; }
    if (state.routeError) { state.route = { view: "_" }; route(); return; }
    const v = state.route.view;
    if (v === "board" && changed && !userIsBusy()) renderBoard(true);
    else if (v === "tracking" && changed && !userIsBusy()) renderTracking();
    else if (v === "episode") {
      const ep = state.episodes.find((e) => e.id === state.route.id);
      const d = state.detail;
      if (ep && d && (ep.updated_at !== d._updated_at || ep.stage !== d.stage || ep.needs_what !== d.needs_what)) {
        refreshEpisode();
      } else if (state.staleDetail && !userIsBusy()) {
        refreshEpisode();
      }
    }
  }

  // ---------- board ----------
  // ---------- channel home: summary, what is waiting, views chart, every episode in one table ----------
  const ARROW = "<svg class=\"i\" viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M8 16 16 8M9 8h7v7\"/></svg>";
  const SEARCH = "<svg class=\"i\" viewBox=\"0 0 24 24\" aria-hidden=\"true\"><circle cx=\"11\" cy=\"11\" r=\"6.5\"/><path d=\"m20 20-4.2-4.2\"/></svg>";
  function epGroup(e) { return e.needs_you ? "waiting" : e.stage === "posted" ? "posted" : e.stage === "ready" ? "ready" : "making"; }
  const GROUP_LABEL = { waiting: "Waiting for you", making: "In production", ready: "Ready to post", posted: "Posted" };
  function viewsChart(posted) {
    const rows = posted.filter((e) => e.views != null).sort((a, b) => String(a.posted_at).localeCompare(String(b.posted_at))).slice(-8);
    if (!rows.length) return "<p class=\"muted small\" style=\"margin:auto 0\">Views appear here after the first reel is posted and its numbers are pulled.</p>";
    const max = Math.max.apply(null, rows.map((e) => e.views)) || 1;
    return "<div class=\"bars\">" + rows.map((e) =>
      "<a class=\"bar-col\" href=\"" + epLink(e.id, "tracking") + "\" title=\"" + esc(e.title) + "\"><span class=\"bar-val\">" + num(e.views) + "</span>" +
      "<i style=\"height:" + Math.max(4, Math.round(e.views / max * 100)) + "%\"></i><span class=\"bar-lab\">" + esc(e.id.slice(0, 4)) + "</span></a>").join("") + "</div>";
  }
  function epRow(e) {
    const g = epGroup(e);
    const thumb = e.thumb ? "<img src=\"" + esc(e.thumb) + "\" alt=\"\" loading=\"lazy\">" : "<span class=\"ep-nothumb\"></span>";
    return "<a class=\"ep-row\" href=\"" + epLink(e.id, e.needs_you ? NEEDS_TAB[e.needs_what] : "") + "\">" +
      "<span class=\"ep-cell ep-title\">" + thumb + "<span><b>" + esc(e.title) + "</b><small>" + esc(e.id.slice(0, 4)) + "</small></span></span>" +
      "<span class=\"ep-cell\"><span class=\"pill " + g + "\">" + esc(e.needs_you ? (NEEDS_LABEL[e.needs_what] || "Take a look") : (e.scheduled_at && !e.posted_at ? "🕒 " + fmtDate(e.scheduled_at) : (STAGE_LABEL[e.stage] || e.stage))) + "</span></span>" +
      "<span class=\"ep-cell muted hide-s\">" + esc(e.uploaded ? "uploaded" : e.style || "–") + "</span>" +
      "<span class=\"ep-cell num hide-s\">" + (e.views != null ? num(e.views) : "–") + "</span>" +
      "<span class=\"ep-cell muted hide-s\">" + esc(ago(e.updated_at)) + "</span>" +
      "<span class=\"ep-cell ep-go\"><span class=\"round-btn\">" + ARROW + "</span></span></a>";
  }
  function drawEpTable() {
    const el = $("#ep-table");
    if (!el) return;
    const f = state.boardFilter || "all", q = (state.boardQuery || "").trim().toLowerCase();
    const live = state.episodes.filter((e) => !["archived", "rejected"].includes(e.stage));
    const list = live.filter((e) => (f === "all" || epGroup(e) === f) && (!q || (e.title + " " + e.id).toLowerCase().includes(q)));
    el.innerHTML = list.length
      ? "<div class=\"ep-head-row\"><span>Episode</span><span>Status</span><span class=\"hide-s\">Style</span><span class=\"num hide-s\">Views</span><span class=\"hide-s\">Updated</span><span></span></div>" + list.map(epRow).join("")
      : "<p class=\"muted\" style=\"padding:28px 20px;margin:0\">" + (live.length ? "No episode matches. Clear the search or pick another filter." : "No episodes yet. Find topics, queue one, and start it from the Topics page.") + "</p>";
    $$("[data-filter]").forEach((b) => b.classList.toggle("on", b.dataset.filter === f));
  }
  async function renderBoard(fromPoll) {
    if (fromPoll && document.activeElement && document.activeElement.id === "ep-search") { drawEpTable(); return; }
    if (!fromPoll) await loadEpisodes();
    const eps = state.episodes;
    const live = eps.filter((e) => !["archived", "rejected"].includes(e.stage));
    const needs = live.filter((e) => e.needs_you);
    const count = (g) => live.filter((e) => epGroup(e) === g).length;
    const posted = live.filter((e) => e.stage === "posted");
    const totalViews = posted.reduce((a, e) => a + (e.views || 0), 0);
    const c = state.channel || {};
    const stat = (g, n, note, href, hi) => "<a class=\"stat" + (hi ? " hi" : "") + "\" href=\"" + href + "\"><span class=\"stat-top\"><span>" + GROUP_LABEL[g] + "</span><span class=\"round-btn\">" + ARROW + "</span></span>" +
      "<span class=\"stat-num\">" + n + "</span><span class=\"stat-note\">" + note + "</span></a>";
    let html = "<div class=\"page-head\"><div><h1>" + esc(c.name || "Channel") + "</h1><p class=\"lede\">What is happening on this channel right now.</p></div><div class=\"btn-row\">" +
      "<span id=\"find-wrap\"><button class=\"btn\" id=\"find-topics\" type=\"button\">Find topics</button></span>" +
      "<a class=\"btn\" href=\"#/upload\">Upload a video</a>" +
      "<a class=\"btn btn-gold\" href=\"#/topics\">New episode</a></div></div>" +
      "<div id=\"find-status\"></div><div id=\"tg-panel\"></div>";
    if (c.setup === "draft") html += "<section class=\"panel wait\" style=\"grid-template-columns:1fr auto\"><div><b>This channel is not set up yet.</b><div class=\"muted small\">Claude needs to know what the channel is for before it makes anything.</div></div><a class=\"btn btn-gold\" href=\"#/setup\">Continue the setup</a></section>";
    html += "<div class=\"over\"><div class=\"stats\">" +
      stat("waiting", needs.length, needs.length === 1 ? "decision for you" : "decisions for you", "#/board", needs.length > 0) +
      stat("making", count("making"), "being made", "#/board") +
      stat("ready", count("ready"), "approved, not posted yet", "#/board") +
      stat("posted", posted.length, num(totalViews) + " views in total", "#/tracking") + "</div>" +
      "<section class=\"panel chart-card\"><div class=\"stat-top\"><span><b>Views</b> <span class=\"muted small\">latest reels</span></span><a class=\"round-btn inv\" href=\"#/tracking\" aria-label=\"Open tracking\">" + ARROW + "</a></div>" + viewsChart(posted) + "</section></div>";
    if (needs.length) {
      html += "<section class=\"panel wait\"><div class=\"wait-head\"><span class=\"wait-num\">" + needs.length + "</span><span>" + (needs.length === 1 ? "decision is" : "decisions are") + " <em>waiting for you</em></span></div><div class=\"wait-list\">" +
        needs.map((e) => "<a class=\"wait-row\" href=\"" + epLink(e.id, NEEDS_TAB[e.needs_what]) + "\"><span><b>" + esc(NEEDS_LABEL[e.needs_what] || "Take a look") + "</b><small>" + esc(e.title) + "</small></span><span class=\"round-btn inv\">" + ARROW + "</span></a>").join("") +
        "</div></section>";
    }
    html += "<div class=\"list-bar\"><h2>Episodes <span class=\"muted\">" + live.length + "</span></h2>" +
      "<label class=\"search\">" + SEARCH + "<input id=\"ep-search\" type=\"text\" placeholder=\"Search episodes\" value=\"" + esc(state.boardQuery || "") + "\" aria-label=\"Search episodes\"></label>" +
      "<div class=\"seg\">" + [["all", "All"], ["waiting", "Waiting"], ["making", "In production"], ["ready", "Ready"], ["posted", "Posted"]].map(([k, l]) =>
        "<button type=\"button\" data-filter=\"" + k + "\">" + l + "</button>").join("") + "</div></div>" +
      "<section class=\"ep-table\" id=\"ep-table\"></section>";
    const arc = eps.filter((e) => e.stage === "archived");
    if (arc.length) {
      html += "<details class=\"rejected-list\"><summary>Archived (" + arc.length + ")</summary><div class=\"rejected-items\">" +
        arc.map((e) => "<a class=\"need-item\" href=\"" + epLink(e.id, "tracking") + "\"><div style=\"min-width:0\"><strong>" + esc(e.id) + "</strong><span>" + esc(e.title) + "</span></div></a>").join("") +
        "</div></details>";
    }
    const rej = eps.filter((e) => e.stage === "rejected");
    if (rej.length) {
      html += "<details class=\"rejected-list\"><summary>Rejected (" + rej.length + ")</summary><div class=\"rejected-items\">" +
        rej.map((e) => "<a class=\"need-item\" href=\"" + epLink(e.id, "review") + "\"><div style=\"min-width:0\"><strong>" + esc(e.id) + "</strong><span>" + esc(e.title) + "</span></div></a>").join("") +
        "</div></details>";
    }
    setMain(html);
    drawEpTable();
    $$("[data-filter]").forEach((b) => { b.onclick = () => { state.boardFilter = b.dataset.filter; drawEpTable(); }; });
    $("#ep-search").oninput = (ev) => { state.boardQuery = ev.target.value; drawEpTable(); };
    const running = Object.keys(state.jobPollers).map((id) => state.jobCache[id]).find((j) => j && j.action === "scout_fetch");
    if (running) showFindStatus(running);
    $("#find-topics").onclick = findTopics;
    drawTelegramPanel();
  }
  async function drawTelegramPanel() {
    const el = $("#tg-panel");
    if (!el) return;
    let t;
    try { t = await GET("/api/telegram/status"); } catch (e) { return; }
    if (!t.configured) { el.innerHTML = "<div class=\"panel small muted\" style=\"margin-bottom:16px\">Approve from your phone with Telegram: not set up yet. " + (state.channel && state.channel.hub ? "<a href=\"" + esc(state.channel.hub) + "/#steps/" + esc(state.channel.slug) + "/telegram\">Show me the steps</a>" : "The steps are on the home page, under this channel's keys.") + "</div>"; return; }
    if (!t.paired) {
      el.innerHTML = "<div class=\"panel gate\" style=\"margin-bottom:16px\"><h2>Link Telegram</h2><p>Send this code to your bot" + (t.bot ? " <b>@" + esc(t.bot) + "</b>" : "") +
        " in Telegram: <span class=\"tg-code\">" + esc(t.pair_code) + "</span></p><p class=\"small muted\">Only the chat that sends this code can approve. Refresh this page after sending.</p></div>";
      return;
    }
    el.innerHTML = "<div class=\"panel small\" style=\"margin-bottom:16px\">📲 Telegram linked" + (t.bot ? " (@" + esc(t.bot) + ")" : "") +
      ": storyboards and videos waiting for you are sent there with Approve / Changes buttons. <span id=\"tg-unpair-wrap\"><button class=\"btn btn-small btn-ghost\" type=\"button\" id=\"tg-unpair\">Unlink</button></span></div>";
    $("#tg-unpair").onclick = (ev) => confirmInline(ev.currentTarget, "Unlink Telegram?", async () => { await POST("/api/telegram/unpair", {}); drawTelegramPanel(); }, { yes: "Unlink" });
  }
  function cardHtml(e) {
    const thumb = e.thumb ? " style=\"background-image:url('" + esc(e.thumb) + "')\"" : "";
    return "<a class=\"card" + (e.needs_you ? " needs" : "") + "\" href=\"" + epLink(e.id, e.needs_you ? NEEDS_TAB[e.needs_what] : "") + "\">" +
      "<div class=\"card-thumb\"" + thumb + ">" + (e.thumb ? "" : "no photo yet") + "</div>" +
      "<div class=\"card-body\"><div class=\"card-id\">" + esc(e.id) + "</div><div class=\"card-title\">" + esc(e.title) + "</div>" +
      (e.needs_you ? needsBadge(e.needs_what) : e.scheduled_at && !e.posted_at ? "<span class=\"small\">🕒 Posts " + esc(fmtDate(e.scheduled_at)) + "</span>" : "<span class=\"muted small\">" + esc(ago(e.updated_at)) + "</span>") +
      "</div></a>";
  }
  async function findTopics() {
    const btn = $("#find-topics");
    btn.disabled = true;
    try {
      const r = await POST("/api/jobs", { action: "scout_fetch" });
      const job = { job_id: r.job_id, action: "scout_fetch", state: "running" };
      state.jobCache[r.job_id] = job;
      showFindStatus(job);
      watchJob(r.job_id, async (j) => {
        showFindStatus(j);
        if (j.state === "done") {
          await sendChat("global", SCORE_PROMPT, { open: true });
        } else if (j.state === "failed") {
          toast("Fetching topics failed. See the Jobs page for the log.");
        }
      });
    } catch (e) {
      toast(e.message);
      btn.disabled = false;
    }
  }
  function showFindStatus(j) {
    const el = $("#find-status");
    if (!el) return;
    const btn = $("#find-topics");
    if (j.state === "running") {
      el.innerHTML = "<div class=\"panel\" style=\"margin-bottom:16px\"><span class=\"spinner\" style=\"display:inline-block;vertical-align:middle\"></span> Reading this channel's topic sources… then Claude researches and scores the topics (watch the chat).</div>";
      if (btn) btn.disabled = true;
    } else if (j.state === "done") {
      el.innerHTML = "<div class=\"panel\" style=\"margin-bottom:16px\">Sources read. Claude is researching and scoring topics for this channel now; the shortlist will show on the <a href=\"#/topics\">Topics</a> page.</div>";
      if (btn) btn.disabled = false;
    } else {
      el.innerHTML = "<div class=\"panel\" style=\"margin-bottom:16px;border-color:var(--red)\">Fetching topics failed. <a href=\"#/jobs\">See the log</a>.</div>";
      if (btn) btn.disabled = false;
    }
  }

  // ---------- topics ----------
  // ---------- topics: what is made next (the queue) on top, then every idea as a compact row that opens for detail ----------
  function topicDays(t) { return t.post_by ? Math.ceil((new Date(t.post_by + "T23:59:00") - new Date()) / 86400000) : null; }
  function topicDue(t) {
    const d = topicDays(t);
    if (d == null) return "";
    const day = new Date(t.post_by + "T12:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
    return "<span class=\"pill " + (d <= 7 ? "ready" : "making") + "\">Post by " + esc(day) + (d < 0 ? ", date passed" : d === 0 ? ", today" : ", " + d + " day" + (d === 1 ? "" : "s") + " left") + "</span>";
  }
  async function renderTopics() {
    const data = await GET("/api/topics");
    const items = (data && data.items) || [];
    let rs = null, cfg = null, sty = null, au = null;
    try { rs = await GET("/api/runner/status"); } catch (e) { /* older server */ }
    try { au = await GET("/api/automation"); } catch (e) { /* older server */ }
    const auto = !!(au && au.config && au.config.enabled);
    try { cfg = await GET("/api/settings"); sty = state.styles || (state.styles = await GET("/api/styles")); } catch (e) { /* older server */ }
    const by = (st) => items.filter((t) => (t.status || "new") === st);
    const queue = by("queued").sort((a, b) => (a.queue_rank || 99) - (b.queue_rank || 99));
    const groups = { new: by("new"), picked: by("picked"), skipped: by("skipped") };
    const f = groups[state.topicFilter] ? state.topicFilter : "new";
    const sort = state.topicSort || "score";
    const list = groups[f].slice().sort((a, b) => sort === "date"
      ? (topicDays(a) == null ? 9999 : topicDays(a)) - (topicDays(b) == null ? 9999 : topicDays(b)) || ((b.scores || {}).total || 0) - ((a.scores || {}).total || 0)
      : ((b.scores || {}).total || 0) - ((a.scores || {}).total || 0));

    let html = "<div class=\"page-head\"><div><h1>Topics</h1><p class=\"lede\">Queue the stories you want made. The top of the queue is made next.</p></div>" +
      "<div class=\"btn-row\"><a class=\"btn\" href=\"#/upload\">Upload a video</a><span id=\"find-wrap\"><button class=\"btn btn-gold\" id=\"find-topics\" type=\"button\">Find topics</button></span></div></div>" +
      "<div id=\"find-status\"></div>";

    // 1. Up next: the queue, with what the runner will do and when
    if (rs) {
      const pub = (cfg && cfg.publish) || {};
      const styleName = rs.style && rs.style !== "ask" ? ((sty && (sty.styles || []).find((s) => s.id === rs.style)) || {}).label || rs.style : null;
      const when = auto ? autoWhen(au)
        : rs.enabled
        ? "Every day at <b>" + esc(rs.time) + "</b> the top topic is made" + (styleName ? " in <b>" + esc(styleName) + "</b>." : ", after you choose its art style.")
        : "The daily runner is <b>off</b>. Topics are made only when you start one.";
      html += "<section class=\"panel upnext\"><div class=\"box-head\"><h2>Up next <span class=\"muted\">" + queue.length + "</span></h2>" +
        (auto ? "<span class=\"chip\">🤖 Full automation on</span></div>" :
        "<span id=\"run-now-wrap\"><button class=\"btn btn-small" + (queue.length ? " btn-gold" : "") + "\" type=\"button\" id=\"run-now\"" + (queue.length ? "" : " disabled") + ">Start the next one now</button></span></div>") +
        (queue.length ? "<ol class=\"q-list\">" + queue.map((t, i) =>
          "<li class=\"q-row\"><span class=\"q-n\">" + (i + 1) + "</span><span class=\"q-title\"><b>" + esc(t.title) + "</b>" + topicDue(t) + "</span>" +
          "<span class=\"q-act\"><button class=\"round-btn\" type=\"button\" data-queue=\"up:" + esc(t.id) + "\" aria-label=\"Move up\" title=\"Move up\"" + (i === 0 ? " disabled" : "") + ">↑</button>" +
          "<button class=\"round-btn\" type=\"button\" data-queue=\"down:" + esc(t.id) + "\" aria-label=\"Move down\" title=\"Move down\"" + (i === queue.length - 1 ? " disabled" : "") + ">↓</button>" +
          "<button class=\"btn btn-small btn-ghost\" type=\"button\" data-queue=\"remove:" + esc(t.id) + "\">Remove</button></span></li>").join("") + "</ol>"
          : "<p class=\"muted\" style=\"margin:4px 0 0\">Nothing is queued. Press <b>Add to queue</b> on a topic below.</p>") +
        (auto ? "<p class=\"small\" style=\"margin:10px 0 0\">" + when + "</p></section>" :
        "<details class=\"sched\"" + (state.schedOpen ? " open" : "") + " id=\"sched\"><summary><span>" + when +
          " <span class=\"muted\">Posting: " + (pub.enabled ? "one approved reel a day at " + esc(pub.time || "20:30") : "by hand") + ".</span></span><span class=\"btn btn-small btn-ghost\">Change schedule</span></summary>" +
          (cfg && sty ? scheduleFormHtml(rs, cfg, sty) : "") + "</details></section>");
    }
    if (au && sty) html += automationHtml(au, sty);

    // 2. Every idea, compact; a row opens for the story, the timing and the scores
    if (!items.length) {
      html += "<div class=\"empty\" style=\"margin-top:14px\">No topics yet. Press <b>Find topics</b>, or ask Claude in the chat to research some for this channel.</div>";
      setMain(html);
    } else {
      html += "<div class=\"list-bar\"><h2>Ideas</h2>" +
        "<div class=\"seg\">" + [["new", "Suggested"], ["picked", "Made"], ["skipped", "Skipped"]].map(([k, l]) =>
          "<button type=\"button\" data-tfilter=\"" + k + "\" class=\"" + (k === f ? "on" : "") + "\">" + l + " " + groups[k].length + "</button>").join("") + "</div>" +
        "<div class=\"seg\">" + [["score", "Best first"], ["date", "Soonest date first"]].map(([k, l]) =>
          "<button type=\"button\" data-tsort=\"" + k + "\" class=\"" + (k === sort ? "on" : "") + "\">" + l + "</button>").join("") + "</div></div>" +
        (list.length ? "<section class=\"t-list\">" + list.map(topicHtml).join("") + "</section>"
          : "<div class=\"empty\">" + (f === "new" ? "Every suggestion is queued, made or skipped. Press <b>Find topics</b> for more." : "Nothing here yet.") + "</div>") +
        "<p class=\"muted small\" style=\"margin-top:12px\">Shortlist " + (data.generated_at ? "scored " + esc(fmtDate(data.generated_at)) : "not scored yet") + ".</p>";
      setMain(html);
    }
    $("#find-topics").onclick = findTopics;
    const running = Object.keys(state.jobPollers).map((id) => state.jobCache[id]).find((j) => j && j.action === "scout_fetch");
    if (running) showFindStatus(running);
    $$("[data-tfilter]").forEach((b) => { b.onclick = () => { state.topicFilter = b.dataset.tfilter; renderTopics(); }; });
    $$("[data-tsort]").forEach((b) => { b.onclick = () => { state.topicSort = b.dataset.tsort; renderTopics(); }; });
    const sd = $("#sched");
    if (sd) sd.ontoggle = () => { state.schedOpen = sd.open; };
    $$("[data-queue]").forEach((b) => {
      b.onclick = async (ev) => {
        ev.preventDefault();
        const [op, id] = b.dataset.queue.split(":");
        b.disabled = true;
        try { await POST("/api/topics/queue", { id, op }); if (op === "add") toast("Added to the queue.", "ok"); renderTopics(); } catch (e) { toast(e.message); b.disabled = false; }
      };
    });
    const sf = $("#sched-save");
    if (sf) sf.onclick = async () => {
      sf.disabled = true;
      try {
        await POST("/api/settings", {
          runner: { time: $("#sched-time").value, enabled: $("#sched-on").checked, style: $("#sched-style").value },
          publish: { time: $("#pub-time").value, enabled: $("#pub-on").checked, trial: $("#pub-trial").value },
        });
        state.schedOpen = false;
        toast("Schedule saved.", "ok"); renderTopics();
      } catch (e) { toast(e.message); sf.disabled = false; }
    };
    bindAutomation(au);
    const rn = $("#run-now");
    if (rn) rn.onclick = (ev) => confirmInline(ev.currentTarget, "Start the top queued topic now?", async () => {
      try { const r = await POST("/api/runner/run", {}); toast(r.started ? "Started. Choose its art style when it asks." : "Nothing started (see the runner log).", "ok"); renderTopics(); }
      catch (e) { toast(e.message); }
    }, { yes: "Start", calm: true });
    $$("[data-pick]").forEach((b) => { b.onclick = (ev) => { ev.preventDefault(); pickTopic(b.dataset.pick, b); }; });
    $$("[data-skip]").forEach((b) => { b.onclick = (ev) => { ev.preventDefault(); skipTopic(b.dataset.skip, b); }; });
  }
  function scheduleFormHtml(rs, cfg, sty) {
    const pub = cfg.publish || {};
    const opts = [["ask", "Ask me each time"]].concat((sty.styles || []).filter((s) => s.available || s.id === rs.style).map((s) => [s.id, s.label]));
    return "<div class=\"sched-grid\">" +
        "<label class=\"sched-check\"><input type=\"checkbox\" id=\"sched-on\"" + (rs.enabled ? " checked" : "") + "> Make one topic every day</label>" +
        "<label>Start at<input type=\"time\" id=\"sched-time\" value=\"" + esc(rs.time || "07:00") + "\"></label>" +
        "<label>Art style<select id=\"sched-style\">" + opts.map(([v, l]) => "<option value=\"" + esc(v) + "\"" + ((rs.style || "ask") === v ? " selected" : "") + ">" + esc(l) + "</option>").join("") + "</select></label>" +
        "<label class=\"sched-check\"><input type=\"checkbox\" id=\"pub-on\"" + (pub.enabled ? " checked" : "") + "> Post one approved reel a day</label>" +
        "<label>Post at<input type=\"time\" id=\"pub-time\" value=\"" + esc(pub.time || "20:30") + "\"></label>" +
        "<label>Post as<select id=\"pub-trial\">" + [["off", "Normal reel"], ["manual", "Trial reel, I share it later"], ["auto", "Trial reel, shared if it does well"]].map(([v, l]) => "<option value=\"" + v + "\"" + ((pub.trial || "off") === v ? " selected" : "") + ">" + l + "</option>").join("") + "</select></label>" +
      "</div><div class=\"btn-row\"><button class=\"btn btn-small btn-gold\" type=\"button\" id=\"sched-save\">Save schedule</button>" +
      "<span class=\"muted small\">Times use this computer's clock, and the app must be running then.</span></div>";
  }
  // Full automation (owner, 8 Dec 2026): the queue is the only human step. Server side: "Full automation" in server.py.
  function autoWhen(au) {
    const c = au.config, m = au.makes || [];
    const p = au.post || {};
    const hm = (iso) => iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
    const post = p.outcome === "posted" ? "Today's post is out." : p.outcome ? "No post today (" + esc(p.why || p.outcome) + ")."
      : p.ep ? "Today's post goes out at <b>" + hm(p.post_at) + "</b> unless you answer the Telegram reminder."
      : p.post_at ? "Today's post: reminder at <b>" + hm(p.remind_at) + "</b>, posts at <b>" + hm(p.post_at) + "</b>." : "";
    return "Full automation makes " + m.length + " videos a day at <b>" + m.map((x) => esc(x.at)).join(", ") + "</b> from the top of this queue, " +
      "in a random style from your pool, and posts one a day between " + esc(c.post_from) + " and " + esc(c.post_to) + ". " + post;
  }
  function automationHtml(au, sty) {
    const c = au.config, on = !!c.enabled;
    const pool = new Set(state.autoPool || c.styles || []);
    const all = (sty.styles || []).filter((x) => (x.available && !x.channel_hidden) || pool.has(x.id));
    const groups = [];
    all.forEach((x) => {
      const g = x.frames === "film" ? (x.category || "Film styles") : "Reelsmith styles";
      let gr = groups.find((y) => y[0] === g);
      if (!gr) groups.push(gr = [g, []]);
      gr[1].push(x);
    });
    const lab = (id) => (all.find((x) => x.id === id) || {}).label || id;
    const list = (arr, f) => arr.length ? "<ul class=\"auto-list\">" + arr.map(f).join("") + "</ul>" : "<p class=\"muted small\">None.</p>";
    const status = !on ? "" :
      "<div class=\"auto-grid\">" +
        "<div><h3>Today</h3><ul class=\"auto-list\">" + (au.makes || []).map((m) => "<li>" + esc(m.at) + " · " +
          (m.done ? (m.done.ep ? "<a href=\"" + epLink(m.done.ep) + "\">" + esc(m.done.ep) + "</a> <span class=\"muted\">" + esc(m.done.note || "") + "</span>" : "<span class=\"muted\">" + esc(m.done.note || "") + "</span>") : "<span class=\"muted\">waiting</span>") + "</li>").join("") + "</ul></div>" +
        "<div><h3>Being made <span class=\"muted\">" + au.making.length + "</span></h3>" + list(au.making, (x) => "<li><a href=\"" + epLink(x.id) + "\">" + esc(x.title) + "</a> <span class=\"muted\">" + esc(lab(x.style)) + " · " + esc(x.stage) + "</span></li>") + "</div>" +
        "<div><h3>Ready to post <span class=\"muted\">" + au.ready.length + "</span></h3>" +
          "<p class=\"small " + (au.backlog_full ? "" : "muted") + "\" style=\"margin:0 0 4px\">Backlog " + au.waiting + " / " + esc(c.max_waiting) +
          (au.backlog_full ? ": full, making is paused until a post frees a place." : " (made and being made).") + "</p>" + list(au.ready, (x, i) => "<li><a href=\"" + epLink(x.id) + "\">" + esc(x.title) + "</a> <span class=\"muted\">" + esc(lab(x.style)) + (x.approved ? " · approved" : "") + "</span></li>") + "</div>" +
        (au.failed.length ? "<div><h3>Stopped <span class=\"muted\">" + au.failed.length + "</span></h3>" + list(au.failed, (x) => "<li><a href=\"" + epLink(x.id) + "\">" + esc(x.title) + "</a> <span class=\"muted\">" + esc(x.why || "") + "</span> <button class=\"btn btn-small btn-ghost\" type=\"button\" data-auto-resume=\"" + esc(x.id) + "\">Resume</button></li>") + "</div>" : "") +
      "</div>" +
      (!au.telegram ? "<p class=\"small\">⚠️ Telegram is not linked, so videos post at their time without a reminder. Link it on the Setup page.</p>" : "") +
      (au.queued_topics < 3 ? "<p class=\"small\">⚠️ Only " + au.queued_topics + " topic" + (au.queued_topics === 1 ? "" : "s") + " in the queue: each make takes one, three a day.</p>" : "") +
      (au.log.length ? "<details><summary class=\"small\">Automation log</summary><pre class=\"auto-log\">" + esc(au.log.join("\n")) + "</pre></details>" : "");
    return "<section class=\"panel" + (on ? " auto-on" : "") + "\" id=\"auto\"><div class=\"box-head\"><h2>🤖 Full automation</h2>" +
        "<label class=\"sched-check\"><input type=\"checkbox\" id=\"auto-on\"" + (on ? " checked" : "") + "> " + (on ? "On" : "Off") + "</label></div>" +
      "<p class=\"small\">" + (on ? "" : "When on, your only job is the topic queue. ") +
        "Every day " + esc(c.makes_per_day) + " videos are made, " + esc(c.every_hours) + " hours apart, each in a random style from the pool below, with no storyboard or video approval. " +
        "Making pauses while " + esc(c.max_waiting) + " videos are waiting to post, and starts again as soon as a post frees a place. " +
        "One is posted a day at a random time between " + esc(c.post_from) + " and " + esc(c.post_to) + ". Videos you already approved go first, oldest approval first, with no question. " +
        "Otherwise, " + esc(c.window_hours) + " hours before, Telegram sends the oldest unreviewed video to you to post now, change or drop; " +
        "with no answer it posts as a normal reel. The daily runner and the daily posting job stay off while this is on. " +
        "<b>It spends credits on every video it makes</b> (voice always; images and clips in the Moda styles: see each style's cost).</p>" +
      status +
      "<details class=\"auto-set\"" + (state.autoOpen || !on ? " open" : "") + " id=\"auto-set\"><summary class=\"small\"><b>Settings and style pool</b> <span class=\"muted\">(" + pool.size + " style" + (pool.size === 1 ? "" : "s") + ")</span></summary>" +
        "<div class=\"sched-grid\"><label>First video at<input type=\"time\" id=\"auto-start\" value=\"" + esc(c.start) + "\"></label>" +
        "<label>Post between<input type=\"time\" id=\"auto-from\" value=\"" + esc(c.post_from) + "\"></label>" +
        "<label>and<input type=\"time\" id=\"auto-to\" value=\"" + esc(c.post_to) + "\"></label>" +
        "<label>Keep at most<input type=\"number\" min=\"1\" max=\"30\" id=\"auto-max\" value=\"" + esc(c.max_waiting) + "\"> videos waiting</label></div>" +
        "<p class=\"small\"><b>Style pool.</b> Each video takes one of these at random. Untick one to stop using it for the videos still to come; videos already started keep theirs.</p>" +
        "<div class=\"auto-pool\">" + (pool.size ? [...pool].map((id) => "<span class=\"chip\">" + esc(lab(id)) + " <button type=\"button\" class=\"chip-x\" data-auto-drop=\"" + esc(id) + "\" aria-label=\"Remove\">×</button></span>").join("") : "<span class=\"muted small\">No styles chosen yet.</span>") + "</div>" +
        groups.map(([g, xs]) => "<details class=\"auto-group\"" + (xs.some((x) => pool.has(x.id)) ? " open" : "") + "><summary class=\"small\">" + esc(g) + " <span class=\"muted\">" + xs.filter((x) => pool.has(x.id)).length + "/" + xs.length + "</span></summary><div class=\"auto-checks\">" +
          xs.map((x) => "<label class=\"small\"><input type=\"checkbox\" data-auto-style=\"" + esc(x.id) + "\"" + (pool.has(x.id) ? " checked" : "") + "> " + esc(x.label) + " <span class=\"muted\">" + esc(x.cost || "") + "</span></label>").join("") + "</div></details>").join("") +
        "<div class=\"btn-row\"><button class=\"btn btn-small btn-gold\" type=\"button\" id=\"auto-save\">Save automation settings</button>" +
        (state.autoPool ? "<span class=\"small\">Unsaved style changes.</span>" : "") + "</div></details></section>";
  }
  function bindAutomation(au) {
    if (!au) return;
    const as = $("#auto-set");
    if (as) as.ontoggle = () => { state.autoOpen = as.open; };
    $$("[data-auto-resume]").forEach((b) => { b.onclick = async () => {
      b.disabled = true;
      try { await POST("/api/episode/" + encodeURIComponent(b.dataset.autoResume) + "/auto-resume", {}); toast("Resumed: the automation picks it up within a minute.", "ok"); renderTopics(); }
      catch (e) { toast(e.message); b.disabled = false; }
    }; });
    const pool = () => state.autoPool || (au.config.styles || []).slice();
    $$("[data-auto-style]").forEach((b) => { b.onchange = () => {
      const p = pool().filter((x) => x !== b.dataset.autoStyle);
      if (b.checked) p.push(b.dataset.autoStyle);
      state.autoPool = p; state.autoOpen = true; renderTopics();
    }; });
    $$("[data-auto-drop]").forEach((b) => { b.onclick = () => { state.autoPool = pool().filter((x) => x !== b.dataset.autoDrop); state.autoOpen = true; renderTopics(); }; });
    const save = async (extra, msg) => {
      const body = Object.assign({ start: $("#auto-start").value, post_from: $("#auto-from").value, post_to: $("#auto-to").value,
        max_waiting: parseInt($("#auto-max").value, 10) || 7, styles: pool() }, extra || {});
      await POST("/api/automation", body);
      state.autoPool = null;
      toast(msg, "ok"); renderTopics();
    };
    const sv = $("#auto-save");
    if (sv) sv.onclick = async () => { sv.disabled = true; try { await save(null, "Automation settings saved."); } catch (e) { toast(e.message); sv.disabled = false; } };
    const tg = $("#auto-on");
    if (tg) tg.onchange = (ev) => {
      const want = tg.checked;
      tg.checked = !want;
      confirmInline(ev.currentTarget, want
        ? "Switch on full automation? From now on 3 videos a day are made and paid for without asking, and one a day is posted unless you decline it on Telegram."
        : "Switch off full automation? Videos already made stay; storyboards and videos then wait for your approval again.",
        async () => { try { await save({ enabled: want }, want ? "Full automation is on." : "Full automation is off."); } catch (e) { toast(e.message); } },
        { yes: want ? "Switch on" : "Switch off" });
    };
  }
  function topicHtml(t) {
    const sc = t.scores || {};
    const keys = Object.keys(sc).filter((k) => k !== "total");
    const bars = keys.map((k) => {
      const v = Number(sc[k] || 0);
      return "<span class=\"lab\">" + esc(SCORE_LABEL[k] || k) + "</span><span class=\"bar\"><i style=\"width:" + Math.max(0, Math.min(100, v * 10)) + "%\"></i></span><span class=\"val\">" + esc(sc[k] == null ? "–" : sc[k]) + "</span>";
    }).join("");
    const srcs = (t.sources || []).map((s) => "<a href=\"" + esc(safeUrl(s.url)) + "\" target=\"_blank\" rel=\"noopener noreferrer\" class=\"chip\">" + esc(s.name || s.url) + "</a>").join("");
    let actions;
    if (t.status === "picked") {
      actions = t.episode_id ? "<a class=\"btn btn-small\" href=\"" + epLink(t.episode_id) + "\">Open episode " + esc(t.episode_id.slice(0, 4)) + "</a>" : "";
    } else if (t.status === "skipped") {
      actions = "<button class=\"btn btn-small\" type=\"button\" data-queue=\"add:" + esc(t.id) + "\">Add to queue</button>";
    } else {
      actions = "<button class=\"btn btn-small btn-gold\" type=\"button\" data-queue=\"add:" + esc(t.id) + "\">Add to queue</button>" +
        "<button class=\"btn btn-small btn-ghost\" type=\"button\" data-skip=\"" + esc(t.id) + "\">Skip</button>";
    }
    const cat = t.pillar ? "<span class=\"chip\">" + esc(PILLAR_LABEL[t.pillar] || t.pillar) + "</span>" : "";
    return "<details class=\"t-row" + (t.status === "skipped" ? " dim" : "") + "\"><summary>" +
        "<span class=\"t-score\" title=\"Score out of 10\">" + esc(sc.total == null ? "–" : sc.total) + "</span>" +
        "<span class=\"t-main\"><b>" + esc(t.title) + "</b><span class=\"t-hook\">" + esc(t.hook || "") + "</span><span class=\"t-tags\">" + cat + topicDue(t) + "</span></span>" +
        "<span class=\"t-act\">" + actions + "</span></summary>" +
      "<div class=\"t-more\">" +
        (t.why ? "<div><h4>The story</h4><p>" + esc(t.why) + "</p></div>" : "") +
        (t.post_by_why ? "<div><h4>Why the date</h4><p>" + esc(t.post_by_why) + "</p></div>" : "") +
        (t.reach_why ? "<div><h4>Reach</h4><p>" + esc(t.reach_why) + "</p></div>" : "") +
        "<div><h4>Scores</h4><div class=\"scores\">" + bars + "</div></div>" +
        ((srcs || t.source_text) ? "<div><h4>Sources</h4>" + (t.source_text ? "<p>" + esc(t.source_text) + "</p>" : "") + "<div class=\"sources\">" + srcs + "</div></div>" : "") +
        (t.status === "new" || !t.status ? "<div class=\"t-now\"><button class=\"btn btn-small\" type=\"button\" data-pick=\"" + esc(t.id) + "\">Make this one now, ahead of the queue</button></div>" : "") +
      "</div></details>";
  }
  async function pickTopic(id, btn) {
    btn.disabled = true;
    try {
      const r = await POST("/api/topics/pick", { id });
      const epId = r.episode_id;
      if (!state.drafts[epId]) { state.drafts[epId] = PICK_PROMPT; saveDrafts(); }
      await loadEpisodes().catch(() => {});
      toast("Picked. New episode " + epId + " created.", "ok");
      openChat();
      location.hash = epLink(epId);
    } catch (e) { toast(e.message); btn.disabled = false; }
  }
  async function skipTopic(id, btn) {
    btn.disabled = true;
    try { await POST("/api/topics/skip", { id }); renderTopics(); }
    catch (e) { toast(e.message); btn.disabled = false; }
  }

  // ---------- episode ----------
  async function fetchDetail(id) {
    const d = await GET("/api/episode/" + encodeURIComponent(id));
    const ep = state.episodes.find((e) => e.id === id);
    d._updated_at = ep ? ep.updated_at : null;
    return d;
  }
  async function renderEpisode(fresh) {
    const id = state.route.id;
    if (fresh || !state.detail) {
      if (fresh) setMain("<div class=\"loading\">Loading " + esc(id) + "…</div>");
      try {
        state.detail = await fetchDetail(id);
      } catch (e) {
        if (e.status !== 404) state.routeError = true;
        setMain("<div class=\"empty\">" + (e.status === 404 ? "No episode called <b>" + esc(id) + "</b>." : "Couldn't load " + esc(id) + ": " + esc(e.message)) +
          " <a href=\"#/board\">Back to board</a></div>");
        return;
      }
      state.detailKey = JSON.stringify(state.detail);
      loadEpisodeJobs(id);
    }
    drawEpisode();
  }
  async function refreshEpisode() {
    if (state.route.view !== "episode") return;
    try {
      const d = await fetchDetail(state.route.id);
      const key = JSON.stringify(d);
      if (key === state.detailKey) { state.detail = d; state.staleDetail = false; return; }
      if (userIsBusy()) { state.staleDetail = true; return; }
      state.detail = d; state.detailKey = key; state.staleDetail = false;
      drawEpisode();
    } catch (e) { /* keep showing what we have */ }
  }
  async function afterStatusChange(msg) {
    if (msg) toast(msg, "ok");
    try { await loadEpisodes(); } catch (e) { /* ignore */ }
    try {
      state.detail = await fetchDetail(state.route.id);
      state.detailKey = JSON.stringify(state.detail);
    } catch (e) { toast(e.message); }
    drawEpisode();
  }
  async function loadEpisodeJobs(id) {
    try {
      const jobs = await GET("/api/jobs");
      state.episodeJobs = (jobs || []).filter((j) => j.episode === id);
      state.episodeJobs.forEach((j) => { if (j.state === "running" && !state.jobPollers[j.job_id]) watchJob(j.job_id); });
      if (state.route.view === "episode" && state.route.id === id && !unsavedTexts() && (["build", "post", "story", "clips"].includes(state.route.tab) || (state.detail && state.detail.upload && runningJob()))) drawTab();
    } catch (e) { /* ignore */ }
  }

  function drawEpisode() {
    const d = state.detail;
    if (!d) return;
    const si = d.stage_index != null ? d.stage_index : STAGES.indexOf(d.stage);
    const stages = d.upload ? UPLOAD_STAGES : STAGES;
    const at = d.upload ? stages.indexOf(d.stage) : si;
    const steps = stages.map((s, k) => "<div class=\"step " + (k < at ? "done" : k === at ? "current" : "") + "\"><span class=\"dot\"></span><span class=\"lbl\">" + STAGE_LABEL[s] + "</span></div>").join("");
    const tabs = (d.upload ? UPLOAD_TABS : d.purana ? PURANA_TABS : TABS).map(([k, label]) => "<a href=\"" + epLink(d.id, k) + "\" class=\"" + (state.route.tab === k ? "active" : "") + "\">" + label + "</a>").join("");
    setMain("<div class=\"ep-head\"><div class=\"crumbs\"><a href=\"#/board\">Board</a> / " + esc(d.id) + "</div>" +
      "<div class=\"ep-head-top\"><h1>" + esc(d.title) + "</h1>" + needsBadge(d.needs_what) + "</div>" +
      "<div class=\"progress\">" + steps + "</div><div class=\"stage-text\">" + (d.stage === "rejected" ? "<b class=\"red-text\">Rejected</b> · off the board, files kept" : "Stage " + (at + 1) + " of " + stages.length + ": <b>" + esc(STAGE_LABEL[d.stage] || d.stage) + "</b>") + "</div></div>" +
      "<nav class=\"tabs\">" + tabs + "</nav><div id=\"tab\"></div>");
    drawTab();
  }
  function drawTab() {
    const el = $("#tab");
    if (!el || !state.detail) return;
    const d = state.detail;
    const map = { review: tabReview, script: tabScript, research: tabResearch, post: d.purana ? tabPublish : tabPost, tracking: tabTracking, build: tabBuild, story: tabStory, clips: tabClips };
    const fn = d.upload && !UPLOAD_TABS.some((t) => t[0] === state.route.tab) ? tabReview : map[state.route.tab] || (d.purana ? tabStory : tabReview);
    fn(el, state.detail);
  }

  // --- Purana: storyboard, clips, publish
  function runningJob() { return state.episodeJobs.find((j) => (state.jobCache[j.job_id] || j).state === "running"); }
  function runningBanner() {
    const r = runningJob();
    const d = state.detail;
    const talk = d && d.chat_running && !r ? "<div class=\"panel style-line\"><span><span class=\"spinner\" style=\"display:inline-block;vertical-align:middle\"></span> <b>Claude is working on this episode…</b></span>" +
      "<button class=\"btn btn-small btn-ghost\" type=\"button\" data-ep-stop=\"" + esc(d.id) + "\">Stop</button></div>" : "";
    return talk + (r ? "<div class=\"panel\"><span class=\"spinner\" style=\"display:inline-block;vertical-align:middle\"></span> <b>" + esc(JOB_LABEL[r.action] || r.action) + "</b> is running… " + jobBox(r) + "</div>" : "");
  }
  function bindLogs(el) {
    $$("[data-job-log]", el).forEach((pre) => { const id = pre.dataset.jobLog; if (!(state.jobCache[id] && state.jobCache[id].log_tail != null)) fetchJob(id); });
  }
  function sceneRedoHtml(kind, n) {
    return "<div class=\"redo\" id=\"redo-" + kind + "-" + n + "\" hidden><textarea rows=\"2\" placeholder=\"What should change? (optional)\"></textarea>" +
      "<div class=\"btn-row\"><button class=\"btn btn-small btn-gold\" type=\"button\" data-redo-go=\"" + kind + ":" + n + "\">Redo</button><button class=\"btn btn-small btn-ghost\" type=\"button\" data-redo-cancel=\"" + kind + ":" + n + "\">Cancel</button></div></div>";
  }
  function bindRedo(el, d) {
    const busy = !!runningJob();
    $$("[data-redo]", el).forEach((b) => {
      b.disabled = busy;
      b.onclick = () => { const box = $("#redo-" + b.dataset.redo.replace(":", "-"), el); box.hidden = false; $("textarea", box).focus(); };
    });
    $$("[data-redo-cancel]", el).forEach((b) => { b.onclick = () => { $("#redo-" + b.dataset.redoCancel.replace(":", "-"), el).hidden = true; }; });
    $$("[data-redo-go]", el).forEach((b) => {
      b.onclick = () => {
        const [kind, n] = b.dataset.redoGo.split(":");
        const note = $("#redo-" + kind + "-" + n + " textarea", el).value.trim();
        startJob(kind === "frame" ? "frame_redo" : "clip_redo", d.id, { scene: parseInt(n, 10), note }, b);
      };
    });
  }
  // Art style picker (founder, 18 Nov 2026): chosen before the storyboard is made; styles come from tools/art_style.py.
  function chName() { const c = state.channel || {}; return c.handle || c.name || "Instagram"; }
  function stylePanelHtml(d, sb) {
    if (!state.styles) {
      if (!state.stylesLoading) {
        state.stylesLoading = true;
        GET("/api/styles").then((r) => { state.styles = r; }).catch(() => { state.styles = { styles: [], default: "storybook" }; })
          .then(() => { state.stylesLoading = false; if (state.route.view === "episode" && state.route.tab === "story") drawTab(); });
      }
      return "";
    }
    const all = state.styles.styles || [];
    const cur = d.style || null;
    const list = all.filter((x) => (x.available && !x.channel_hidden) || x.id === cur);
    const hidden = all.filter((x) => !x.available && !x.channel_hidden && x.id !== cur).length;
    const chHidden = all.filter((x) => x.channel_hidden && x.id !== cur).length;
    if (!list.length) return "";
    const hasFrames = (sb.scenes || []).some((s) => s.image);
    const waiting = d.needs_what === "choose_style";
    const label = (id) => { const it = list.find((x) => x.id === id); return it ? it.label : id; };
    // Change the style after the storyboard exists (owner, 10 Dec 2026): story, narration and voice stay, the pictures
    // are redrawn; a rejected episode comes back this way too. Server: restyle() in server.py.
    const rejected = d.stage === "rejected";
    const posted = !!(d.status || {}).posted_at;
    const restyling = !posted && (rejected || state.restyle === d.id);
    if (hasFrames && !waiting && !restyling) {
      const swap = cur === "flat" ? "flat-coded" : cur === "flat-coded" ? "flat" : null;
      return "<div class=\"panel style-line\"><span>Art style: <b>" + esc(label(cur || state.styles.default)) + "</b></span>" +
        (swap && !d.clips_done_flag ? "<button class=\"btn btn-small btn-ghost\" type=\"button\" data-style-pick=\"" + swap + "\">Switch to " + esc(label(swap)) + "</button>" : "") +
        (!posted ? "<button class=\"btn btn-small\" type=\"button\" id=\"restyle-open\">Change style</button>" : "") + "</div>";
    }
    const card = (it) =>
        "<div class=\"style-card" + (cur === it.id ? " on" : "") + "\" data-cat=\"" + esc(it.category || "") + "\">" +
          (it.sample_video ? "<video muted loop playsinline preload=\"none\" poster=\"" + esc(it.sample || "") + "\" src=\"" + esc(it.sample_video) + "\" data-style-video></video>"
            : it.sample ? "<img loading=\"lazy\" alt=\"\" src=\"" + esc(it.sample) + "\">" : "<div class=\"style-noimg\"></div>") +
          "<h3>" + esc(it.label) + "</h3><p class=\"small\">" + esc(it.about) + "</p>" +
          (it.kit === "facecut" ? "<p class=\"small\"><a href=\"#/faces\">Characters: upload or check face sheets</a></p>" : "") +
          "<p class=\"small muted\">" + esc(it.cost) + " per episode</p>" +
          "<button class=\"btn btn-small" + (cur === it.id && !waiting && !(restyling && rejected) ? "" : " btn-gold") + "\" type=\"button\" data-style-pick=\"" + esc(it.id) + "\"" + (cur === it.id && !waiting && !(restyling && rejected) ? " disabled" : "") + ">" +
            (cur === it.id && !waiting && !(restyling && rejected) ? (restyling ? "Current" : "Chosen") : restyling && hasFrames ? "Redraw in this style" : waiting ? "Use and start" : "Use this style") + "</button></div>";
    // The film library has ~100 styles (owner, 8 Dec 2026): the featured ones sit with the house styles, the rest fold
    // into "More film styles" with a category filter, open when the chosen style is one of them.
    const isMore = (x) => x.frames === "film" && x.poster && !x.featured;   // library film styles only; house film-route styles (facecut) stay up top
    const main = list.filter((x) => !isMore(x)), more = list.filter(isMore);
    const cats = [];
    more.forEach((x) => { if (x.category && !cats.includes(x.category)) cats.push(x.category); });
    const cat = cats.includes(state.styleCat) ? state.styleCat : "";
    const moreHtml = !more.length ? "" :
      "<details class=\"style-more\"" + (more.some((x) => x.id === cur) || state.styleMoreOpen ? " open" : "") + "><summary><b>More film styles</b> <span class=\"muted\">(" + more.length +
        ", all code, no credits: explainers, diagrams, data, documentary, cartoons, print, games…)</span></summary>" +
        "<div class=\"style-cats\">" + ["", ...cats].map((c) => "<button class=\"btn btn-small" + (c === cat ? "" : " btn-ghost") + "\" type=\"button\" data-style-cat=\"" + esc(c) + "\">" +
          esc(c || "All") + " <span class=\"muted\">" + (c ? more.filter((x) => x.category === c).length : more.length) + "</span></button>").join("") + "</div>" +
        "<div class=\"style-grid\">" + more.filter((x) => !cat || x.category === cat).map(card).join("") + "</div></details>";
    const head = restyling && hasFrames
      ? "<section class=\"panel gate\"><div class=\"box-head\"><h2>" + (rejected ? "Bring it back in another style" : "Change the art style") + "</h2>" +
          (rejected ? "" : "<button class=\"btn btn-small btn-ghost\" type=\"button\" id=\"restyle-cancel\">Cancel</button>") + "</div>" +
        "<p class=\"small\">Now: <b>" + esc(label(cur || state.styles.default)) + "</b>. Pick another look and Claude redraws the storyboard in it. " +
          "The story, research, narration, caption and any recorded voice stay as they are; the old frames, clips and renders move to the channel's trash folder (not deleted). " +
          (rejected ? "The episode leaves Rejected and its storyboard comes back for your review." : "The storyboard comes back for your review.") + "</p>"
      : "<section class=\"panel" + (waiting ? " gate" : "") + "\"><h2>" + (waiting ? "Choose the art style" : "Art style") + "</h2>" +
      "<p class=\"small\">" + (waiting ? "The runner picked this topic. Choose a style and the script and storyboard start right away."
        : "Applies when the storyboard is made. " + (cur ? "Chosen: <b>" + esc(label(cur)) + "</b>." : "Nothing chosen yet (default: " + esc(label(state.styles.default)) + ").")) + "</p>";
    return head +
      "<div class=\"style-grid\">" + main.map(card).join("") + "</div>" + moreHtml +
      (hidden ? "<p class=\"small muted\" style=\"margin-top:12px\">" + hidden + " more style" + (hidden === 1 ? "" : "s") + " need Moda (image frames and AI clips). Install the Moda CLI and log in to see them; see SETUP.md.</p>" : "") +
      (chHidden ? "<p class=\"small muted\">" + chHidden + " style" + (chHidden === 1 ? " is" : "s are") + " hidden for this channel. Ask in the chat to show them again.</p>" : "") + "</section>";
  }
  function bindStyle(el, d) {
    $$("[data-style-cat]", el).forEach((b) => { b.onclick = () => { state.styleCat = b.dataset.styleCat; state.styleMoreOpen = true; drawTab(); }; });
    const sm = $(".style-more", el);
    if (sm) sm.ontoggle = () => { state.styleMoreOpen = sm.open; };
    $$("[data-style-video]", el).forEach((v) => {
      v.onmouseenter = () => { v.play().catch(() => {}); };
      v.onmouseleave = () => { v.pause(); };
      v.onclick = () => { if (v.paused) v.play().catch(() => {}); else v.pause(); };      // phones have no hover
    });
    const ro = $("#restyle-open", el);
    if (ro) ro.onclick = () => { state.restyle = d.id; drawTab(); };
    const rc = $("#restyle-cancel", el);
    if (rc) rc.onclick = () => { state.restyle = null; drawTab(); };
    const hasFramesNow = ((d.storyboard || {}).scenes || []).some((s) => s.image);
    if (hasFramesNow && !((d.status || {}).posted_at) && (d.stage === "rejected" || state.restyle === d.id)) {
      $$("[data-style-pick]", el).forEach((b) => {
        b.onclick = (ev) => {
          const it = ((state.styles || {}).styles || []).find((x) => x.id === b.dataset.stylePick) || { label: b.dataset.stylePick, cost: "" };
          confirmInline(ev.currentTarget, "Redraw the storyboard in " + it.label + "? Story, narration and voice stay; old frames, clips and renders go to the trash folder." + (it.cost ? " Cost: " + it.cost + "." : ""), async () => {
            try {
              const r = await POST("/api/episode/" + encodeURIComponent(d.id) + "/restyle", { style: b.dataset.stylePick });
              state.restyle = null;
              toast((r.restored ? "Brought back. " : "") + (r.started ? "Claude is redrawing the storyboard in the new style; you'll be notified." : "Style changed, but Claude is busy: ask in the chat to redraw the storyboard."), "ok");
              renderEpisode(true);
            } catch (e) { toast(e.message); }
          }, { yes: "Redraw", calm: true });
        };
      });
      return;
    }
    $$("[data-style-pick]", el).forEach((b) => {
      b.onclick = async () => {
        b.disabled = true;
        try {
          const r = await POST("/api/episode/" + encodeURIComponent(d.id) + "/style", { style: b.dataset.stylePick });
          toast(r.started ? "Style set. Script and storyboard started; you'll be notified." : "Art style set.", "ok");
          renderEpisode(true);
        } catch (e) { toast(e.message); b.disabled = false; }
      };
    });
  }
  // ---------- characters for the facecut style: face sheets cut into paper heads (tools/faces.py) ----------
  const FACE_PROMPT = "A character expression sheet of ONE person: 12 head-and-shoulders portraits in a grid of 6 columns and 2 rows, " +
    "front view, same lighting and clothes in every portrait, a plain light grey studio background inside each portrait, a thin gap of " +
    "plain off-white page between portraits, a label under each: NEUTRAL, HAPPY, LAUGHING, SAD, ANGRY, SURPRISED, CONFUSED, EXCITED, " +
    "FEARFUL, DISGUSTED, TIRED, WINK. Photorealistic, sharp, the whole head and chin inside each portrait, no watermark, no logo.";
  async function facesPanel(box, epId) {
    let data;
    try { data = await GET("/api/faces" + (epId ? "/" + encodeURIComponent(epId) : "")); }
    catch (e) { box.innerHTML = "<div class=\"panel small\">Couldn't load the characters: " + esc(e.message) + "</div>"; return; }
    const sets = data.sets || [];
    const setHtml = (st) => "<div class=\"face-set\"><div class=\"box-head\"><h3>" + esc(st.name) +
        " <span class=\"pill " + (st.scope === "channel" ? "posted" : "making") + "\">" + (st.scope === "channel" ? "this channel" : "this episode only") + "</span></h3>" +
        "<button class=\"btn btn-small btn-ghost\" type=\"button\" data-face-rm=\"" + esc(st.name) + "\" data-scope=\"" + esc(st.scope) + "\">Remove</button></div>" +
        "<div class=\"face-grid\">" + st.faces.map((f) => "<figure class=\"face" + (f.off ? " off" : "") + "\"><img src=\"" + esc(f.url) + "\" alt=\"" + esc(st.name + " " + f.id) + "\" loading=\"lazy\">" +
          "<figcaption>" + esc(f.id) + "</figcaption><button class=\"btn btn-small" + (f.off ? " btn-gold" : " btn-ghost") + "\" type=\"button\" data-face-tg=\"" + esc(st.name) + "|" + esc(f.id) + "|" + (f.off ? 1 : 0) + "\" data-scope=\"" + esc(st.scope) + "\">" +
          (f.off ? "Use" : "Don't use") + "</button></figure>").join("") + "</div></div>";
    box.innerHTML = "<section class=\"panel" + (sets.length ? "" : " gate") + "\"><h2>Characters</h2>" +
      "<p class=\"small\">The face-cut collage style shows your own character: a stick figure with a real face that changes expression with the story. " +
      "Upload a face sheet: a grid of portraits of one person, one expression each, on a plain light background. Each face is cut out along the jaw (face and hair only) with a paper edge. " +
      "Check them below and switch off any face with a watermark or a bad cut.</p>" +
      (sets.length ? sets.map(setHtml).join("") : "<p class=\"small\"><b>No characters yet.</b> Videos in this style need at least one face sheet.</p>") +
      "<div class=\"face-up\"><h3>Add a face sheet</h3>" +
      "<label>Character name <input id=\"face-name\" type=\"text\" maxlength=\"24\" placeholder=\"HOST\" value=\"" + (sets.length ? "" : "HOST") + "\"></label>" +
      "<label>Image (PNG, JPG or WebP) <input id=\"face-file\" type=\"file\" accept=\"image/png,image/jpeg,image/webp\"></label>" +
      (epId ? "<div class=\"face-scope\"><label><input type=\"radio\" name=\"face-scope\" value=\"channel\" checked> For this channel (every episode can use it)</label>" +
        "<label><input type=\"radio\" name=\"face-scope\" value=\"episode\"> Only this episode</label></div>" : "") +
      "<div class=\"btn-row\"><button class=\"btn btn-gold\" type=\"button\" id=\"face-go\">Upload and cut</button></div>" +
      "<details class=\"small\"><summary>How to make a face sheet</summary><p>Use any image tool you like with this prompt, describing your character at the start. " +
        "Use the same layout and labels so the faces are named right.</p><pre class=\"pre-wrap face-prompt\">" + esc(FACE_PROMPT) + "</pre>" +
        "<button class=\"btn btn-small btn-ghost\" type=\"button\" id=\"face-copy\">Copy the prompt</button></details></div></section>";
    const reload = () => facesPanel(box, epId);
    const scopeOf = (b) => ({ scope: b.dataset.scope, ep: b.dataset.scope === "episode" ? epId : null });
    $$("[data-face-tg]", box).forEach((b) => { b.onclick = async () => {
      const [name, expr, off] = b.dataset.faceTg.split("|");
      b.disabled = true;
      try { await POST("/api/faces/toggle", { name, expr, on: off === "1", ...scopeOf(b) }); reload(); } catch (e) { toast(e.message); b.disabled = false; }
    }; });
    $$("[data-face-rm]", box).forEach((b) => { b.onclick = async () => {
      if (!confirm("Remove " + b.dataset.faceRm + "? It moves to the channel's trash folder; episodes already drawn keep their copy.")) return;
      try { await POST("/api/faces/remove", { name: b.dataset.faceRm, ...scopeOf(b) }); toast("Removed " + b.dataset.faceRm + ".", "ok"); reload(); } catch (e) { toast(e.message); }
    }; });
    const cp = $("#face-copy", box);
    if (cp) cp.onclick = async () => { try { await navigator.clipboard.writeText(FACE_PROMPT); toast("Prompt copied.", "ok"); } catch (e) { toast("Select the text and copy it."); } };
    $("#face-go", box).onclick = async () => {
      const f = $("#face-file", box).files[0], name = ($("#face-name", box).value || "").trim().toUpperCase();
      if (!f) return toast("Choose the face sheet image first.");
      if (!/^[A-Z][A-Z0-9_]{0,23}$/.test(name)) return toast("Name: capital letters, digits and _ only, starting with a letter (HOST, AMMA).");
      if (f.size > 11 * 1024 * 1024) return toast("That image is over 11 MB: save it smaller (a 2000 px wide JPG or WebP is plenty).");
      const sc = $("input[name=face-scope]:checked", box);
      const scope = sc ? sc.value : "channel";
      const btn = $("#face-go", box); btn.disabled = true; btn.textContent = "Cutting the faces…";
      const data = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => no(new Error("couldn't read the file")); r.readAsDataURL(f); });
      try {
        const r = await POST("/api/faces/upload", { name, scope, ep: scope === "episode" ? epId : null, data });
        toast(r.added + ": " + r.count + " faces cut. Check them and switch off any bad one.", "ok");
        reload();
      } catch (e) { toast(e.message); btn.disabled = false; btn.textContent = "Upload and cut"; }
    };
  }
  async function renderFacesPage() {
    setMain("<div class=\"page-head\"><div><h1>Characters</h1><p class=\"muted\">Face sheets for the face-cut collage style. A sheet added here works in every episode of this channel; " +
      "a sheet just for one episode is added on that episode's Storyboard tab.</p></div></div><div id=\"faces-box\"></div>");
    await facesPanel($("#faces-box"), null);
  }
  function tabStory(el, d) {
    const sb = d.storyboard || { scenes: [] };
    const st = d.status || {};
    const approved = st.script_review && st.script_review.state === "approved";
    const missing = sb.scenes.filter((s) => !s.image).length;
    let html = runningBanner();
    html += stylePanelHtml(d, sb);
    if (d.style === "facecut") html += "<div id=\"faces-box\"></div>";
    html += gateHtml("script", "Storyboard", st.script_review,
      "Read the frames and the narration below. Approving makes the video. Redo any frame first if it is wrong.", !approved && d.frames_done);
    if (d.needs_what === "approve_storyboard") html += "<div class=\"btn-row\" style=\"margin:-6px 0 14px\"><button class=\"btn btn-small\" type=\"button\" data-tg-send>📲 Send to Telegram</button></div>";
    if (!sb.scenes.length) {
      html += "<div class=\"panel\"><p class=\"muted\">" + (d.needs_what === "choose_style" ? "No storyboard yet: it starts when you choose the art style above."
        : "No storyboard yet. Ask Claude in the chat to research the topic and write the script and scene list (storyboard/scenes.json).") + "</p></div>";
    } else if (missing) {
      html += "<div class=\"panel\"><p>" + missing + " frame(s) not made yet (~" + (missing * d.costs.frame_moda) + " Moda credits).</p><div class=\"btn-row\"><button class=\"btn btn-gold\" type=\"button\" id=\"make-frames\">Make frames</button></div></div>";
    }
    if (sb.characters) html += "<details class=\"panel\"><summary><b>Character sheet</b> (keeps faces the same in every frame)</summary><img class=\"char-sheet\" src=\"" + esc(sb.characters) + "\" alt=\"Character sheet\"></details>";
    html += "<div class=\"sb-grid\">" + sb.scenes.map((s) =>
      "<article class=\"sb-card\">" + (s.thumb || s.image ? "<a href=\"" + esc(s.image || s.thumb) + "\" target=\"_blank\" rel=\"noopener\"><img src=\"" + esc(s.thumb || s.image) + "\" alt=\"Scene " + s.n + "\" loading=\"lazy\"></a>" : "<div class=\"sb-empty\">no frame yet</div>") +
      "<div class=\"sb-meta\"><div class=\"sb-num\">Scene " + s.n + (s.t ? " <span>" + esc(s.t) + "</span>" : "") + "</div>" +
      "<p class=\"sb-ml\">" + esc(s.vo || "") + "</p><p class=\"sb-en\">" + esc(s.en || "") + "</p>" +
      (s.motion ? "<p class=\"sb-mo\"><b>Motion:</b> " + esc(s.motion) + "</p>" : "") +
      (s.notes && s.notes.length ? "<p class=\"sb-mo\"><b>Your notes:</b> " + esc(s.notes.join(" · ")) + "</p>" : "") +
      "<div class=\"btn-row\"><button class=\"btn btn-small\" type=\"button\" data-redo=\"frame:" + s.n + "\">Redo frame (~" + d.costs.frame_moda + ")</button></div>" + sceneRedoHtml("frame", s.n) +
      "</div></article>").join("") + "</div>";
    el.innerHTML = html;
    bindGate(el);
    bindTgSend(el, d);
    bindRedo(el, d);
    bindLogs(el);
    bindStyle(el, d);
    const fb = $("#faces-box", el);
    if (fb) facesPanel(fb, d.id);
    const mf = $("#make-frames", el);
    if (mf) mf.onclick = () => startJob("storyboard", d.id, null, mf);
  }
  function tabClips(el, d) {
    const sb = d.storyboard || { scenes: [] };
    const st = d.status || {};
    const approved = st.script_review && st.script_review.state === "approved";
    const missing = sb.scenes.filter((s) => !s.clip).length;
    let html = runningBanner();
    if (!approved) html += "<div class=\"panel\"><p>Approve the storyboard first (<a href=\"" + epLink(d.id, "story") + "\">Storyboard</a> tab). Clips cost Moda credits, so they wait for your OK.</p></div>";
    else if (missing) html += "<div class=\"panel gate\"><h2>Motion clips</h2><p>" + missing + " clip(s) to make, one at a time (~" + (missing * d.costs.clip_moda) + " Moda credits, about " + Math.ceil(missing * 2) + " min).</p>" +
      "<div class=\"btn-row\"><span id=\"mk-clips-wrap\"><button class=\"btn btn-gold\" type=\"button\" id=\"make-clips\">Make " + missing + " clips</button></span></div></div>";
    else html += "<div class=\"panel\"><p>All " + sb.scenes.length + " clips are ready. Redo any that look wrong, then record the voice on the <a href=\"" + epLink(d.id, "build") + "\">Voice &amp; build</a> tab.</p></div>";
    html += "<div class=\"sb-grid\">" + sb.scenes.map((s) =>
      "<article class=\"sb-card\">" + (s.clip ? "<video src=\"" + esc(s.clip) + "\" muted loop playsinline controls preload=\"metadata\" poster=\"" + esc(s.thumb || "") + "\"></video>" : (s.thumb ? "<img src=\"" + esc(s.thumb) + "\" alt=\"\" class=\"dim\">" : "<div class=\"sb-empty\">no frame</div>")) +
      "<div class=\"sb-meta\"><div class=\"sb-num\">Scene " + s.n + "</div><p class=\"sb-en\">" + esc(s.en || "") + "</p>" +
      ((s.sfx || []).length ? "<div class=\"sfx-list\">" + s.sfx.map((x) => "<div class=\"sfx-row\"><span class=\"small\">🔊 " + esc(x.label) + "</span>" +
        (x.url ? "<audio controls preload=\"none\" src=\"" + esc(x.url) + "\"></audio>" + (x.source ? "<span class=\"muted tiny\">" + esc(x.source.split(" http")[0]) + "</span>" : "") : "<span class=\"muted small\"> not found / not fetched yet</span>") + "</div>").join("") + "</div>" : "") +
      (s.clip && approved ? "<div class=\"btn-row\"><button class=\"btn btn-small\" type=\"button\" data-redo=\"clip:" + s.n + "\">Redo clip (~" + d.costs.clip_moda + ")</button></div>" + sceneRedoHtml("clip", s.n) : (s.clip ? "" : "<p class=\"muted small\">not made yet</p>")) +
      "</div></article>").join("") + "</div>";
    el.innerHTML = html;
    bindRedo(el, d);
    bindLogs(el);
    $$("video", el).forEach((v) => { v.onmouseenter = () => v.play().catch(() => {}); v.onmouseleave = () => v.pause(); });
    const mc = $("#make-clips", el);
    if (mc) mc.onclick = (ev) => confirmInline(ev.currentTarget, "Spend about " + (missing * d.costs.clip_moda) + " Moda credits on " + missing + " clips?", () => startJob("clips", d.id, null, mc), { yes: "Make clips", calm: true });
  }
  function tabPublish(el, d) {
    const st = d.status || {};
    const f = d.files || {};
    const approved = st.video_review && st.video_review.state === "approved";
    const sched = (st.publish || {}).scheduled_at;
    const missed = (st.publish || {}).schedule_missed;
    let html = runningBanner();
    if (st.posted_at) {
      html += "<section class=\"panel gate\"><h2>Published ✓</h2><p>Posted " + esc(fmtDate(st.posted_at)) + (st.ig_url ? ": <a href=\"" + esc(st.ig_url) + "\" target=\"_blank\" rel=\"noopener\">" + esc(st.ig_url) + "</a>" : "") + "</p>" +
        (st.trial ? "<p><span class=\"chip gold\">Trial reel</span> " + (st.trial === "auto" ? "Shown to people who do not follow you. Instagram shares it with everyone by itself if it does well; you can also do it yourself in the app." : "Shown only to people who do not follow you. To share it with everyone, open the reel in the Instagram app and choose <b>Share with everyone</b>.") + "</p>" : "") +
        "<p class=\"small muted\">Pin the sources comment in the Instagram app. Stats sync every 6 hours (Tracking tab).</p>" +
        "<div class=\"btn-row\"><span id=\"unmark-wrap\"><button class=\"btn btn-small btn-ghost\" type=\"button\" id=\"unmark-posted\">Unmark as posted</button></span></div></section>";
    } else {
      html += "<section class=\"panel gate\"><h2>Publish to " + esc(chName()) + "</h2>" +
        (approved ? "<p>Posts the approved video with the caption below, then adds the first comment. An approved video posts only when you click here (or chose Approve &amp; post), at the time you schedule, or when " + (d.auto_on ? "full automation takes it (one a day, oldest approval first)" : "the daily posting job takes it") + ".</p>" : "<p class=\"muted\">Approve the video on the <a href=\"" + epLink(d.id, "review") + "\">Review</a> tab first.</p>") +
        (d.upload ? "<p class=\"small\"><b>AI label:</b> " + (d.upload.ai_made ? "you marked this video as AI-made, so Reelsmith asks Instagram to add its AI label. Check it in the app after posting." : "not added. If the video is AI-made, tick it under the caption.") + "</p>"
          : "<p class=\"small\"><b>AI label:</b> this reel uses AI-made art. The API cannot set Instagram's “AI info” label, so after it posts, open the reel in the app (… → Edit → AI label) and switch it on.</p>") +
        (!f.caption_txt ? "<p class=\"red-text small\">There is no caption yet: write one below, or ask Claude to.</p>" : "") +
        trialPickHtml(((st.publish || {}).trial) || d.trial_default || "off") +
        (sched ? "<p class=\"sched-on\">🕒 Scheduled to post <b>" + esc(fmtDate(sched)) + "</b> as the reel type chosen above. The daily posting job leaves it alone.</p>" : "") +
        (missed && !sched ? "<p class=\"red-text small\">The post scheduled for " + esc(fmtDate(missed)) + " was missed because the dashboard was not running then. Choose a new time.</p>" : "") +
        "<div class=\"btn-row\"><span id=\"pub-wrap\"><button class=\"btn btn-gold\" type=\"button\" id=\"publish-now\"" + (approved && f.caption_txt && !runningJob() ? "" : " disabled") + ">Publish now</button></span>" +
        (approved ? "<button class=\"btn\" type=\"button\" id=\"sched-open\"" + (f.caption_txt ? "" : " disabled") + ">" + (sched ? "Change time" : "Schedule…") + "</button>" +
          (sched ? "<span id=\"unsched-wrap\"><button class=\"btn btn-ghost\" type=\"button\" id=\"unschedule\">Cancel schedule</button></span>" : "") : "") + "</div>" +
        (approved ? scheduleBoxHtml("sched-pub", d.daily_post, sched ? "Reschedule" : "Schedule", sched) : "") + "</section>" +
        "<section class=\"panel\"><h2>Posted it yourself?</h2><p class=\"small muted\">If you published this reel from the Instagram app, mark it here so it moves to Posted and its stats start syncing. Paste the reel link if you have it (otherwise the stats sync finds the reel by its caption).</p>" +
        "<div class=\"inline-input\"><input type=\"url\" id=\"manual-ig\" placeholder=\"https://www.instagram.com/reel/…\" autocomplete=\"off\"><span id=\"mark-wrap\"><button class=\"btn\" type=\"button\" id=\"mark-posted\">Mark as posted</button></span></div></section>";
    }
    html += "<div class=\"player-wrap\"><div>" + (d.final_video ? "<div class=\"player\"><video controls preload=\"metadata\" playsinline src=\"" + esc(d.final_video) + "\"></video></div>" : "<div class=\"panel muted\">No video yet.</div>") + "</div>" +
      "<div>" + textsHtml(d) + "</div></div>";
    const last = latestJob("publish");
    html += autoReplyHtml(f.auto_reply_json).html;
    if (last) html += "<section class=\"panel\"><h2>Last publish attempt</h2>" + jobBox(last) + "</section>";
    el.innerHTML = html;
    bindTexts(el, d);
    bindAutoReply(el, d);
    bindLogs(el);
    const mp = $("#mark-posted", el);
    if (mp) mp.onclick = async () => {
      const ig = ($("#manual-ig", el).value || "").trim();
      if (ig && !/^https:\/\/(www\.)?instagram\.com\//.test(ig)) { toast("That doesn't look like an Instagram link."); return; }
      mp.disabled = true;
      try {
        await POST("/api/episode/" + encodeURIComponent(d.id) + "/posted", { posted_at: isoLocal(new Date()), ig_url: ig || null });
        await afterStatusChange("Marked as posted.");
        startJob("metrics", null, null, null);
      } catch (e) { toast(e.message); mp.disabled = false; }
    };
    const um = $("#unmark-posted", el);
    if (um) um.onclick = (ev) => confirmInline(ev.currentTarget, "Unmark this reel as posted?", async () => {
      try { await POST("/api/episode/" + encodeURIComponent(d.id) + "/posted", { posted_at: null }); await afterStatusChange("Unmarked."); }
      catch (e) { toast(e.message); }
    }, { yes: "Unmark" });
    const so = $("#sched-open", el);
    if (so) so.onclick = () => { $("#sched-pub", el).hidden = false; $("#sched-pub-at", el).focus(); };
    const sc = $("#sched-pub-cancel", el);
    if (sc) sc.onclick = () => { $("#sched-pub", el).hidden = true; };
    const sg = $("#sched-pub-go", el);
    if (sg) sg.onclick = async () => {
      if (textsBlock()) return;
      const at = readSchedule(el, "sched-pub");
      if (!at) return;
      const tr = (el.querySelector("input[name=trial]:checked") || {}).value || "off";
      sg.disabled = true;
      try {
        const r = await POST("/api/episode/" + encodeURIComponent(d.id) + "/schedule", { at, trial: tr });
        await afterStatusChange("Scheduled: posts " + fmtDate(r.scheduled_at) + (tr === "off" ? "." : " as a trial reel."));
      } catch (e) { toast(e.message); sg.disabled = false; }
    };
    const us = $("#unschedule", el);
    if (us) us.onclick = (ev) => confirmInline(ev.currentTarget, "Cancel the scheduled post? The video stays approved.", async () => {
      try { await POST("/api/episode/" + encodeURIComponent(d.id) + "/schedule", { at: null }); await afterStatusChange("Schedule cancelled. The video stays approved."); }
      catch (e) { toast(e.message); }
    }, { yes: "Cancel schedule" });
    const pb = $("#publish-now", el);
    if (pb) pb.onclick = (ev) => {
      if (textsBlock()) return;
      const tr = (el.querySelector("input[name=trial]:checked") || {}).value || "off";
      const q = tr === "off" ? "Publish this reel to " + chName() + " now? It goes live to everyone immediately."
        : "Publish to " + chName() + " as a trial reel now? Only people who do not follow you see it" + (tr === "auto" ? ", until Instagram shares it with everyone." : ", until you share it in the app.");
      confirmInline(ev.currentTarget, q, () => startJob("publish", d.id, { confirm: true, trial: tr }, pb), { yes: tr === "off" ? "Publish" : "Publish as trial" });
    };
  }
  // Normal or trial reel. Instagram lets this be chosen only before posting.
  function trialPickHtml(cur) {
    const opt = (v, t, s) => "<label class=\"pick\"><input type=\"radio\" name=\"trial\" value=\"" + v + "\"" + (cur === v ? " checked" : "") + "><span><b>" + t + "</b><small>" + s + "</small></span></label>";
    return "<fieldset class=\"pick-set\"><legend>Post as</legend>" +
      opt("off", "Normal reel", "Followers and everyone else see it straight away.") +
      opt("manual", "Trial reel, I decide", "Only people who do not follow you see it. You share it with everyone later in the Instagram app.") +
      opt("auto", "Trial reel, share if it does well", "Same, but Instagram shares it with everyone by itself when it performs well.") +
      "<p class=\"small muted\">This cannot be changed after posting. Trial reels need the feature switched on for the account, and Instagram limits how many you can post.</p></fieldset>";
  }
  function bindTgSend(el, d) {
    $$("[data-tg-send]", el).forEach((b) => {
      b.onclick = async () => {
        b.disabled = true;
        try { await POST("/api/telegram/resend", { episode: d.id }); toast("Sent to Telegram (videos take a minute to upload).", "ok"); }
        catch (e) { toast(e.message); b.disabled = false; }
      };
    });
  }
  function bindGate(el) {
    $$("[data-approve]", el).forEach((b) => { b.onclick = () => submitReview(b.dataset.approve, "approved", "", b); });
    $$("[data-approve-only]", el).forEach((b) => { b.onclick = () => submitReview(b.dataset.approveOnly, "approved", "", b, { publish: false }); });
    $$("[data-approve-post]", el).forEach((b) => {
      b.onclick = (ev) => {
        const tr = ($("#approve-trial", el) || {}).value || "off";
        const q = tr === "off" ? "Approve and publish this reel to " + chName() + " now? It goes live to everyone immediately."
          : "Approve and publish to " + chName() + " as a trial reel now? Only people who do not follow you see it" + (tr === "auto" ? ", until Instagram shares it with everyone." : ", until you share it in the app.");
        confirmInline(ev.currentTarget, q, () => submitReview(b.dataset.approvePost, "approved", "", b, { publish: true, trial: tr }), { yes: tr === "off" ? "Approve & post" : "Approve & post as trial" });
      };
    });
    $$("[data-changes]", el).forEach((b) => { b.onclick = () => { const box = $("#note-" + b.dataset.changes); box.hidden = false; $("textarea", box).focus(); }; });
    $$("[data-note-cancel]", el).forEach((b) => { b.onclick = () => { $("#note-" + b.dataset.noteCancel).hidden = true; }; });
    $$("[data-note-send]", el).forEach((b) => {
      b.onclick = () => {
        const gate = b.dataset.noteSend;
        const note = $("#note-" + gate + " textarea").value.trim();
        if (!note) { toast("Write what should change first."); return; }
        submitReview(gate, "changes", note, b);
      };
    });
    $$("[data-reject]", el).forEach((b) => {
      b.onclick = (ev) => confirmInline(ev.currentTarget, "Reject this episode? It leaves the board. Files are kept.", () => submitReview(b.dataset.reject, "rejected", "", b), { yes: "Reject" });
    });
  }

  // --- Review tab
  function tabReview(el, d) {
    const st = d.status || {};
    const finalName = d.final_video ? mediaName(d.final_video) : null;
    const scriptExists = !!(d.files && d.files.script_md);
    const scriptGate = !d.purana && (d.stage === "script" || (scriptExists && (!st.script_review || st.script_review.state !== "approved") && d.stage_index <= 2));
    let html = "";
    if (d.stage === "rejected") {
      const rj = st.rejected || {};
      html += "<section class=\"panel gate rejected-banner\"><h2>Rejected</h2><p class=\"small\">" + esc((rj.gate === "video" ? "Video" : "Script") + " rejected " + fmtDate(rj.at)) +
        (rj.note ? ": " + esc(rj.note) : "") + "</p><p class=\"muted small\">The episode is off the board and its topic is marked skipped. Nothing was deleted.</p>" +
        "<div class=\"btn-row\"><button class=\"btn\" type=\"button\" id=\"restore-ep\">Restore episode</button></div></section>";
      el.innerHTML = html + historyHtml(st.history);
      $("#restore-ep", el).onclick = async (ev) => {
        ev.currentTarget.disabled = true;
        try { await POST("/api/episode/" + encodeURIComponent(d.id) + "/restore", {}); await afterStatusChange("Episode restored."); }
        catch (e) { toast(e.message); ev.currentTarget.disabled = false; }
      };
      return;
    }
    if (scriptGate) {
      html += gateHtml("script", "Script", st.script_review,
        "Read the script on the <a href=\"" + epLink(d.id, "script") + "\">Script</a> tab and the facts on the <a href=\"" + epLink(d.id, "research") + "\">Research</a> tab. Approving lets Claude record the voice.", true);
    }
    const videos = d.videos || [];
    if (d.upload) html += runningBanner() + uploadNoteHtml(d);
    if (d.purana && !d.upload) html += audioPanelHtml(d, true);
    if (videos.length) {
      const opts = videos.slice().sort((a, b) => String(b.mtime).localeCompare(String(a.mtime))).map((v) =>
        "<option value=\"" + esc(v.name) + "\"" + (v.name === finalName ? " selected" : "") + ">" + esc(v.name) + (v.name === finalName ? " (final)" : "") + " · " + esc(v.size_mb) + " MB</option>").join("");
      const cur = finalName || videos[0].name;
      const curV = videos.find((v) => v.name === cur) || videos[0];
      html += "<div class=\"player-wrap gate\"><div><div class=\"player\"><video id=\"player\" controls preload=\"metadata\" playsinline src=\"" + esc(curV.url) + "\"></video></div>" +
        "<div class=\"field\" style=\"margin-top:10px\"><label for=\"video-pick\">Render</label><select id=\"video-pick\">" + opts + "</select></div>" +
        "<div class=\"btn-row\"><span id=\"use-final-wrap\"><button class=\"btn btn-small\" id=\"use-final\" type=\"button\" hidden>Use as final</button></span>" +
        "<a class=\"btn btn-small btn-ghost\" id=\"video-open\" href=\"" + esc(curV.url) + "\" target=\"_blank\" rel=\"noopener\">Open in new tab ↗</a><button class=\"btn btn-small\" type=\"button\" id=\"video-share\">Share…</button></div></div>" +
        "<div>" + (d.needs_what === "review_video" ? "<div class=\"btn-row\"><button class=\"btn btn-small\" type=\"button\" data-tg-send>📲 Send to Telegram</button></div>" : "") + gateHtml("video", "Video", st.video_review,
          d.stage_index < STAGES.indexOf("video") ? "No render reviewed yet." : "Watch the final render with sound. " + (d.purana ? (st.posted_at ? "Already posted." : "<b>Approve &amp; post</b> publishes it to " + esc(chName()) + " right away. <b>Approve &amp; schedule</b> posts it at a date and time you pick. <b>Approve only</b> keeps it ready to post: " + (d.daily_post ? "the daily posting job posts it at " + esc(d.daily_post) + " (next in line), or press Publish now on the Publish tab." : d.auto_on ? "full automation posts it in its daily slot, oldest approval first." : "post it from the Publish tab when you're ready.")) : "Approving lets you make the post kit."), d.upload ? ["review", "ready", "posted"].includes(d.stage) && !!(d.files || {}).caption_txt : d.stage === "review" || d.stage_index >= STAGES.indexOf("video"),
          d.purana && !st.posted_at ? { post: true, trial: ((st.publish || {}).trial) || d.trial_default || "off", daily: d.daily_post, scheduled: (st.publish || {}).scheduled_at } : null) +
        (d.upload ? "" : historyHtml(st.history)) + "</div></div>";
      if (d.upload) html += textsHtml(d) + autoReplyHtml((d.files || {}).auto_reply_json).html + historyHtml(st.history);
    } else if (d.upload) {
      html += historyHtml(st.history);
    } else {
      html += "<div class=\"panel gate\"><h2>Video</h2><p class=\"muted\">No video rendered yet." +
        (d.stage_index >= STAGES.indexOf("voice") ? " Use the <a href=\"" + epLink(d.id, "build") + "\">Build</a> tab or ask Claude in the chat." : " It comes after the script is approved and the voice is recorded.") + "</p></div>";
      if (!scriptGate && st.history && st.history.length) html += "<div class=\"panel\">" + historyHtml(st.history) + "</div>";
    }
    el.innerHTML = html;
    if (d.upload) { bindTexts(el, d); bindAutoReply(el, d); bindUpload(el, d); bindLogs(el); }

    $$("[data-approve-schedule]", el).forEach((b) => {
      const id = "sched-" + b.dataset.approveSchedule;
      b.onclick = () => { const box = $("#" + id, el); box.hidden = false; $("input", box).focus(); };
      const cancel = $("#" + id + "-cancel", el);
      if (cancel) cancel.onclick = () => { $("#" + id, el).hidden = true; };
      const go = $("#" + id + "-go", el);
      if (go) go.onclick = () => {
        if (textsBlock()) return;
        const at = readSchedule(el, id);
        if (!at) return;
        const tr = ($("#approve-trial", el) || {}).value || "off";
        if (st.video_review && st.video_review.state === "approved") {
          go.disabled = true;
          POST("/api/episode/" + encodeURIComponent(d.id) + "/schedule", { at, trial: tr })
            .then((r) => afterStatusChange("Scheduled: posts " + fmtDate(r.scheduled_at) + "."))
            .catch((e) => { toast(e.message); go.disabled = false; });
        } else submitReview(b.dataset.approveSchedule, "approved", "", go, { schedule_at: at, trial: tr });
      };
    });
    $$("[data-approve]", el).forEach((b) => { b.onclick = () => submitReview(b.dataset.approve, "approved", "", b); });
    $$("[data-approve-only]", el).forEach((b) => { b.onclick = () => submitReview(b.dataset.approveOnly, "approved", "", b, { publish: false }); });
    $$("[data-approve-post]", el).forEach((b) => {
      b.onclick = (ev) => {
        const tr = ($("#approve-trial", el) || {}).value || "off";
        const q = tr === "off" ? "Approve and publish this reel to " + chName() + " now? It goes live to everyone immediately."
          : "Approve and publish to " + chName() + " as a trial reel now? Only people who do not follow you see it" + (tr === "auto" ? ", until Instagram shares it with everyone." : ", until you share it in the app.");
        confirmInline(ev.currentTarget, q, () => submitReview(b.dataset.approvePost, "approved", "", b, { publish: true, trial: tr }), { yes: tr === "off" ? "Approve & post" : "Approve & post as trial" });
      };
    });
    $$("[data-changes]", el).forEach((b) => {
      b.onclick = () => { const box = $("#note-" + b.dataset.changes); box.hidden = false; $("textarea", box).focus(); };
    });
    $$("[data-reject]", el).forEach((b) => {
      b.onclick = (ev) => {
        const gate = b.dataset.reject;
        const box = $("#note-" + gate + " textarea");
        const reason = box ? box.value.trim() : "";
        confirmInline(ev.currentTarget, "Reject this " + gate + "? The episode leaves the board and its topic is skipped. Files are kept and you can restore it.",
          () => submitReview(gate, "rejected", reason, b), { yes: "Reject" });
      };
    });
    $$("[data-note-cancel]", el).forEach((b) => { b.onclick = () => { $("#note-" + b.dataset.noteCancel).hidden = true; }; });
    $$("[data-note-send]", el).forEach((b) => {
      b.onclick = () => {
        const gate = b.dataset.noteSend;
        const note = $("#note-" + gate + " textarea").value.trim();
        if (!note) { toast("Write what should change first."); return; }
        submitReview(gate, "changes", note, b);
      };
    });
    bindTgSend(el, d);
    const vs = $("#video-share", el);
    if (vs) vs.onclick = () => shareToPhone(d.id, "kit", vs);
    const pick = $("#video-pick", el);
    if (pick) {
      const sync = () => {
        const v = videos.find((x) => x.name === pick.value);
        const player = $("#player");
        if (v && player.getAttribute("src") !== v.url) { player.setAttribute("src", v.url); player.load(); }
        if (v) $("#video-open").href = v.url;
        $("#use-final").hidden = !v || v.name === finalName;
      };
      pick.onchange = sync;
      sync();
      $("#use-final").onclick = async (ev) => {
        const name = pick.value;
        const doIt = async () => {
          try { await POST("/api/episode/" + encodeURIComponent(d.id) + "/final", { final_video: name }); await afterStatusChange(name + " is now the final video."); }
          catch (e) { toast(e.message); }
        };
        if (st.video_review && st.video_review.state === "approved") {
          confirmInline(ev.currentTarget, "The current final is approved. Switch anyway?", doIt, { yes: "Switch" });
        } else doIt();
      };
    }
  }
  function gateHtml(gate, label, review, help, active, post) {
    const r = review || { state: "pending" };
    const note = r.note ? "<p class=\"small\"><span class=\"muted\">Last note:</span> " + esc(r.note) + "</p>" : "";
    return "<section class=\"panel gate\"><h2>" + label + " review</h2>" +
      "<div class=\"review-state\">" + reviewChip(r) + (r.at ? "<span class=\"muted small\">" + esc(fmtDate(r.at)) + "</span>" : "") + "</div>" +
      note + "<p class=\"muted small\">" + help + "</p>" +
      (active && post ? "<div class=\"field approve-post\"><label for=\"approve-trial\">Post as</label><select id=\"approve-trial\">" +
        [["off", "Normal reel"], ["manual", "Trial reel, I share it later"], ["auto", "Trial reel, share if it does well"]].map((o) =>
          "<option value=\"" + o[0] + "\"" + (post.trial === o[0] ? " selected" : "") + ">" + o[1] + "</option>").join("") +
        "</select><small class=\"muted\">Only for Approve &amp; post. Cannot be changed after posting.</small></div>" : "") +
      (active ? "<div class=\"btn-row\">" +
        (post ? "<span id=\"approve-post-wrap\"><button class=\"btn btn-green\" type=\"button\" data-approve-post=\"" + gate + "\">Approve &amp; post</button></span>" +
          "<button class=\"btn\" type=\"button\" data-approve-schedule=\"" + gate + "\">" + (post.scheduled ? "Change scheduled time" : "Approve &amp; schedule") + "</button>" +
          "<button class=\"btn btn-ghost\" type=\"button\" data-approve-only=\"" + gate + "\">" + (r.state === "approved" ? "Approved (post later)" : "Approve only") + "</button>"
        : "<button class=\"btn btn-green\" type=\"button\" data-approve=\"" + gate + "\">" +
        (r.state === "approved" ? "Approve again" : "Approve " + label.toLowerCase()) + "</button>") +
        "<button class=\"btn btn-red\" type=\"button\" data-changes=\"" + gate + "\">Request changes</button>" +
        "<button class=\"btn btn-ghost btn-reject\" type=\"button\" data-reject=\"" + gate + "\">Reject</button></div>" +
        (post ? (post.scheduled ? "<p class=\"small\">🕒 Scheduled to post <b>" + esc(fmtDate(post.scheduled)) + "</b>. Change or cancel it on the Publish tab.</p>" : "") +
          scheduleBoxHtml("sched-" + gate, post.daily, post.scheduled ? "Reschedule" : "Approve &amp; schedule", post.scheduled) : "") +
        "<div class=\"note-box\" id=\"note-" + gate + "\" hidden><label for=\"note-text-" + gate + "\">What should change? This goes to Claude in the chat.</label>" +
        "<textarea id=\"note-text-" + gate + "\" placeholder=\"e.g. Scene 4 is too long; cut the jail line.\"></textarea>" +
        "<div class=\"btn-row\" style=\"margin-top:8px\"><button class=\"btn btn-gold\" type=\"button\" data-note-send=\"" + gate + "\">Send changes</button>" +
        "<button class=\"btn btn-ghost\" type=\"button\" data-note-cancel=\"" + gate + "\">Cancel</button></div></div>" : "") +
      "</section>";
  }
  function historyHtml(h) {
    if (!h || !h.length) return "";
    const items = h.slice().reverse().slice(0, 12).map((x) => "<li><time>" + esc(fmtDate(x.at)) + "</time><span>" + esc(String(x.event || "").replace(/_/g, " ").replace(":", ": ")) + "</span>" +
      (x.note ? "<span class=\"muted\">" + esc(x.note) + "</span>" : "") + "</li>").join("");
    return "<section class=\"panel\"><h3>History</h3><ul class=\"history\">" + items + "</ul></section>";
  }
  async function submitReview(gate, st, note, btn, extra) {
    if (st !== "rejected" && textsBlock()) return;
    btn.disabled = true;
    const id = state.route.id;
    let res = {};
    try {
      res = await POST("/api/episode/" + encodeURIComponent(id) + "/review", Object.assign({ gate, state: st, note }, extra || {})) || {};
    } catch (e) { toast(e.message); btn.disabled = false; return; }
    if (st === "changes") {
      const msg = "Changes requested on " + gate + ": " + note;
      const sent = await sendChat(id, msg, { open: true, quiet: true });
      if (!sent) {
        state.drafts[id] = msg; saveDrafts();
        if (state.chatScope === id) $("#chat-input").value = msg;
        toast("Review saved. Claude is busy, so your note is waiting in the chat box; send it when Claude finishes.", "ok");
      }
      await afterStatusChange(sent ? "Changes requested. Claude is on it." : null);
    } else if (st === "rejected") {
      await afterStatusChange("Rejected. The episode is off the board (files kept).");
    } else {
      await afterStatusChange(gate === "script" ? "Script approved."
        : res.scheduled_at ? "Video approved. It posts " + fmtDate(res.scheduled_at) + " (change it on the Publish tab)."
        : res.publishing ? "Video approved. Publishing now (see the Publish tab)."
        : res.publish_error ? "Video approved, but publishing did not start: " + res.publish_error
        : extra && extra.publish === false ? "Video approved, not posted. " + (state.detail && state.detail.auto_on ? "Full automation posts it in its daily slot." : (state.detail && state.detail.daily_post) ? "The daily posting job takes it, or use the Publish tab." : "Post it from the Publish tab when you're ready.")
        : "Video approved.");
    }
  }

  // --- Title, caption, first comment: the owner's own edits, on every episode that is not posted yet
  function unsavedTexts() { return !!$("#main [data-unsaved]"); }
  function textsBlock() {
    if (!unsavedTexts()) return false;
    toast("You changed the title, caption, comment or keyword message. Save that first.");
    return true;
  }
  function textsHtml(d) {
    const f = d.files || {};
    if ((d.status || {}).posted_at) {
      return "<section class=\"panel\"><h2>Caption</h2><pre class=\"pre-wrap\">" + esc(f.caption_txt || "(none)") + "</pre></section>" +
        "<section class=\"panel\"><h2>First comment</h2><pre class=\"pre-wrap\">" + esc(f.first_comment_txt || "(none)") + "</pre></section>";
    }
    const busy = d.chat_running || !!runningJob();
    const dis = busy ? " disabled" : "";
    return "<section class=\"panel\" id=\"texts\"><h2>Title, caption and first comment</h2>" +
      "<div class=\"field\"><label for=\"tx-title\">Title <span class=\"muted\">(only shown here, not on Instagram)</span></label><input type=\"text\" id=\"tx-title\" maxlength=\"200\" value=\"" + esc(d.title || "") + "\"" + dis + "></div>" +
      "<div class=\"field\"><label for=\"tx-caption\">Caption</label><textarea id=\"tx-caption\" rows=\"10\"" + dis + ">" + esc((f.caption_txt || "").trim()) + "</textarea><small class=\"muted\" id=\"tx-count\"></small></div>" +
      "<div class=\"field\"><label for=\"tx-comment\">First comment <span class=\"muted\">(optional)</span></label><textarea id=\"tx-comment\" rows=\"4\"" + dis + ">" + esc((f.first_comment_txt || "").trim()) + "</textarea></div>" +
      (d.upload ? "<label class=\"sched-check\"><input type=\"checkbox\" id=\"tx-ai\"" + (d.upload.ai_made ? " checked" : "") + dis + "> This video is AI-made (asks Instagram to add its AI label)</label>" : "") +
      "<div class=\"btn-row\"><button class=\"btn btn-small btn-gold\" type=\"button\" id=\"tx-save\"" + dis + ">Save texts</button>" +
      (d.upload && !((d.status || {}).video_review && d.status.video_review.state === "approved") ? "<button class=\"btn btn-small\" type=\"button\" id=\"tx-write\"" + dis + ">" + (f.caption_txt ? "Let Claude write them again" : "Let Claude write them") + "</button>" : "") + "</div>" +
      (d.upload ? "<div class=\"note-box\" id=\"tx-note\" hidden><label for=\"tx-note-text\">What should Claude know or do differently? (optional)</label><textarea id=\"tx-note-text\"></textarea>" +
        "<div class=\"btn-row\" style=\"margin-top:8px\"><button class=\"btn btn-small btn-gold\" type=\"button\" id=\"tx-write-go\">Write them</button><button class=\"btn btn-small btn-ghost\" type=\"button\" id=\"tx-write-no\">Cancel</button></div></div>" : "") + "</section>";
  }
  function bindTexts(el, d) {
    const box = $("#texts", el);
    if (!box) return;
    const cap = $("#tx-caption", box);
    const count = () => { const n = cap.value.trim().length, c = $("#tx-count", box); c.textContent = n.toLocaleString() + " / 2,200 characters"; c.classList.toggle("red-text", n > 2200); };
    count();
    const mark = (e) => { if (e.target.id !== "tx-note-text") box.dataset.unsaved = "1"; count(); };
    box.addEventListener("input", mark);
    const ep = "/api/episode/" + encodeURIComponent(d.id);
    $("#tx-save", box).onclick = async (ev) => {
      ev.target.disabled = true;
      const ai = $("#tx-ai", box);
      try {
        const body = { title: $("#tx-title", box).value, first_comment: $("#tx-comment", box).value };
        if (cap.value.trim() || (d.files || {}).caption_txt) body.caption = cap.value;
        if (ai) body.ai_made = ai.checked;
        await POST(ep + "/texts", body);
        delete box.dataset.unsaved;
        if (unsavedTexts()) { toast("Texts saved. The keyword message is not saved yet.", "ok"); ev.target.disabled = false; }
        else await afterStatusChange("Texts saved.");
      } catch (e) { toast(e.message); ev.target.disabled = false; }
    };
    const w = $("#tx-write", box);
    if (!w) return;
    w.onclick = () => { $("#tx-note", box).hidden = false; $("#tx-note-text", box).focus(); };
    $("#tx-write-no", box).onclick = () => { $("#tx-note", box).hidden = true; };
    $("#tx-write-go", box).onclick = async (ev) => {
      if (textsBlock()) return;
      ev.target.disabled = true;
      try { await POST(ep + "/write-texts", { note: $("#tx-note-text", box).value }); await afterStatusChange("Claude is writing the texts."); loadChat(); }
      catch (e) { toast(e.message); ev.target.disabled = false; }
    };
  }

  // --- A video made outside Reelsmith (owner, 24 Dec 2026)
  function uploadNoteHtml(d) {
    const info = d.upload.info || {};
    let html = "";
    if (d.needs_what === "upload_failed") {
      html += "<section class=\"panel gate\"><h2>The video is not ready</h2><p>Preparing it stopped or failed. Your file is safe; the log on the <a href=\"#/jobs\">Jobs page</a> says why.</p>" +
        "<div class=\"btn-row\"><button class=\"btn btn-gold\" type=\"button\" id=\"up-retry\">Try again</button></div></section>";
    } else if (d.needs_what === "upload_texts") {
      html += "<section class=\"panel gate\"><h2>This video needs a caption</h2><p class=\"small\">Write it below, or let Claude write it. If Claude already tried, its question is in the chat.</p></section>";
    }
    if ((info.warnings || []).length && !(d.status || {}).posted_at) html += "<section class=\"panel\"><h3>Check before you approve</h3><ul class=\"small\">" + info.warnings.map((w) => "<li>" + esc(w) + "</li>").join("") + "</ul></section>";
    return html;
  }
  function bindUpload(el, d) {
    const b = $("#up-retry", el);
    if (b) b.onclick = async () => { await startJob("import", d.id, null, b); try { await loadEpisodes(); } catch (e) { /* ignore */ } refreshEpisode(); };
  }
  function sendVideo(file, onProgress) {          // XMLHttpRequest: fetch cannot report upload progress
    return new Promise((ok, no) => {
      const x = new XMLHttpRequest();
      x.open("POST", "/api/upload/file");
      x.setRequestHeader("Content-Type", "application/octet-stream");
      x.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
      x.onload = () => {
        let r = null;
        try { r = JSON.parse(x.responseText); } catch (e) { /* not JSON */ }
        if (x.status === 200 && r) ok(r); else no(new Error((r && r.error) || "The upload failed (" + x.status + ")."));
      };
      x.onerror = () => no(new Error("The upload was cut off. Check the connection and try again."));
      x.send(file);
    });
  }
  function renderUploadPage() {
    const c = state.channel || {};
    setMain("<div class=\"page-head\"><div><h1>Upload a video</h1><p class=\"lede\">For a finished video made outside Reelsmith. You check it and approve it, then it posts like any other episode, with comment replies and stats.</p></div></div>" +
      "<section class=\"panel upload-form\">" +
      "<div class=\"field\"><label for=\"up-file\">Video <span class=\"muted\">(best: upright 1080×1920 MP4 with sound, 3 seconds to 15 minutes, up to 2 GB)</span></label><input type=\"file\" id=\"up-file\" accept=\"video/*,.mkv\"></div>" +
      "<fieldset class=\"pick-set\"><legend>Title, caption and the rest</legend>" +
        "<label class=\"pick\"><input type=\"radio\" name=\"up-write\" value=\"ai\" checked><span><b>Let Claude write them</b><small>Claude looks at the video and writes the title, caption and first comment by this channel's rules, plus the keyword and message when the channel uses comment replies. You check and change them before approving.</small></span></label>" +
        "<label class=\"pick\"><input type=\"radio\" name=\"up-write\" value=\"me\"><span><b>I'll write them</b><small>You type them on the next page.</small></span></label></fieldset>" +
      "<div class=\"field\"><label for=\"up-title\">Title <span class=\"muted\">(optional)</span></label><input type=\"text\" id=\"up-title\" maxlength=\"200\"></div>" +
      "<div class=\"field\" id=\"up-notes-box\"><label for=\"up-notes\">What is the video about? <span class=\"muted\">(optional; names, sources or a link Claude should use)</span></label><textarea id=\"up-notes\" rows=\"4\" maxlength=\"4000\"></textarea></div>" +
      "<label class=\"sched-check\" id=\"up-listen-box\"><input type=\"checkbox\" id=\"up-listen\" checked> Read the speech in the video with ElevenLabs (uses some of your credits; without it Claude sees only the pictures and your notes)</label>" +
      "<label class=\"sched-check\"><input type=\"checkbox\" id=\"up-ai\"> This video is AI-made (asks Instagram to add its AI label)</label>" +
      "<div class=\"btn-row\" style=\"margin-top:14px\"><button class=\"btn btn-gold\" type=\"button\" id=\"up-go\">Upload</button><span class=\"small\" id=\"up-status\" role=\"status\"></span></div>" +
      "<progress id=\"up-bar\" max=\"1\" value=\"0\" hidden></progress></section>");
    if (c.setup === "draft") $("#up-status").textContent = "This channel is not set up yet, so Claude does not know its caption rules.";
    $$("input[name=up-write]").forEach((r) => { r.onchange = () => { const ai = $("input[name=up-write]:checked").value === "ai"; $("#up-notes-box").hidden = !ai; $("#up-listen-box").hidden = !ai; }; });
    const go = $("#up-go"), bar = $("#up-bar"), note = $("#up-status");
    go.onclick = async () => {
      const file = $("#up-file").files[0];
      if (!file) return toast("Choose the video first.");
      if (file.size > 2 * 1024 * 1024 * 1024) return toast("That video is over 2 GB. Export a smaller file.");
      const ai = $("input[name=up-write]:checked").value === "ai";
      const body = { name: file.name, title: $("#up-title").value, notes: ai ? $("#up-notes").value : "", write: ai, listen: ai && $("#up-listen").checked, ai_made: $("#up-ai").checked };
      const fields = $$(".upload-form input, .upload-form textarea, .upload-form button");
      const leave = (e) => { e.preventDefault(); };
      fields.forEach((x) => { x.disabled = true; });
      window.addEventListener("beforeunload", leave);
      bar.hidden = false;
      note.textContent = "Uploading… keep this page open.";
      try {
        const r = await sendVideo(file, (p) => { bar.value = p; note.textContent = p < 1 ? "Uploading… " + Math.floor(p * 100) + "%. Keep this page open." : "Checking the video…"; });
        body.token = r.token;
        const made = await POST("/api/upload/create", body);
        toast(ai ? "Uploaded. Claude writes the texts next; you can leave this page." : "Uploaded. It is ready to review in a minute.", "ok");
        await loadEpisodes().catch(() => {});
        if (bar.isConnected) location.hash = epLink(made.episode_id, "review");
      } catch (e) {
        toast(e.message);
        if (bar.isConnected) { note.textContent = e.message; bar.hidden = true; bar.value = 0; fields.forEach((x) => { x.disabled = false; }); }
      } finally { window.removeEventListener("beforeunload", leave); }
    };
  }

  // --- Script tab
  function tabScript(el, d) {
    const f = d.files || {};
    let html = "";
    if (!f.script_md) html += "<div class=\"empty\">No script yet. Ask Claude in the chat to research and write it.</div>";
    else html += "<section class=\"panel\">" + md(f.script_md, "md-script") + "</section>";
    if (f.vo_txt || f.cta_txt) {
      html += "<div class=\"grid-2\" style=\"margin-top:16px\">";
      if (f.vo_txt) html += textPanel("Voice script (vo.txt)", f.vo_txt, "vo", "ml vo-text");
      if (f.cta_txt) html += textPanel("Closing question (cta.txt)", f.cta_txt, "cta", "ml vo-text");
      html += "</div>";
    }
    el.innerHTML = html;
    bindCopy(el, { vo: f.vo_txt, cta: f.cta_txt });
  }
  function textPanel(title, text, key, cls) {
    return "<section class=\"panel\"><div class=\"box-head\"><h3>" + esc(title) + "</h3>" +
      "<button class=\"btn btn-small\" type=\"button\" data-copy=\"" + key + "\">Copy</button></div>" +
      "<div class=\"textbox " + (cls || "") + "\">" + esc(text) + "</div></section>";
  }
  // Texts for an outside comment-to-DM tool: someone comments the keyword, the tool replies and sends the resource.
  // Keyword + what it sends (owner, 8 Dec 2026): one form for an episode's keyword (Post tab) and the channel's keywords
  // (Tracking). Saved by the server, sent by tools/ig_comments.py when comment replies are on.
  function ruleFieldsHtml(r, opts) {
    r = r || {};
    opts = opts || {};
    const have = (r.public_replies || []).filter(Boolean);
    const reps = have.concat(Array(10).fill("")).slice(0, Math.min(10, Math.max(5, have.length + 1)));
    const tips = ["Sent! Check your messages 📩", "Done, look in your inbox", "On its way to your messages", "Check your DMs 👀", "Sent it over, enjoy"];
    const msgLen = (r.resource_message || "").length + (r.resource_link ? r.resource_link.length + 2 : 0);
    return "<div class=\"kw-form\">" +
      "<label class=\"kw-key\">Keyword<input type=\"text\" data-f=\"keyword\" maxlength=\"30\" placeholder=\"SHEET\" value=\"" + esc(r.keyword || "") + "\">" +
        "<span class=\"muted small\">One word people comment. Any case matches.</span></label>" +
      (opts.channel ? "<label class=\"sched-check\"><input type=\"checkbox\" data-f=\"enabled\"" + (r.enabled === false ? "" : " checked") + "> On</label>" : "") +
      "<div class=\"kw-replies\"><span class=\"small\"><b>Public reply under the comment</b> <span class=\"muted\">(5 to 10 different wordings, picked at random and tagged with the person's name, so Instagram does not see the same reply again and again)</span></span>" +
        reps.map((t, k) => "<input type=\"text\" data-f=\"reply" + k + "\" maxlength=\"300\" placeholder=\"" + esc(tips[k] || "Another wording") + "\" value=\"" + esc(t) + "\">").join("") + "</div>" +
      "<label>Private message with the resource<textarea data-f=\"resource_message\" rows=\"4\" maxlength=\"1000\" placeholder=\"Here's the sheet. Fill your salary in row 1 and it splits the rest.\">" + esc(r.resource_message || "") + "</textarea></label>" +
      "<label>Link in the message <span class=\"muted small\">(optional)</span><input type=\"url\" data-f=\"resource_link\" placeholder=\"https://…\" value=\"" + esc(r.resource_link || "") + "\"></label>" +
      "<label>Button text for the link <span class=\"muted small\">(up to 20 characters; the link goes as a button people tap)</span><input type=\"text\" data-f=\"button_title\" maxlength=\"20\" placeholder=\"Open link\" value=\"" + esc(r.button_title || "") + "\"></label>" +
      "<p class=\"muted small kw-count\">" + msgLen + " / 1000 characters</p>" +
      (opts.del ? "<button class=\"btn btn-small btn-ghost\" type=\"button\" data-kw-del>Remove this keyword</button>" : "") + "</div>";
  }
  function readRule(box) {
    const v = (f) => { const x = box.querySelector("[data-f=\"" + f + "\"]"); return x ? (x.type === "checkbox" ? x.checked : x.value.trim()) : ""; };
    const out = { keyword: v("keyword"), public_replies: Array.from(box.querySelectorAll("[data-f^=\"reply\"]")).map((x) => x.value.trim()).filter(Boolean), resource_message: v("resource_message"), resource_link: v("resource_link"), button_title: v("button_title") };
    if (box.querySelector("[data-f=\"enabled\"]")) out.enabled = v("enabled");
    return out;
  }
  function bindRuleCounters(el) {
    $$(".kw-form", el).forEach((box) => {
      const upd = () => { const r = readRule(box); const n = r.resource_message.length + (r.resource_link ? r.resource_link.length + 2 : 0);
        const c = box.querySelector(".kw-count"); if (c) { c.textContent = n + " / 1000 characters"; c.classList.toggle("red-text", n > 1000); } };
      $$("textarea, input", box).forEach((x) => { x.addEventListener("input", upd); });
    });
  }
  function autoReplyHtml(raw) {
    let a = null;
    if (raw) { try { a = JSON.parse(raw); } catch (e) { a = null; } }
    const wall = !!(a && a.follow_message);
    return { html: "<section class=\"panel\" id=\"ar-panel\"><div class=\"box-head\"><h2>Keyword and private message</h2>" +
        (a && a.keyword ? "<span class=\"chip\">" + esc(a.keyword) + "</span>" : "") + "</div>" +
      "<p class=\"muted small\" style=\"margin-top:0\">" + (a ? "Claude's draft is filled in: change anything and save. " : "No keyword yet for this reel. Type one, or ask Claude in the chat to write the kit. ") +
        "When comment replies are on (Tracking page), everyone who comments this word gets the public reply and the message. " +
        "The caption has to ask for the word.</p>" +
      (raw && !a ? "<p class=\"red-text small\">auto-reply.json could not be read; saving here replaces it.</p>" : "") +
      ruleFieldsHtml(a || {}) +
      (wall ? "<p class=\"muted small\">The follow-first texts Claude wrote are kept for an outside tool; the dashboard itself sends the resource to everyone who comments the word.</p>" : "") +
      "<div class=\"btn-row\"><button class=\"btn btn-small btn-gold\" type=\"button\" id=\"ar-save\">Save keyword and message</button><span class=\"small\" id=\"ar-note\"></span></div></section>", copy: {} };
  }
  function bindAutoReply(el, d) {
    const box = $("#ar-panel", el);
    if (!box) return;
    bindRuleCounters(box);
    box.addEventListener("input", () => { box.dataset.unsaved = "1"; });
    $("#ar-save", box).onclick = async (ev) => {
      ev.target.disabled = true;
      try {
        const r = await POST("/api/episode/" + encodeURIComponent(d.id) + "/auto-reply", readRule(box));
        $("#ar-note", box).textContent = (r.warnings || []).join(" ");
        delete box.dataset.unsaved;
        toast("Saved: " + r.auto_reply.keyword, "ok");
      } catch (e) { toast(e.message); }
      ev.target.disabled = false;
    };
  }

  function bindCopy(el, map) {
    $$("[data-copy]", el).forEach((b) => { b.onclick = () => copyText(map[b.dataset.copy] || "", b); });
  }

  // --- Research tab
  function tabResearch(el, d) {
    const f = d.files || {};
    let html = "";
    let topic = null;
    try { topic = f.topic_json ? JSON.parse(f.topic_json) : null; } catch (e) { topic = null; }
    if (topic && !f.research_md) {
      html += "<section class=\"panel\"><h2>Topic</h2><dl class=\"kv\"><dt>Title</dt><dd>" + esc(topic.title) + "</dd>" +
        (topic.hook ? "<dt>Hook</dt><dd>" + esc(topic.hook) + "</dd>" : "") + (topic.why ? "<dt>Why</dt><dd>" + esc(topic.why) + "</dd>" : "") +
        "</dl>" + ((topic.sources || []).length ? "<div class=\"sources\" style=\"margin-top:10px\">" + topic.sources.map((s) => "<a class=\"chip\" target=\"_blank\" rel=\"noopener noreferrer\" href=\"" + esc(safeUrl(s.url)) + "\">" + esc(s.name || s.url) + " ↗</a>").join("") + "</div>" : "") + "</section>";
    }
    if (f.research_md) html += "<section class=\"panel\">" + md(f.research_md) + "</section>";
    else html += "<div class=\"empty\" style=\"margin-top:16px\">No research yet.</div>";

    const credits = d.credits || [];
    const photos = d.photos || [];
    if (credits.length || photos.length) {
      const byUrl = {};
      credits.forEach((c) => { if (c.file_url) byUrl[c.file_url] = c; });
      const items = credits.map((c) => photoHtml(c.file_url, c));
      photos.forEach((p) => { if (!byUrl[p]) items.push(photoHtml(p, null)); });
      html += "<section class=\"panel\"><h2>Photos (" + items.length + ")</h2><div class=\"photos\">" + items.join("") + "</div></section>";
    }
    el.innerHTML = html;
  }
  function photoHtml(url, c) {
    const name = mediaName(url);
    const meta = c
      ? "<b title=\"" + esc(c.title || name) + "\">" + esc(name) + "</b><div class=\"lic\">" + esc(c.license || "licence ?") + "</div>" +
        "<div class=\"muted\">" + esc(c.artist || "author unknown") + "</div>" +
        (c.page ? "<a href=\"" + esc(safeUrl(c.page)) + "\" target=\"_blank\" rel=\"noopener noreferrer\">Source page ↗</a>" : "")
      : "<b>" + esc(name) + "</b><div class=\"warn\">No licence recorded in credits.json</div>";
    return "<figure class=\"photo\" style=\"margin:0\"><a class=\"img\" href=\"" + esc(url) + "\" target=\"_blank\" rel=\"noopener\" style=\"background-image:url('" + esc(url) + "')\" aria-label=\"Open " + esc(name) + "\"></a><figcaption class=\"meta\">" + meta + "</figcaption></figure>";
  }

  // --- Post tab
  async function shareToPhone(id, what, btn) {
    if (btn) btn.disabled = true;
    try {
      const r = await POST("/api/episode/" + encodeURIComponent(id) + "/share", { what });
      toast("Share menu opened at your pointer with " + r.files.join(", ") + ". Choose LocalSend, AirDrop or anything else.", "ok");
    } catch (e) { toast(e.message); }
    if (btn) btn.disabled = false;
  }
  function tabPost(el, d) {
    const sharePanel = (d.final_video || (d.post_kit && d.post_kit.exists))
      ? "<section class=\"panel share-panel\"><h2>Share</h2><p class=\"small muted\">Opens the macOS Share menu (like Finder's) at your pointer with the video, caption.txt and first-comment.txt attached. Pick LocalSend, AirDrop, Messages…</p>" +
        "<div class=\"btn-row\"><button class=\"btn btn-gold\" type=\"button\" data-share=\"kit\">Share…</button><button class=\"btn\" type=\"button\" data-share=\"video\">Share video only…</button></div></section>"
      : "";
    const cleanupHtml = (() => {
      const st0 = d.status || {};
      if (!st0.posted_at) return "";
      const c = st0.cleanup;
      return "<section class=\"panel\"><h2>Clean up</h2>" +
        (c ? "<p class=\"small\">Cleaned " + esc(fmtDate(c.at)) + ": " + esc(String(c.freed_mb)) + " MB deleted" + (c.files ? " (" + esc(String(c.files)) + " files)" : "") + ". The videos, audio and pictures of this episode are gone from this computer; its script, caption, sources and numbers stay.</p>"
           : "<p class=\"small muted\">After posting, every video, audio and picture file of this episode is deleted for good (the posted video too: it lives on Instagram). The script, research, caption, sources and numbers stay.</p>") +
        "<div class=\"btn-row\"><button class=\"btn\" type=\"button\" id=\"run-cleanup\">" + (c ? "Clean up again" : "Clean up now") + "</button></div></section>";
    })();
    const f = d.files || {};
    const st = d.status || {};
    const kit = d.post_kit || { exists: false, files: [] };
    const cover = (kit.files || []).find((x) => /^cover\./i.test(x.name));
    const approved = st.video_review && st.video_review.state === "approved";
    const finalName = d.final_video ? mediaName(d.final_video) : null;
    let html = "<div class=\"grid-2\">";
    html += f.caption_txt ? textPanel("Caption", f.caption_txt, "caption", "") : "<section class=\"panel\"><h3>Caption</h3><p class=\"muted\">No caption.txt yet.</p></section>";
    html += f.first_comment_txt ? textPanel("First comment (pin it)", f.first_comment_txt, "comment", "") : "<section class=\"panel\"><h3>First comment</h3><p class=\"muted\">No first-comment.txt yet.</p></section>";
    html += "</div>";
    const ar = autoReplyHtml(f.auto_reply_json);
    html += ar.html;

    // post kit
    const kitJob = latestJob("postkit");
    html += "<section class=\"panel\"><h2>Post kit</h2><div class=\"grid-2\"><div>";
    if (cover) html += "<a href=\"" + esc(cover.url) + "\" target=\"_blank\" rel=\"noopener\"><img class=\"cover\" src=\"" + esc(cover.url) + "\" alt=\"Cover image\"></a>";
    else html += "<p class=\"muted\">No cover yet. Making the post kit creates it.</p>";
    html += "</div><div>";
    if (kit.exists) {
      html += "<p class=\"small\"><span class=\"chip green\">Kit ready</span> in <span class=\"mono\">ready-to-post/" + esc(d.id) + "/</span></p><ul class=\"file-list\">" +
        (kit.files || []).map((x) => "<li><a href=\"" + esc(x.url) + "\" target=\"_blank\" rel=\"noopener\"" + (/\.(mp4|jpg|png)$/i.test(x.name) ? " download" : "") + ">" + esc(x.name) + "</a></li>").join("") + "</ul>";
      if (kit.dir_url) html += "<p class=\"small\" style=\"margin-top:8px\"><a href=\"" + esc(kit.dir_url) + "\" target=\"_blank\" rel=\"noopener\">Open kit folder ↗</a></p>";
    } else if ((d.status || {}).posted_at) {
      html += "<p class=\"small\"><span class=\"chip green\">Posted</span> The kit's video copy was tidied away after posting; the caption, first comment and cover are kept" +
        ((kit.files || []).length ? ":" : ".") + "</p>" +
        ((kit.files || []).length ? "<ul class=\"file-list\">" + kit.files.map((x) => "<li><a href=\"" + esc(x.url) + "\" target=\"_blank\" rel=\"noopener\">" + esc(x.name) + "</a></li>").join("") + "</ul>" : "");
    } else {
      html += "<p class=\"muted small\">No post kit yet.</p>";
    }
    html += "<div class=\"btn-row\" style=\"margin-top:10px\"><button class=\"btn " + (kit.exists || (d.status || {}).posted_at ? "" : "btn-gold") + "\" id=\"make-kit\" type=\"button\"" +
      (!approved || !finalName ? " disabled" : "") + ">" + (kit.exists ? "Remake post kit" : "Make post kit") + "</button></div>" +
      (!approved ? "<p class=\"muted small\">Approve the video on the Review tab first.</p>" : "<p class=\"muted small\">Uses " + esc(finalName || "?") + ".</p>") +
      jobBox(kitJob) + "</div></div></section>";

    // posting
    html += "<section class=\"panel\"><h2>Posting</h2>";
    if (st.posted_at) {
      html += "<dl class=\"kv\"><dt>Posted</dt><dd>" + esc(fmtDate(st.posted_at)) + "</dd><dt>Instagram</dt><dd>" +
        (st.ig_url ? "<a href=\"" + esc(safeUrl(st.ig_url)) + "\" target=\"_blank\" rel=\"noopener noreferrer\">" + esc(st.ig_url) + "</a>" : "<span class=\"muted\">no link saved</span>") + "</dd></dl>" +
        "<div class=\"btn-row\" style=\"margin-top:12px\"><a class=\"btn\" href=\"" + epLink(d.id, "tracking") + "\">Add numbers</a>" +
        "<span><button class=\"btn btn-red btn-small\" id=\"unmark\" type=\"button\">Un-mark posted</button></span></div>";
    } else {
      html += "<p class=\"muted small\">Post by hand from the kit, then record it here.</p>" +
        "<div class=\"grid-2\"><div class=\"field\"><label for=\"posted-at\">Posted at</label><input type=\"datetime-local\" id=\"posted-at\" value=\"" + dtLocalValue(new Date()) + "\"></div>" +
        "<div class=\"field\"><label for=\"ig-url\">Instagram reel link</label><input type=\"url\" id=\"ig-url\" placeholder=\"https://www.instagram.com/reel/…\"></div></div>" +
        "<button class=\"btn btn-gold\" id=\"mark-posted\" type=\"button\">Mark as posted</button>";
    }
    html += "</section>";
    el.innerHTML = sharePanel + html + cleanupHtml;
    $$("[data-share]", el).forEach((b) => { b.onclick = () => shareToPhone(d.id, b.dataset.share, b); });
    const rc = $("#run-cleanup", el);
    if (rc) rc.onclick = (ev) => confirmInline(ev.currentTarget, "Delete this episode's videos, audio and pictures for good? This cannot be undone.",
      () => startJob("cleanup", d.id, null, rc), { yes: "Clean up" });

    bindCopy(el, Object.assign({ caption: f.caption_txt, comment: f.first_comment_txt }, ar.copy));
    bindAutoReply(el, d);
    const mk = $("#make-kit", el);
    if (mk) mk.onclick = (ev) => {
      const go = () => startJob("postkit", d.id, null, mk);
      if (kit.exists) confirmInline(ev.currentTarget, "Replace the existing kit files?", go, { yes: "Remake" });
      else go();
    };
    const mp = $("#mark-posted", el);
    if (mp) mp.onclick = async () => {
      const v = $("#posted-at").value;
      const when = v ? new Date(v) : new Date();
      if (isNaN(when)) { toast("That date doesn't look right."); return; }
      const ig = $("#ig-url").value.trim();
      if (ig && !/^https?:\/\//i.test(ig)) { toast("The Instagram link should start with https://"); return; }
      mp.disabled = true;
      try {
        await POST("/api/episode/" + encodeURIComponent(d.id) + "/posted", { posted_at: isoLocal(when), ig_url: ig || null });
        await afterStatusChange("Marked as posted. Numbers are due at 24 h, 72 h and 7 days.");
      } catch (e) { toast(e.message); mp.disabled = false; }
    };
    const um = $("#unmark", el);
    if (um) um.onclick = (ev) => confirmInline(ev.currentTarget, "Un-mark as posted? Saved numbers stay.", async () => {
      try {
        await POST("/api/episode/" + encodeURIComponent(d.id) + "/posted", { posted_at: null });
        await afterStatusChange("Un-marked.");
      } catch (e) { toast(e.message); }
    }, { yes: "Un-mark" });
  }

  // --- Tracking tab
  function tabTracking(el, d) {
    const st = d.status || {};
    const metrics = (st.metrics || []).slice().sort((a, b) => String(a.at).localeCompare(String(b.at)));
    const due = d.metrics_due || [];
    let html = "";
    if (!st.posted_at) {
      html += "<div class=\"empty\">Not posted yet. Mark it as posted on the <a href=\"" + epLink(d.id, "post") + "\">Post</a> tab, then add numbers here.</div>";
    }
    if (due.length) {
      html += "<div class=\"due\"><span class=\"badge\">Numbers due</span>" + due.map((x) => "<span class=\"chip gold\">" + esc(x) + "</span>").join("") +
        "<span class=\"muted small\">Open Instagram Insights for the reel and copy the numbers below.</span></div>";
    }
    const firstDue = due[0] || "24h";
    const labels = ["24h", "72h", "7d"];
    html += "<section class=\"panel\"><h2>Add a snapshot</h2><form id=\"metrics-form\" class=\"metrics-form\">" +
      "<div><label for=\"m-label\">When</label><select id=\"m-label\">" + labels.map((l) => "<option" + (l === firstDue ? " selected" : "") + ">" + l + "</option>").join("") + "<option value=\"other\">other…</option></select></div>" +
      "<div id=\"m-other-wrap\" hidden><label for=\"m-other\">Label</label><input type=\"text\" id=\"m-other\" placeholder=\"e.g. 30d\"></div>" +
      METRIC_FIELDS.map((k) => "<div><label for=\"m-" + k + "\">" + k[0].toUpperCase() + k.slice(1) + "</label><input type=\"number\" min=\"0\" step=\"1\" inputmode=\"numeric\" id=\"m-" + k + "\"></div>").join("") +
      "<div><button class=\"btn btn-gold\" type=\"submit\" style=\"width:100%\">Save</button></div></form>" +
      "<p class=\"muted small\" style=\"margin:8px 0 0\">Saving a label that already exists replaces it.</p></section>";
    html += "<section class=\"panel\"><h2>Snapshots</h2>";
    if (!metrics.length) html += "<p class=\"muted\">No numbers yet.</p>";
    else {
      html += "<div class=\"table-wrap\"><table><thead><tr><th>Label</th><th>Saved</th>" + METRIC_FIELDS.map((k) => "<th class=\"num\">" + k + "</th>").join("") + "</tr></thead><tbody>" +
        metrics.map((m) => "<tr><td><span class=\"chip\">" + esc(m.label) + "</span></td><td class=\"small muted nowrap\">" + esc(fmtDate(m.at)) + "</td>" +
          METRIC_FIELDS.map((k) => "<td class=\"num\">" + num(m[k]) + "</td>").join("") + "</tr>").join("") + "</tbody></table></div>";
    }
    html += "</section>";
    el.innerHTML = html;

    const sel = $("#m-label", el);
    sel.onchange = () => { $("#m-other-wrap").hidden = sel.value !== "other"; };
    $("#metrics-form", el).onsubmit = async (ev) => {
      ev.preventDefault();
      const label = sel.value === "other" ? $("#m-other").value.trim() : sel.value;
      if (!label) { toast("Give the snapshot a label."); return; }
      const body = { label };
      for (const k of METRIC_FIELDS) {
        const v = $("#m-" + k).value.trim();
        if (v !== "" && (isNaN(Number(v)) || Number(v) < 0)) { toast(k + " should be a number."); return; }
        body[k] = v === "" ? 0 : Math.round(Number(v));
      }
      const replacing = metrics.some((m) => m.label === label);
      const save = async () => {
        try { await POST("/api/episode/" + encodeURIComponent(d.id) + "/metrics", body); await afterStatusChange(label + " numbers saved."); }
        catch (e) { toast(e.message); }
      };
      if (replacing) confirmInline(ev.submitter || $("#metrics-form button[type=submit]"), "Replace the saved " + label + " numbers?", save, { yes: "Replace", calm: true });
      else save();
    };
  }

  // --- Build tab
  const BUILD_ACTIONS = [
    ["build", "Build", "Runs tools/build.py: makes the composition and the audio mix."],
    ["check", "Check", "Lints the HyperFrames project for errors."],
    ["snapshot", "Snapshots", "Grabs still frames at the given seconds so you can eyeball the video."],
    ["render", "Render video", "Renders the final Instagram video (storybook episodes: about 2 minutes; older episodes: several minutes). Resets the video review."],
  ];
  function latestJob(action) {
    const list = state.episodeJobs.filter((j) => !action || j.action === action);
    list.sort((a, b) => String(b.started).localeCompare(String(a.started)));
    const j = list[0];
    return j ? Object.assign({}, j, state.jobCache[j.job_id] || {}) : null;
  }
  function jobBox(j) {
    if (!j) return "";
    const outs = (j.outputs || []).filter((u) => /\.(png|jpe?g|webp)$/i.test(u));
    const other = (j.outputs || []).filter((u) => !/\.(png|jpe?g|webp)$/i.test(u));
    return "<div class=\"job-box\" data-job-box=\"" + esc(j.job_id) + "\" style=\"margin-top:12px\">" +
      "<div class=\"btn-row small\"><strong>" + esc(JOB_LABEL[j.action] || j.action) + "</strong>" + jobChip(j.state) +
      "<span class=\"muted\">" + esc(fmtDate(j.started)) + (j.ended ? " → " + esc(fmtDate(j.ended)) : "") + "</span>" +
      (j.state === "running" ? "<span class=\"spinner\"></span><button class=\"btn btn-small btn-ghost\" type=\"button\" data-job-stop=\"" + esc(j.job_id) + "\">Stop</button>" : "") + "</div>" +
      "<pre class=\"log\" data-job-log=\"" + esc(j.job_id) + "\">" + esc(j.log_tail || (j.state === "running" ? "Starting…" : "(open to load the log)")) + "</pre>" +
      (outs.length ? "<div class=\"thumbs\">" + outs.map((u) => "<a href=\"" + esc(u) + "\" target=\"_blank\" rel=\"noopener\" style=\"background-image:url('" + esc(u) + "')\" title=\"" + esc(mediaName(u)) + "\"></a>").join("") + "</div>" : "") +
      (other.length ? "<ul class=\"file-list\">" + other.map((u) => "<li><a href=\"" + esc(u) + "\" target=\"_blank\" rel=\"noopener\">" + esc(mediaName(u)) + "</a></li>").join("") + "</ul>" : "") +
      "</div>";
  }
  function voiceLabels(info) {
    const l = info.labels || {};
    return ["gender", "age", "accent", "language", "use_case"].filter((k) => l[k]).map((k) => "<span class=\"chip\">" + esc(String(l[k]).replace(/_/g, " ")) + "</span>").join(" ");
  }
  function voicePanelHtml(d) {
    const v = d.voice || {};
    const vw = d.voiced_with;
    const chk = state.voiceCheck && state.voiceCheck.ep === d.id ? state.voiceCheck : null;
    const credits = d.vo_chars ? " (about " + d.vo_chars.toLocaleString() + " ElevenLabs credits)" : "";
    const defOn = d.use_default_voice !== false;
    const swap = (d.voice_replaced || []).find((x) => vw && x.to === vw && x.from && (x.who || []).includes(null));
    const swapped = swap && swap.from === v.id;
    let h = "<section class=\"panel\" id=\"voice-panel\"><h2>Voice</h2>" +
      "<label class=\"small\"><input type=\"checkbox\" id=\"voice-default-on\"" + (defOn ? " checked" : "") + "> Use the channel's default voice (all episodes of this channel)</label>" +
      (defOn ? "" : "<p class=\"muted small\">Off: each video gets a voice that suits it, from the approved voices in the cast, or found on ElevenLabs when none is available.</p>") +
      (v.id ? "<p class=\"small\">Using <b>" + esc(v.name || v.id) + "</b> <code>" + esc(v.id) + "</code> · " +
        ({ episode: "set for this episode", story: "chosen for this story" }[v.source] || "channel default") + "</p>"
        : "<p class=\"small\">No voice chosen yet: one is picked when the voiceover is recorded.</p>") +
      (d.voice_en && d.voice_en.id ? "<p class=\"small muted\">English lines: <b>" + esc(d.voice_en.name || "") + "</b> <code>" + esc(d.voice_en.id) + "</code></p>" : "");
    if (swapped) {
      h += "<div class=\"warn-box small\">This voice was not available, so the voiceover was recorded with <b>" + esc(swap.name || vw) + "</b> <code>" + esc(vw) + "</code> instead. ElevenLabs said: " + esc(swap.why || "") + "</div>";
    } else if (vw && v.id && vw !== v.id) {
      h += "<div class=\"warn-box small\">The current voiceover was recorded with <code>" + esc(vw) + "</code>. Re-record it to use this voice" + esc(credits) + ".<div class=\"btn-row\" style=\"margin-top:8px\"><button class=\"btn btn-gold\" type=\"button\" id=\"voice-rerecord\">Re-record voice…</button></div></div>";
    } else if (!vw && v.id) {
      h += "<p class=\"muted small\">This voice is used when the voiceover is recorded.</p>";
    }
    h += "<label class=\"small muted\" for=\"voice-id\">Paste an ElevenLabs voice ID (from the voice's page or the Voice Library)</label>" +
      "<div class=\"inline-input\"><input type=\"text\" id=\"voice-id\" placeholder=\"e.g. pNInz6obpgDQGcFmaJgB\" value=\"" + esc(chk ? chk.id : "") + "\" autocomplete=\"off\" spellcheck=\"false\">" +
      "<button class=\"btn\" type=\"button\" id=\"voice-check\">Check</button></div>";
    if (chk && chk.loading) h += "<p class=\"muted small\"><span class=\"spinner\" style=\"display:inline-block;vertical-align:middle\"></span> Looking up the voice…</p>";
    if (chk && chk.error) h += "<p class=\"small red-text\">" + esc(chk.error) + "</p>";
    if (chk && chk.info) {
      const i = chk.info;
      h += "<div class=\"voice-result\"><p><b>" + esc(i.name) + "</b> " + (i.in_account ? "<span class=\"chip green\">Ready to use</span>" : "<span class=\"chip gold\">Voice Library</span>") + "</p>" +
        "<p class=\"small\">" + voiceLabels(i) + "</p>" + (i.description ? "<p class=\"muted small\">" + esc(i.description) + "</p>" : "") +
        (i.preview_url ? "<audio controls preload=\"none\" src=\"" + esc(safeUrl(i.preview_url)) + "\"></audio><p class=\"muted small\">ElevenLabs' sample clip (usually English). Malayalam will sound different.</p>" : "") +
        (!i.in_account && String(i.tier || "").toLowerCase() === "free"
          ? "<div class=\"warn-box small\">This is a Voice Library voice. ElevenLabs lets <b>paid plans</b> (Starter, about $5/month) use library voices directly, with nothing saved to your account. Your plan is <b>Free</b>, so recording with this voice will fail until you upgrade. You can still pick it now.</div>"
          : "") +
        "<div class=\"btn-row\"><button class=\"btn btn-green\" type=\"button\" data-voice-use=\"episode\">Use for this episode</button><button class=\"btn\" type=\"button\" data-voice-use=\"channel\">Make channel default</button><button class=\"btn btn-ghost\" type=\"button\" data-voice-use=\"english\">Use for English lines</button></div></div>";
    }
    if (v.source === "episode") h += "<div class=\"btn-row\" style=\"margin-top:10px\"><button class=\"btn btn-ghost btn-small\" type=\"button\" id=\"voice-reset\">" + (defOn ? "Use the channel default instead" : "Clear this episode's voice") + "</button></div>";
    return h + "</section>";
  }
  function bindVoicePanel(el, d) {
    const redraw = () => { const p = $("#voice-panel", el); if (p) { p.outerHTML = voicePanelHtml(d); bindVoicePanel(el, d); } };
    const check = async () => {
      const id = ($("#voice-id", el).value || "").trim();
      if (!id) { toast("Paste a voice ID first."); return; }
      state.voiceCheck = { ep: d.id, id, loading: true }; redraw();
      try { state.voiceCheck = { ep: d.id, id, info: await GET("/api/voice/" + encodeURIComponent(id)) }; }
      catch (e) { state.voiceCheck = { ep: d.id, id, error: e.message }; }
      redraw();
    };
    $("#voice-check", el).onclick = check;
    const def = $("#voice-default-on", el);
    def.onchange = async () => {
      def.disabled = true;
      try { await POST("/api/settings", { use_default_voice: def.checked }); await afterStatusChange(def.checked ? "Channel default voice is on." : "Channel default voice is off."); }
      catch (e) { toast(e.message); def.checked = !def.checked; def.disabled = false; }
    };
    $("#voice-id", el).onkeydown = (ev) => { if (ev.key === "Enter") check(); };
    const add = $("#voice-add", el);
    if (add) add.onclick = async () => {
      add.disabled = true;
      try { await POST("/api/voice/" + encodeURIComponent(state.voiceCheck.id) + "/add", {}); toast("Added to your ElevenLabs voices.", "ok"); await check(); }
      catch (e) { toast(e.message); add.disabled = false; }
    };
    $$("[data-voice-use]", el).forEach((b) => {
      b.onclick = async () => {
        b.disabled = true;
        const id = state.voiceCheck.id;
        try {
          if (b.dataset.voiceUse === "channel") await POST("/api/settings", { voice_id: id });
          else if (b.dataset.voiceUse === "english") await POST("/api/settings", { voice_id: id, lang: "en" });
          else await POST("/api/episode/" + encodeURIComponent(d.id) + "/voice", { voice_id: id });
          state.voiceCheck = null;
          await afterStatusChange(b.dataset.voiceUse === "channel" ? (d.use_default_voice === false ? "Saved, but the default voice is switched off." : "Channel default voice updated.") : b.dataset.voiceUse === "english" ? "English voice updated." : "Voice set for this episode.");
        } catch (e) { toast(e.message); b.disabled = false; }
      };
    });
    const reset = $("#voice-reset", el);
    if (reset) reset.onclick = async () => {
      try { await POST("/api/episode/" + encodeURIComponent(d.id) + "/voice", { voice_id: null }); await afterStatusChange(d.use_default_voice === false ? "Episode voice cleared." : "Back to the channel default voice."); }
      catch (e) { toast(e.message); }
    };
    const rr = $("#voice-rerecord", el);
    if (rr) rr.onclick = () => {
      const v = d.voice || {};
      sendChat(d.id, "Re-record the voiceover for this episode with voice " + v.id + " (" + (v.name || "") + "): run tools/vo_elevenlabs.py (it picks up the episode's voice setting), then tools/vo_append.py for the closing question, then rebuild. Estimate the credits and ask me to confirm first.", { open: true });
    };
  }
  // Character voices: who reads each @NAME: line, this channel's cast (brand/voices.json), and a free Voice Library search.
  function castPanelHtml(d) {
    const cast = d.cast || {}, roles = Object.keys(cast), sp = d.speakers || [], f = state.castFind && state.castFind.ep === d.id ? state.castFind : {};
    const posted = !!(d.status || {}).posted_at;
    let h = "<section class=\"panel\" id=\"cast-panel\"><h2>Character voices</h2>";
    if (sp.length) {
      h += "<p class=\"muted small\" style=\"margin-top:0\">Each character's lines (<code>@NAME:</code> in the narration) are read by the voice chosen here." +
        (sp.some((x) => x.recorded === false) ? " <b>Some lines were recorded with another voice: record the voice again to hear the change.</b>" : "") + "</p><div class=\"cast-map\">";
      sp.forEach((x) => {
        const opts = "<option value=\"\"" + (!x.voice ? " selected" : "") + ">— narrator reads it —</option>" +
          roles.map((r) => "<option value=\"" + esc(r) + "\"" + (x.role === r ? " selected" : "") + ">" + esc(r.replace(/_/g, " ").toLowerCase()) + " · " + esc((cast[r].name || "").split(" - ")[0]) + "</option>").join("") +
          (x.voice && !x.role ? "<option selected value=\"" + esc(x.voice) + "\">voice " + esc(x.voice) + "</option>" : "");
        h += "<div class=\"cast-row\"><b>" + esc(x.name) + "</b><select data-speaker=\"" + esc(x.name) + "\"" + (posted ? " disabled" : "") + ">" + opts + "</select>" +
          (!x.voice ? "<span class=\"chip red\">no voice</span>" : x.recorded === false ? "<span class=\"chip gold\">not recorded yet</span>" : "") + "</div>";
      });
      h += "</div>";
    } else {
      h += "<p class=\"muted small\" style=\"margin-top:0\">This narration has no character lines; the narrator reads everything.</p>";
    }
    h += "<h3>This channel's cast</h3>";
    h += roles.length ? "<div class=\"bed-list\">" + roles.map((r) => {
      const c = cast[r];
      return "<div class=\"bed\"><div class=\"bed-head\"><div><b>" + esc(r.replace(/_/g, " ").toLowerCase()) + "</b> " +
        (c.approved ? "<span class=\"chip green\">approved</span>" : "<span class=\"chip gold\">not approved</span>") +
        "<div class=\"small\">" + esc(c.name || c.id) + "</div><div class=\"muted small\">" + esc(c.for || "") + "</div></div></div>" +
        (c.preview_url ? "<audio controls preload=\"none\" src=\"" + esc(safeUrl(c.preview_url)) + "\"></audio>" : "") +
        "<div class=\"btn-row\">" + (c.approved ? "<button class=\"btn btn-small btn-ghost\" type=\"button\" data-cast-approve=\"" + esc(r) + "\" data-v=\"0\">Withdraw approval</button>"
          : "<button class=\"btn btn-small btn-green\" type=\"button\" data-cast-approve=\"" + esc(r) + "\" data-v=\"1\">Approve</button>") +
        "<button class=\"btn btn-small btn-ghost\" type=\"button\" data-cast-drop=\"" + esc(r) + "\">Take out of cast</button></div></div>";
    }).join("") + "</div>" : "<p class=\"muted small\">No cast yet. Find voices below and add them by role (old woman, young man, child…). Claude does the same when a story needs a voice the cast lacks.</p>";
    h += "<h3>Find a voice</h3><p class=\"muted small\" style=\"margin-top:0\">Free: searches ElevenLabs' Voice Library, nothing is recorded. Any language works: ElevenLabs reads " +
      esc(d.language_code || "the narration's language") + " with any voice; voices verified in it come first. The sample clip is usually English.</p>" +
      "<div class=\"cast-find\"><select id=\"cf-gender\"><option value=\"\">any gender</option><option value=\"female\">female</option><option value=\"male\">male</option></select>" +
      "<select id=\"cf-age\"><option value=\"\">any age</option><option value=\"young\">young</option><option value=\"middle_aged\">middle aged</option><option value=\"old\">old</option></select>" +
      "<input type=\"text\" id=\"cf-words\" placeholder=\"e.g. warm grandmother, calm\" value=\"" + esc(f.words || "") + "\">" +
      "<label class=\"small\"><input type=\"checkbox\" id=\"cf-lang\"" + (f.lang ? " checked" : "") + "> only labelled " + esc(d.language_code || "") + "</label>" +
      "<button class=\"btn\" type=\"button\" id=\"cf-go\">Search</button></div>";
    if (f.loading) h += "<p class=\"muted small\"><span class=\"spinner\" style=\"display:inline-block;vertical-align:middle\"></span> Searching…</p>";
    if (f.error) h += "<p class=\"small red-text\">" + esc(f.error) + "</p>";
    if (f.results) h += f.results.length ? "<div class=\"bed-list\">" + f.results.map((v, i) =>
      "<div class=\"bed\"><div><b>" + esc(v.name) + "</b><div class=\"small\">" + ["gender", "age", "accent"].filter((k) => v[k]).map((k) => "<span class=\"chip\">" + esc(String(v[k]).replace(/_/g, " ")) + "</span>").join(" ") +
      (v.speaks && v.speaks.length ? " <span class=\"muted\">speaks " + esc(v.speaks.slice(0, 6).join(", ")) + "</span>" : "") + "</div><div class=\"muted small\">" + esc(v.description || "") + "</div></div>" +
      (v.preview_url ? "<audio controls preload=\"none\" src=\"" + esc(safeUrl(v.preview_url)) + "\"></audio>" : "") +
      "<div class=\"cast-add\"><input type=\"text\" data-cf-role=\"" + i + "\" placeholder=\"role, e.g. OLD_WOMAN\"><input type=\"text\" data-cf-for=\"" + i + "\" placeholder=\"plays, e.g. grandmothers\"><button class=\"btn btn-small\" type=\"button\" data-cf-add=\"" + i + "\">Add to cast</button></div></div>").join("") + "</div>"
      : "<p class=\"muted small\">No voices found: try fewer filters or other words.</p>";
    return h + "</section>";
  }
  function bindCastPanel(el, d) {
    const redraw = () => { const p = $("#cast-panel", el); if (p) { p.outerHTML = castPanelHtml(d); bindCastPanel(el, d); } };
    const g = $("#cf-gender", el), a = $("#cf-age", el), f = state.castFind && state.castFind.ep === d.id ? state.castFind : null;
    if (f && g) { g.value = f.gender || ""; a.value = f.age || ""; }
    $$("[data-speaker]", el).forEach((s) => {
      s.onchange = async () => {
        try { await POST("/api/episode/" + encodeURIComponent(d.id) + "/speaker", { name: s.dataset.speaker, role: s.value }); toast("Voice set for " + s.dataset.speaker + ".", "ok"); refreshEpisode(); }
        catch (e) { toast(e.message); }
      };
    });
    $$("[data-cast-approve]", el).forEach((b) => {
      b.onclick = async () => {
        try { await POST("/api/cast/approve", { role: b.dataset.castApprove, approved: b.dataset.v === "1" }); refreshEpisode(); } catch (e) { toast(e.message); }
      };
    });
    $$("[data-cast-drop]", el).forEach((b) => {
      b.onclick = async () => {
        if (!confirm("Take " + b.dataset.castDrop + " out of this channel's cast? Episodes that use the role fall back to the narrator.")) return;
        try { await POST("/api/cast/drop", { role: b.dataset.castDrop }); refreshEpisode(); } catch (e) { toast(e.message); }
      };
    });
    const go = $("#cf-go", el);
    if (go) go.onclick = async () => {
      const q = { ep: d.id, gender: g.value, age: a.value, words: ($("#cf-words", el).value || "").trim(), lang: $("#cf-lang", el).checked };
      state.castFind = Object.assign({}, q, { loading: true }); redraw();
      try {
        const r = await POST("/api/voices/find", { gender: q.gender, age: q.age, words: q.words, lang: q.lang ? (d.language_code || "") : "" });
        state.castFind = Object.assign({}, q, { results: r.voices || [] });
      } catch (e) { state.castFind = Object.assign({}, q, { error: e.message }); }
      redraw();
    };
    $$("[data-cf-add]", el).forEach((b) => {
      b.onclick = async () => {
        const i = b.dataset.cfAdd, v = state.castFind.results[+i];
        const role = ($("[data-cf-role=\"" + i + "\"]", el).value || "").trim();
        if (!role) { toast("Give the role a name first, e.g. OLD_WOMAN."); return; }
        b.disabled = true;
        try { await POST("/api/cast", { role, voice_id: v.id, for: ($("[data-cf-for=\"" + i + "\"]", el).value || "").trim() }); toast(role.toUpperCase() + " added to the cast.", "ok"); refreshEpisode(); }
        catch (e) { toast(e.message); b.disabled = false; }
      };
    });
  }
  const PRODUCE_PROMPT = "Script is approved. Produce the video: PRODUCTION.md steps 6–13 (voice with the episode's voice setting, closing question, music download, sound effects, build script, build, check, snapshots, render). Estimate the ElevenLabs credits for the voice and sound effects and ask me to confirm before spending them.";
  function nextStepHtml(d) {
    if (d.has_build) return "";
    const approved = d.status && d.status.script_review && d.status.script_review.state === "approved";
    if (!approved) return "<section class=\"panel\"><h2>Not ready to build</h2><p class=\"muted small\">The video steps start after you approve the script on the <a href=\"" + epLink(d.id, "review") + "\">Review</a> tab.</p></section>";
    return "<section class=\"panel next-step\"><h2>Next: produce the video</h2><p class=\"small\">The script is approved. Claude now records the voice, picks music and sound effects, writes this episode's build script, builds and renders. " +
      "It will ask you to confirm before spending ElevenLabs credits" + (d.vo_chars ? " (voice ≈ " + d.vo_chars.toLocaleString() + " credits)" : "") + ".</p>" +
      "<div class=\"btn-row\"><button class=\"btn btn-gold\" type=\"button\" id=\"produce-video\">Produce the video</button></div></section>";
  }
  function audioPanelHtml(d, compact) {
    const a = d.audio || {};
    if (!a.vo && !compact) return "<section class=\"panel\"><h2>🎧 Voiceover</h2><p class=\"muted small\">Not recorded yet. It is made after you approve the storyboard (or with Record voice below).</p></section>";
    if (!a.vo) return "";
    const row = (label, url, note) => url ? "<div class=\"audio-row\"><div class=\"audio-label\"><b>" + esc(label) + "</b>" + (note ? " <span class=\"muted small\">" + esc(note) + "</span>" : "") + "</div><audio controls preload=\"none\" src=\"" + esc(url) + "\"></audio></div>" : "";
    return "<section class=\"panel audio-panel\"><h2>🎧 Listen</h2>" +
      row("Voiceover", a.vo, a.vo_at ? "recorded " + fmtDate(a.vo_at) : "") +
      (compact ? "" : row("Background (music + scene sounds)", a.mix, "the bed under the voice") + row("Music", a.music, "") + row("End credit", a.endcredit, "follow line, added at the end")) +
      "</section>" + (compact ? "" : musicPickHtml(d));
  }
  // Background music: listen to each bed, choose one for this episode. The video must be built again to carry it.
  function musicPickHtml(d) {
    const a = d.audio || {}, beds = a.beds || [];
    if (beds.length < 2) return "";
    const posted = !!(d.status || {}).posted_at;
    return "<section class=\"panel\"><h2>Background music</h2><p class=\"muted small\" style=\"margin-top:0\">Listen and choose the one that suits this story. " +
      (posted ? "This episode is posted, so its music is fixed." : "After choosing, press Build again so the video carries it.") + "</p><div class=\"bed-list\">" +
      beds.map((b) => {
        const on = !!a.bed && a.bed === b.track;
        return "<div class=\"bed" + (on ? " on" : "") + "\"><div class=\"bed-head\"><div><b>" + esc(b.name.replace(/-/g, " ")) + "</b>" + (on ? " <span class=\"chip green\">In use</span>" : "") +
          "<div class=\"muted small\">" + esc(b.mood || "") + "</div></div>" +
          (on || posted ? "" : "<button class=\"btn btn-small\" type=\"button\" data-bed=\"" + esc(b.name) + "\">Use this</button>") + "</div>" +
          "<audio controls preload=\"none\" src=\"" + esc(b.url) + "\"></audio><div class=\"muted small\">" + esc(b.credit || "") + "</div></div>";
      }).join("") + "</div></section>";
  }
  function bindMusicPick(el, d) {
    $$("[data-bed]", el).forEach((b) => {
      b.onclick = async () => {
        b.disabled = true;
        try { await POST("/api/episode/" + encodeURIComponent(d.id) + "/music", { name: b.dataset.bed }); toast("Music chosen. Build again to hear it in the video.", "ok"); refreshEpisode(); }
        catch (e) { toast(e.message); b.disabled = false; }
      };
    });
  }
  function puranaVoiceHtml(d, running) {
    const st = d.status || {};
    const ok = st.script_review && st.script_review.state === "approved";
    const has = !!d.voiced_with || d.stage_index >= STAGES.indexOf("video");
    let h = "<section class=\"panel gate\"><h2>1 · Record the voice</h2>";
    if (!ok) h += "<p class=\"muted\">Approve the storyboard first.</p>";
    else if (!d.clips_done) h += "<p class=\"muted\">Make the motion clips first (Clips tab), so the voice and video stay in step.</p>";
    else h += "<p>" + (has ? "Voice recorded. Re-record only if the script changed." : "Ready to record.") + " About <b>" + d.costs.voice_eleven.toLocaleString() + "</b> ElevenLabs credits.</p>" +
      "<div class=\"btn-row\"><span id=\"rv-wrap\"><button class=\"btn " + (has ? "" : "btn-gold") + "\" type=\"button\" id=\"record-voice\"" + (running ? " disabled" : "") + ">" + (has ? "Re-record voice" : "Record voice") + "</button></span></div>";
    return h + "<p class=\"small muted\">2 · Then Build → Snapshots → Render below. Review the video, then Publish.</p></section>";
  }
  function tabBuild(el, d) {
    const running = state.episodeJobs.find((j) => (state.jobCache[j.job_id] || j).state === "running");
    const notReady = !d.has_build && !d.purana;
    let html = (d.purana ? audioPanelHtml(d, false) + puranaVoiceHtml(d, running) : nextStepHtml(d)) + voicePanelHtml(d) + castPanelHtml(d) + "<section class=\"panel\"><h2>Run a step</h2><p class=\"muted small\">These run locally, with no paid APIs. One job at a time per episode." +
      (running ? " <b>A " + esc(JOB_LABEL[running.action] || running.action) + " job is running.</b>" : "") +
      (notReady ? " <b>These unlock once Claude has written this episode's build script.</b>" : "") + "</p><div class=\"job-actions\">" +
      BUILD_ACTIONS.map(([a, label, help]) => "<div class=\"panel job-action\" style=\"margin:0\"><strong>" + label + "</strong><p>" + esc(help) + "</p>" +
        (a === "snapshot" ? "<div class=\"inline-input\"><input type=\"text\" id=\"snap-at\" value=\"3,15,30,45,60,75,90\" aria-label=\"Seconds to snapshot\"></div>" : "") +
        "<span><button class=\"btn " + (a === "render" ? "btn-gold" : "") + "\" type=\"button\" data-run=\"" + a + "\"" + (running || notReady ? " disabled" : "") + ">" + label + "</button></span></div>").join("") +
      "</div></section>";
    const last = latestJob(null);
    html += "<section class=\"panel\"><h2>Latest job</h2>" + (last ? jobBox(last) : "<p class=\"muted\">No jobs for this episode yet.</p>") + "</section>";
    const lastSnap = latestJob("snapshot");
    if (lastSnap && last && lastSnap.job_id !== last.job_id && (lastSnap.outputs || []).length) {
      html += "<section class=\"panel\"><h2>Last snapshots</h2>" + jobBox(lastSnap) + "</section>";
    }
    el.innerHTML = html;
    bindMusicPick(el, d);
    bindVoicePanel(el, d);
    bindCastPanel(el, d);
    const rv = $("#record-voice", el);
    if (rv) rv.onclick = (ev) => confirmInline(ev.currentTarget, "Spend about " + d.costs.voice_eleven.toLocaleString() + " ElevenLabs credits to record the voice?", () => startJob("voice", d.id, { confirm: true }, rv), { yes: "Record", calm: true });
    const pv = $("#produce-video", el);
    if (pv) pv.onclick = () => sendChat(d.id, PRODUCE_PROMPT, { open: true });
    $$("[data-run]", el).forEach((b) => {
      b.onclick = (ev) => {
        const a = b.dataset.run;
        const extra = a === "snapshot" ? { at: ($("#snap-at").value || "").replace(/\s+/g, "") } : null;
        if (a === "render") confirmInline(ev.currentTarget, "Render takes several minutes and resets the video review. Start?", () => startJob(a, d.id, extra, b), { yes: "Render", calm: true });
        else startJob(a, d.id, extra, b);
      };
    });
    // load log tails for shown finished jobs
    $$("[data-job-log]", el).forEach((pre) => {
      const id = pre.dataset.jobLog;
      if (!(state.jobCache[id] && state.jobCache[id].log_tail != null)) fetchJob(id);
    });
  }
  async function startJob(action, episode, extra, btn) {
    if (btn) btn.disabled = true;
    try {
      const body = Object.assign({ action }, episode ? { episode } : {}, extra || {});
      const r = await POST("/api/jobs", body);
      const job = { job_id: r.job_id, action, episode, state: "running", started: isoLocal(new Date()), outputs: [] };
      state.jobCache[r.job_id] = job;
      state.episodeJobs.unshift(job);
      toast((JOB_LABEL[action] || action) + " started.", "ok");
      watchJob(r.job_id);
      drawTab();
    } catch (e) {
      toast(e.status === 409 ? "Another job is already running for this episode. Wait for it to finish." : e.message);
      if (btn) btn.disabled = false;
    }
  }
  async function fetchJob(id) {
    try {
      const j = await GET("/api/jobs/" + encodeURIComponent(id));
      state.jobCache[id] = j;
      const k = state.episodeJobs.findIndex((x) => x.job_id === id);
      if (k >= 0) state.episodeJobs[k] = Object.assign({}, state.episodeJobs[k], j);
      updateJobDom(j);
      return j;
    } catch (e) { return null; }
  }
  function updateJobDom(j) {
    $$("[data-job-log=\"" + CSS.escape(j.job_id) + "\"]").forEach((pre) => {
      const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 30;
      pre.textContent = j.log_tail || (j.state === "running" ? "Starting…" : "(no output)");
      if (atBottom || j.state === "running") pre.scrollTop = pre.scrollHeight;
    });
  }
  function watchJob(id, onEnd) {
    if (state.jobPollers[id]) return;
    const tick = async () => {
      const j = await fetchJob(id);
      if (j && j.state !== "running") {
        clearInterval(state.jobPollers[id]); delete state.jobPollers[id];
        if (onEnd) onEnd(j);
        if (j.state === "failed") toast((JOB_LABEL[j.action] || j.action) + " failed. The log shows why.");
        else toast((JOB_LABEL[j.action] || j.action) + " finished.", "ok");
        if (state.route.view === "episode" && j.episode === state.route.id) {
          if (["build", "post", "story", "clips"].includes(state.route.tab) && !unsavedTexts()) drawTab();
          afterJobRefresh();
        } else if (state.route.view === "jobs") renderJobs();
      }
    };
    state.jobPollers[id] = setInterval(tick, 2000);
    tick();
  }
  async function afterJobRefresh() {
    try { await loadEpisodes(); } catch (e) { /* ignore */ }
    refreshEpisode();
  }

  // ---------- tracking page ----------
  function bindSync() {
    const b = $("#pull-stats"), lab = $("#sync-state");
    if (!b) return;
    const last = state.episodes.length ? null : null;
    GET("/api/metrics/last").then((r) => { if (lab && r && r.at) lab.textContent = "Last synced " + ago(r.at); }).catch(() => {});
    const running = Object.values(state.jobCache).find((j) => j && j.action === "metrics" && j.state === "running");
    const busy = (on) => { b.disabled = on; b.innerHTML = on ? "<span class=\"spinner\" style=\"display:inline-block;vertical-align:middle\"></span> Syncing…" : "Sync stats now"; };
    const follow = (id) => { busy(true); watchJob(id, (j) => { busy(false); if (j.state === "done") { toast("Stats synced.", "ok"); if (state.route.view === "tracking") renderTracking(); } }); };
    if (running) follow(running.job_id);
    b.onclick = async () => {
      busy(true);
      try {
        const r = await POST("/api/jobs", { action: "metrics" });
        state.jobCache[r.job_id] = { job_id: r.job_id, action: "metrics", state: "running" };
        follow(r.job_id);
      } catch (e) { busy(false); toast(e.status === 409 ? "A sync is already running." : e.message); }
    };
  }
  // Comment replies (owner, 8 Dec 2026): keyword comments get a public reply and the resource by private message.
  // Server: comments_* in server.py; worker: tools/ig_comments.py.
  function channelKeywordsHtml(c) {
    const rules = state.kwDraft || (c.config.keywords || []);
    const counts = c.config.keyword_counts || {};
    return "<details class=\"kw-channel\"" + (state.kwOpen || state.kwDraft ? " open" : "") + " id=\"kw-channel\"><summary><b>Channel keywords</b> <span class=\"muted small\">(" + rules.length +
        ", work on every reel of the last " + esc(c.config.days) + " days; a reel's own keyword comes first)</span></summary>" +
      (rules.length ? "" : "<p class=\"muted small\">None yet. Add one for something you offer all the time, for example a budget sheet.</p>") +
      rules.map((r, i) => { const n = counts[(r.keyword || "").toLowerCase()] || {};
        return "<div class=\"kw-card\" data-kw-i=\"" + i + "\">" + (r.keyword && n.matched ? "<p class=\"muted small\">" + n.matched + " comments · " + n.replied + " replied · " + n.messaged + " messaged</p>" : "") +
          ruleFieldsHtml(r, { channel: true, del: true }) + "</div>"; }).join("") +
      "<div class=\"btn-row\"><button class=\"btn btn-small\" type=\"button\" id=\"kw-add\">Add a keyword</button>" +
        "<button class=\"btn btn-small btn-gold\" type=\"button\" id=\"kw-save\">Save channel keywords</button>" +
        (state.kwDraft ? "<span class=\"small\">Not saved yet.</span>" : "") + "</div></details>";
  }
  function bindChannelKeywords(c) {
    const wrap = $("#kw-channel");
    if (!wrap) return;
    wrap.ontoggle = () => { state.kwOpen = wrap.open; };
    bindRuleCounters(wrap);
    const current = () => $$(".kw-card", wrap).map(readRule);
    $("#kw-add").onclick = () => { state.kwDraft = current().concat([{ keyword: "", public_replies: [], resource_message: "", resource_link: "", enabled: true }]); drawComments(); };
    $$("[data-kw-del]", wrap).forEach((b) => { b.onclick = () => {
      const i = parseInt(b.closest(".kw-card").dataset.kwI, 10);
      state.kwDraft = current().filter((_, k) => k !== i); drawComments(); }; });
    $("#kw-save").onclick = async (ev) => {
      ev.target.disabled = true;
      try { await POST("/api/comments", { keywords: current() }); state.kwDraft = null; toast("Channel keywords saved.", "ok"); drawComments(); }
      catch (e) { toast(e.message); ev.target.disabled = false; }
    };
  }
  async function drawComments() {
    const box = $("#comments-panel");
    if (!box) return;
    let c;
    try { c = await GET("/api/comments"); } catch (e) { return; }
    if (!$("#comments-panel")) return;
    const cfg = c.config || {};
    const on = !!cfg.enabled;
    const fmt = (iso) => iso ? fmtDate(iso) : "never";
    box.innerHTML = "<section class=\"panel\"><div class=\"box-head\"><h2>💬 Comment replies</h2>" +
        "<label class=\"sched-check\"><input type=\"checkbox\" id=\"cm-on\"" + (on ? " checked" : "") + "> " + (on ? "On" : "Off") + "</label></div>" +
      "<p class=\"small\">When someone comments a reel's keyword (from its <code>auto-reply.json</code>), the account replies under the comment and sends them the resource as a private message. " +
        "One reply per person per reel; checked every " + esc(cfg.every_minutes) + " minutes for reels posted in the last " + esc(cfg.days) + " days. Nothing is hidden or deleted.</p>" +
      "<div class=\"sched-grid\"><label class=\"sched-check\"><input type=\"checkbox\" id=\"cm-pub\"" + (cfg.public_reply ? " checked" : "") + "> Reply under the comment</label>" +
        "<label class=\"sched-check\"><input type=\"checkbox\" id=\"cm-dm\"" + (cfg.dm ? " checked" : "") + "> Send the resource by message</label>" +
        "<label>Watch reels for<input type=\"number\" min=\"1\" max=\"60\" id=\"cm-days\" value=\"" + esc(cfg.days) + "\"> days</label></div>" +
      (c.dm_error ? "<p class=\"small\">⚠️ Instagram refused the private messages, so only public replies went out; the messages are tried again each day (within 7 days of each comment). Instagram said: <i>" + esc(c.dm_error) +
          "</i>. Messaging needs the messaging permission on the token and Meta's approval: see <b>Instagram token</b> on the home page.</p>"
        : c.dm_works_since ? "<p class=\"small muted\">Private messages work (since " + esc(c.dm_works_since) + ").</p>" : "") +
      channelKeywordsHtml(c) +
      (c.reels.length ? "<h3 style=\"margin-top:16px\">Per reel</h3><div class=\"table-wrap\"><table><thead><tr><th>Reel</th><th>Keyword</th><th class=\"num\">Comments</th><th class=\"num\">Replied</th><th class=\"num\">Messaged</th><th>Checked</th></tr></thead><tbody>" +
        c.reels.map((r) => "<tr><td><a href=\"" + epLink(r.id) + "\">" + esc(r.title) + "</a>" + (r.posted_at ? "" : " <span class=\"muted small\">not posted</span>") + (r.has_resource ? "" : " <span class=\"muted small\">no resource text</span>") + "</td>" +
          "<td class=\"mono\">" + esc(r.keyword) + "</td><td class=\"num\">" + esc(r.counts.matched || 0) + "</td><td class=\"num\">" + esc(r.counts.replied || 0) + "</td><td class=\"num\">" + esc(r.counts.messaged || 0) + "</td>" +
          "<td class=\"small muted\">" + esc(r.checked_at ? fmt(r.checked_at) : "–") + "</td></tr>").join("") + "</tbody></table></div>"
        : "<p class=\"muted small\">No reel has a keyword yet. Claude writes <code>auto-reply.json</code> for keyword reels when this channel's CHANNEL.md has comment replies on.</p>") +
      "<div class=\"btn-row\"><button class=\"btn btn-small btn-gold\" type=\"button\" id=\"cm-save\">Save</button>" +
        "<button class=\"btn btn-small\" type=\"button\" id=\"cm-check\"" + (on ? "" : " disabled") + ">Check now</button>" +
        "<button class=\"btn btn-small btn-ghost\" type=\"button\" id=\"cm-dry\">Test (sends nothing)</button>" +
        "<span class=\"muted small\">Last check: " + esc(fmt(c.last_run)) + "</span></div><pre class=\"auto-log\" id=\"cm-out\" hidden></pre></section>";
    bindChannelKeywords(c);
    const save = async (extra) => POST("/api/comments", Object.assign({ public_reply: $("#cm-pub").checked, dm: $("#cm-dm").checked, days: parseInt($("#cm-days").value, 10) || 14 }, extra || {}));
    $("#cm-save").onclick = async () => { try { await save(); toast("Comment replies saved.", "ok"); drawComments(); } catch (e) { toast(e.message); } };
    $("#cm-on").onchange = (ev) => {
      const want = ev.target.checked;
      ev.target.checked = !want;
      confirmInline(ev.currentTarget, want ? "Switch on comment replies? The account will reply to keyword comments and message those people by itself."
        : "Switch off comment replies?", async () => { try { await save({ enabled: want }); toast(want ? "Comment replies are on." : "Comment replies are off.", "ok"); drawComments(); } catch (e) { toast(e.message); } },
        { yes: want ? "Switch on" : "Switch off", calm: !want });
    };
    const show = (o) => { const pre = $("#cm-out"); pre.hidden = false; pre.textContent = o.ok ? "Reels checked: " + o.reels + " · keyword comments: " + o.matched + " · replied: " + o.replied + " · messaged: " + o.messaged +
      (o.dry ? " (test: nothing sent)" : "") + ((o.errors || []).length ? "\n" + o.errors.join("\n") : "") + (o.dm_blocked ? "\nMessages refused: " + o.dm_blocked : "") : "Failed: " + (o.error || "unknown"); };
    $("#cm-dry").onclick = async (ev) => { ev.target.disabled = true; try { show(await POST("/api/comments/check", { dry: true })); } catch (e) { toast(e.message); } ev.target.disabled = false; };
    $("#cm-check").onclick = async (ev) => { ev.target.disabled = true; try { show(await POST("/api/comments/check", {})); drawComments(); } catch (e) { toast(e.message); ev.target.disabled = false; } };
  }
  async function renderTracking() {
    if (!state.episodes.length) await loadEpisodes();
    const posted = state.episodes.filter((e) => e.stage === "posted" || e.archived);
    let html = "<div class=\"page-head\"><h1>Tracking</h1><div class=\"btn-row\"><span id=\"sync-state\" class=\"muted small\"></span><button class=\"btn btn-gold\" type=\"button\" id=\"pull-stats\">Sync stats now</button></div></div>" +
      "<p class=\"muted small\">Views, reach, shares, saves and watch time for every posted reel, straight from the Instagram API (free). Syncs by itself every 6 hours; press <b>Sync stats now</b> for the latest numbers.</p><div id=\"comments-panel\"></div>";
    setTimeout(bindSync, 0);
    setTimeout(drawComments, 0);
    if (!posted.length) { setMain(html + "<div class=\"empty\">Nothing posted yet. Mark a reel as posted on its Post tab.</div>"); return; }
    setMain(html + "<div class=\"loading\">Loading numbers…</div>");
    const details = await Promise.all(posted.map((e) => GET("/api/episode/" + encodeURIComponent(e.id)).catch(() => null)));
    if (state.route.view !== "tracking") return;
    setTimeout(bindSync, 0);
    setTimeout(drawComments, 0);
    const rows = details.filter((d) => d && d.status && d.status.posted_at).map((d) => {
      const st = d.status || {};
      const m = (st.metrics || []).slice().sort((a, b) => String(b.at).localeCompare(String(a.at)))[0] || null;
      return { d, st, m };
    }).sort((a, b) => String(b.st.posted_at).localeCompare(String(a.st.posted_at)));
    const due = rows.filter((r) => (r.d.metrics_due || []).length);
    if (due.length) {
      html += "<section class=\"needs-strip\"><h2>Numbers due</h2><div class=\"needs-list\">" + due.map((r) =>
        "<a class=\"need-item\" href=\"" + epLink(r.d.id, "tracking") + "\"><div style=\"min-width:0\"><strong>Add " + esc(r.d.metrics_due.join(", ")) + " numbers</strong><span>" + esc(r.d.title) + "</span></div></a>").join("") +
        "</div></section>";
    }
    const cols = ["views", "reach", "shares", "saves", "follows"];
    html += "<div class=\"table-wrap\"><table><thead><tr><th>Reel</th><th>Posted</th><th>Latest</th>" + cols.map((c) => "<th class=\"num\">" + c + "</th>").join("") + "</tr></thead><tbody>" +
      rows.map((r) => "<tr><td><a href=\"" + epLink(r.d.id, "tracking") + "\">" + esc(r.d.title) + "</a><div class=\"muted small mono\">" + esc(r.d.id) + "</div></td>" +
        "<td class=\"small\">" + esc(fmtDate(r.st.posted_at, false)) + (r.st.ig_url ? "<br><a href=\"" + esc(safeUrl(r.st.ig_url)) + "\" target=\"_blank\" rel=\"noopener noreferrer\">Instagram ↗</a>" : "") + "</td>" +
        "<td>" + (r.m ? "<span class=\"chip\">" + esc(r.m.label) + "</span>" : "<span class=\"muted small\">none</span>") + "</td>" +
        cols.map((c) => "<td class=\"num\">" + (r.m ? num(r.m[c]) : "–") + "</td>").join("") + "</tr>").join("") +
      "</tbody></table></div>";
    html += "<div class=\"charts\">" + barChart("Follows per reel (latest snapshot)", rows, "follows") + barChart("Shares per reel (latest snapshot)", rows, "shares") + "</div>";
    setMain(html);
  }
  function barChart(title, rows, key) {
    const data = rows.slice().reverse().map((r) => ({ label: r.d.id.slice(0, 4), title: r.d.title, v: r.m ? Number(r.m[key] || 0) : 0 }));
    const W = 480, H = 200, padL = 36, padB = 26, padT = 18;
    const max = Math.max(1, ...data.map((x) => x.v));
    const bw = Math.min(46, (W - padL - 10) / Math.max(1, data.length) - 10);
    const step = (W - padL - 10) / Math.max(1, data.length);
    let bars = "";
    data.forEach((x, k) => {
      const h = (H - padB - padT) * (x.v / max);
      const xPos = padL + k * step + (step - bw) / 2;
      const y = H - padB - h;
      bars += "<g><title>" + esc(x.title) + ": " + x.v + "</title><rect x=\"" + xPos.toFixed(1) + "\" y=\"" + y.toFixed(1) + "\" width=\"" + bw.toFixed(1) + "\" height=\"" + Math.max(h, 1).toFixed(1) + "\" rx=\"3\" fill=\"#f2b53a\"/>" +
        "<text x=\"" + (xPos + bw / 2).toFixed(1) + "\" y=\"" + (y - 5).toFixed(1) + "\" text-anchor=\"middle\" font-size=\"11\" fill=\"#eef1f6\" font-family=\"ui-monospace,Menlo,monospace\">" + x.v + "</text>" +
        "<text x=\"" + (xPos + bw / 2).toFixed(1) + "\" y=\"" + (H - 8) + "\" text-anchor=\"middle\" font-size=\"11\" fill=\"#8b97ad\" font-family=\"ui-monospace,Menlo,monospace\">" + esc(x.label) + "</text></g>";
    });
    const axis = "<line x1=\"" + padL + "\" y1=\"" + (H - padB) + "\" x2=\"" + (W - 6) + "\" y2=\"" + (H - padB) + "\" stroke=\"#22314f\"/>" +
      "<text x=\"" + (padL - 6) + "\" y=\"" + (padT + 4) + "\" text-anchor=\"end\" font-size=\"10\" fill=\"#8b97ad\">" + max + "</text>" +
      "<text x=\"" + (padL - 6) + "\" y=\"" + (H - padB) + "\" text-anchor=\"end\" font-size=\"10\" fill=\"#8b97ad\">0</text>";
    return "<section class=\"panel chart\"><h3>" + esc(title) + "</h3><svg viewBox=\"0 0 " + W + " " + H + "\" role=\"img\" aria-label=\"" + esc(title) + "\">" + axis + bars + "</svg></section>";
  }

  // ---------- jobs page ----------
  async function renderJobs() {
    const open = new Set($$("#main details.job[open]").map((x) => x.dataset.id));
    const jobs = await GET("/api/jobs");
    if (state.route.view !== "jobs") return;
    let html = "<div class=\"page-head\"><h1>Jobs</h1><div class=\"btn-row\"><span id=\"stop-all-wrap\"><button class=\"btn btn-small btn-ghost\" id=\"stop-all\" type=\"button\">Stop everything</button></span>" +
      "<button class=\"btn btn-small\" id=\"jobs-refresh\" type=\"button\">Refresh</button></div></div>";
    setTimeout(() => { const sa = $("#stop-all"); if (sa) sa.onclick = (ev) => confirmInline(ev.currentTarget, "Stop every job and every Claude chat of this channel now? Automated episodes that were working pause until you press Resume.", async () => {
      try { const r = await POST("/api/stop-all", {}); toast("Stopped " + r.jobs.length + " job(s) and " + r.chats.length + " chat(s).", "ok"); setTimeout(renderJobs, 1500); }
      catch (e) { toast(e.message); }
    }, { yes: "Stop everything" }); }, 0);
    if (!jobs || !jobs.length) { setMain(html + "<div class=\"empty\">No jobs yet.</div>"); $("#jobs-refresh").onclick = renderJobs; return; }
    html += "<div class=\"jobs\">" + jobs.map((j) => "<details class=\"job\" data-id=\"" + esc(j.job_id) + "\"" + (open.has(j.job_id) ? " open" : "") + "><summary>" +
      "<span class=\"job-name\">" + esc(JOB_LABEL[j.action] || j.action) + "</span>" + jobChip(j.state) +
      (j.episode ? "<a class=\"chip\" href=\"" + epLink(j.episode, "build") + "\">" + esc(j.episode) + "</a>" : "<span class=\"chip\">global</span>") +
      "<span class=\"muted small\">" + esc(fmtDate(j.started)) + (j.ended ? " · took " + esc(duration(j.started, j.ended)) : "") + "</span></summary>" +
      "<div class=\"job-body\">" + jobBox(Object.assign({}, j, state.jobCache[j.job_id] || {})) + "</div></details>").join("") + "</div>";
    setMain(html);
    $("#jobs-refresh").onclick = renderJobs;
    $$("#main details.job").forEach((det) => {
      const load = () => { if (det.open) fetchJob(det.dataset.id); };
      det.addEventListener("toggle", load);
      load();
    });
    jobs.forEach((j) => { if (j.state === "running") watchJob(j.job_id); });
  }
  function duration(a, b) {
    const s = Math.max(0, (new Date(b) - new Date(a)) / 1000);
    if (isNaN(s)) return "";
    if (s < 60) return Math.round(s) + " s";
    if (s < 3600) return Math.floor(s / 60) + " min " + Math.round(s % 60) + " s";
    return Math.floor(s / 3600) + " h " + Math.round((s % 3600) / 60) + " min";
  }

  // ---------- chat ----------
  const isMobile = () => window.matchMedia("(max-width: 900px)").matches;
  function openChat() {
    if (isMobile()) document.body.classList.add("chat-open-m");
    else { document.body.classList.remove("chat-closed"); lsSet("la-chat-closed", "0"); }
    $("#chat-toggle").setAttribute("aria-expanded", "true");
    scrollChat();
  }
  function closeChat() {
    if (isMobile()) document.body.classList.remove("chat-open-m");
    else { document.body.classList.add("chat-closed"); lsSet("la-chat-closed", "1"); }
    $("#chat-toggle").setAttribute("aria-expanded", "false");
  }
  function toggleChat() {
    const open = isMobile() ? document.body.classList.contains("chat-open-m") : !document.body.classList.contains("chat-closed");
    if (open) closeChat(); else openChat();
  }
  function scrollChat() { const log = $("#chat-log"); log.scrollTop = log.scrollHeight; }

  function setChatScope(scope) {
    // save current draft
    const input = $("#chat-input");
    if (state.chatScope) { state.drafts[state.chatScope] = input.value; saveDrafts(); }
    state.chatScope = scope;
    state.chat = { messages: [], running: false };
    state.chatKey = "";
    $("#chat-scope").textContent = scope === "global" ? "global" : scope;
    $("#chat-scope").title = scope === "global" ? "Not tied to an episode" : "This chat is about " + scope;
    input.value = state.drafts[scope] || "";
    input.placeholder = scope === "global" ? "Ask Claude Code about the channel, topics…" : "Ask Claude Code about " + scope + "…";
    drawChat();
    loadChat();
  }
  async function loadChat() {
    const scope = state.chatScope;
    try {
      const c = await GET("/api/chat/" + encodeURIComponent(scope));
      if (scope !== state.chatScope) return;
      const key = JSON.stringify(c);
      const wasRunning = state.chat.running;
      state.chat = { messages: (c && c.messages) || [], running: !!(c && c.running) };
      if (key !== state.chatKey) { state.chatKey = key; drawChat(); }
      if (state.chat.running) scheduleChatPoll();
      else if (wasRunning) {
        // Claude finished: files may have changed
        afterJobRefresh();
      }
    } catch (e) {
      if (scope === state.chatScope) {
        $("#chat-log").innerHTML = "<div class=\"chat-empty\">Couldn't load the chat: " + esc(e.message) + "</div>";
      }
    }
  }
  function scheduleChatPoll() {
    clearTimeout(state.chatTimer);
    state.chatTimer = setTimeout(loadChat, 2000);
  }
  function drawChat() {
    const log = $("#chat-log");
    const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
    const msgs = state.chat.messages;
    const running = state.chat.running;
    // last assistant message index (confirm is only live there, and only if nothing came after)
    const lastIdx = msgs.length - 1;
    if (!msgs.length) {
      log.innerHTML = "<div class=\"chat-empty\">" + (state.chatScope === "global"
        ? "Chat with Claude Code about the channel: topics, ideas, fixes.<br>Open an episode to chat about that episode."
        : "Chat with Claude Code about <b>" + esc(state.chatScope) + "</b>. It knows the episode folder and its stage.") + "</div>";
    } else {
      log.innerHTML = msgs.map((m, k) => {
        const role = m.role === "assistant" || m.role === "error" || m.role === "stopped" ? m.role : "user";
        let body = role === "assistant" ? md(m.text) : esc(m.text);
        if (role === "error") body = "<strong>Claude Code failed.</strong>\n" + esc(m.text);
        if (role === "stopped") body = "⏹ " + esc(m.text);
        let confirm = "";
        if (m.confirm && m.confirm.label) {
          const live = k === lastIdx && !running;
          confirm = "<div class=\"confirm-row\">" + (live
            ? "<button class=\"btn btn-gold btn-small\" type=\"button\" data-confirm=\"" + esc(m.confirm.label) + "\">Confirm: " + esc(m.confirm.label) + "</button>"
            : "<span class=\"chip\">Asked to confirm: " + esc(m.confirm.label) + "</span>") + "</div>";
        }
        return "<div class=\"msg " + role + "\">" + body + confirm + (m.at ? "<time>" + esc(fmtDate(m.at)) + "</time>" : "") + "</div>";
      }).join("");
    }
    $("#chat-running").hidden = !running;
    $("#fab-dot").hidden = !running;
    $("#chat-send").disabled = running;
    $("#chat-send").textContent = running ? "Wait…" : "Send";
    const cs = $("#chat-stop");
    if (cs) cs.onclick = (ev) => confirmInline(ev.currentTarget, "Stop Claude now? What it already wrote or made stays.", async () => {
      try { await POST("/api/chat/" + encodeURIComponent(state.chatScope) + "/stop", {}); toast("Stopped.", "ok"); }
      catch (e) { toast(e.message); }
    }, { yes: "Stop" });
    $$("[data-confirm]", log).forEach((b) => {
      b.onclick = () => { b.disabled = true; sendChat(state.chatScope, "CONFIRMED: " + b.dataset.confirm); };
    });
    if (nearBottom || running) scrollChat();
  }
  // Returns true if sent.
  async function sendChat(scope, message, opts) {
    opts = opts || {};
    message = String(message || "").trim();
    if (!message) return false;
    if (opts.open) openChat();
    try {
      await POST("/api/chat", { scope, message });
    } catch (e) {
      if (!opts.quiet) toast(e.status === 409 ? "Claude is still working on the last message. Wait for it to finish." : e.message);
      if (scope === state.chatScope) drawChat();
      return false;
    }
    if (scope === state.chatScope) {
      state.chat.messages.push({ role: "user", text: message, at: isoLocal(new Date()), confirm: null });
      state.chat.running = true;
      state.chatKey = "";
      drawChat();
      scrollChat();
      scheduleChatPoll();
    }
    return true;
  }
  function bindChat() {
    const input = $("#chat-input");
    $("#chat-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const text = input.value;
      if (!text.trim() || state.chat.running) return;
      const scope = state.chatScope;
      const ok = await sendChat(scope, text);
      if (ok) { input.value = ""; state.drafts[scope] = ""; saveDrafts(); autoGrow(); }
    };
    input.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing && !isMobile()) { ev.preventDefault(); $("#chat-form").requestSubmit(); }
    });
    const autoGrow = () => { input.style.height = "auto"; input.style.height = Math.min(200, input.scrollHeight + 2) + "px"; };
    input.addEventListener("input", () => { state.drafts[state.chatScope] = input.value; saveDrafts(); autoGrow(); });
    $("#chat-reset").onclick = (ev) => confirmInline(ev.currentTarget, "Start a new conversation? Claude forgets this one.", async () => {
      try {
        await POST("/api/chat/" + encodeURIComponent(state.chatScope) + "/reset");
        state.chat = { messages: [], running: false }; state.chatKey = "";
        drawChat();
        toast("New conversation started.", "ok");
      } catch (e) { toast(e.status === 409 ? "Can't reset while Claude is working." : e.message); }
    }, { yes: "Reset" });
    $("#chat-toggle").onclick = toggleChat;
    $("#chat-fab").onclick = openChat;
    $("#chat-close").onclick = closeChat;
  }

  // ---------- boot ----------
  function boot() {
    if (lsGet("la-chat-closed") === "1") document.body.classList.add("chat-closed");
    $("#chat-toggle").setAttribute("aria-expanded", document.body.classList.contains("chat-closed") ? "false" : "true");
    bindChat();
    state.chatScope = null;
    window.addEventListener("hashchange", route);
    document.addEventListener("click", (ev) => {
      const es = ev.target.closest && ev.target.closest("[data-ep-stop]");
      if (es) {
        ev.preventDefault();
        confirmInline(es, "Stop Claude and any job on this episode now? What is already made stays.", async () => {
          try { await POST("/api/episode/" + encodeURIComponent(es.dataset.epStop) + "/stop", {}); toast("Stopped.", "ok"); setTimeout(() => route(), 1500); }
          catch (e) { toast(e.message); }
        }, { yes: "Stop" });
        return;
      }
      const b = ev.target.closest && ev.target.closest("[data-job-stop]");
      if (!b) return;
      ev.preventDefault();
      confirmInline(b, "Stop this job? Paid renders it already started are kept and collected next time, not paid again.", async () => {
        try { await POST("/api/jobs/" + encodeURIComponent(b.dataset.jobStop) + "/stop", {}); toast("Stopping…", "ok"); setTimeout(() => route(), 1500); }
        catch (e) { toast(e.message); }
      }, { yes: "Stop" });
    });
    GET("/api/channel").then((c) => {
      if (c.hub && !/^(127\.0\.0\.1|localhost)$/.test(location.hostname)) {      // opened from another device: the home page is on the same address
        try { const u = new URL(c.hub); u.hostname = location.hostname; c.hub = u.origin; } catch (e) {}
      }
      state.channel = c;
      document.title = c.name + " · Reelsmith";
      const b = $("#brand-name"); if (b) b.textContent = c.name;
      const h = $("#brand-handle"); if (h) h.textContent = c.handle || "";
      ["#hub-link", "#hub-link-2"].forEach((q) => { const back = $(q); if (back && c.hub) { back.href = c.hub; back.hidden = false; } });
      document.body.classList.toggle("no-share", !c.share);
      if (c.setup === "draft" && !/^#\/(setup|episode)/.test(location.hash)) location.hash = "#/setup";
    }).catch(() => {});
    loadEpisodes().catch((e) => toast(e.message)).finally(() => {
      const r = parseRoute();
      setChatScope(r.view === "episode" ? r.id : "global");
      route();
    });
    setInterval(pollEpisodes, 10000);
    // light background refresh of chat (other tab or terminal may have changed it)
    setInterval(() => { if (!state.chat.running && !document.hidden) loadChat(); }, 15000);
  }
  boot();
})();
