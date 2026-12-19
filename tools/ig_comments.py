"""Comment replies for keyword reels (owner, 8 Dec 2026): someone comments the episode's keyword under a posted reel,
the account replies under the comment and sends them the resource as a private message.

usage: python reel.py ig_comments [--dry] [--retry-dm] [eNNN-slug ...]

Keywords: the episode's own (auto-reply.json, written by Claude or typed on the Post tab) and the channel's
(settings.json comments.keywords, typed on the Tracking page; they work on every recent reel). On a reel the episode's
keyword comes first; a channel keyword with the same word is not used there.
Reads, per episode posted in the last settings.json comments.days days (default 14) that has any keyword:
  - top-level comments of the reel (Instagram API, instagram_manage_comments)
  - a comment matches when it contains the keyword as a word, any case ("katha", "KATHA!" match; "kathakali" does not)
For each new match, once per person per reel:
  - public reply under the comment (comments.public_reply): one of auto-reply.json public_replies, picked at random but
    never one of the last few used on that reel, starting with @their_name (comments.mention, default on), so no two
    replies read the same: Instagram treats many identical replies as spam
  - private reply: resource_message sent to that person (comments.dm); with a resource_link it goes as a message with
    a tap button (button_title, default "Open link") because a typed link is not tappable in the Requests folder, and
    falls back to text + link when Instagram refuses the button. Instagram allows one private
    reply per comment, within 7 days of it. It needs the messaging permission on the token
    (instagram_manage_messages or instagram_business_manage_messages) and, for people who have no role on the Meta app,
    Advanced Access after Meta's app review. When Instagram refuses it, the reason is recorded, public replies go on,
    and messages are tried again the next day.
Follow-first ("follow us, then tap the button") needs live webhooks and is not done here: everyone who comments the
keyword gets the resource.
Writes <episode>/comments.json (what was handled) and prints a one-line JSON summary last. Never posts reels, never
deletes or hides comments. --dry reads and prints what it would send, sends nothing. --retry-dm tries private messages
even when Instagram refused them earlier today (the dashboard's Check now button; the 5-minute checks wait a day).
Token: IG_TOKEN and IG_USER_ID in the channel .env, loaded here; never printed.
"""
import datetime as dt
import json
import os
import random
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

from _paths import CHANNEL as ROOT, load_env

load_env()
API = "https://graph.facebook.com/v27.0"
IG_ID = os.environ.get("IG_USER_ID", "")
IST = dt.datetime.now().astimezone().tzinfo
MAX_ACTIONS = 25            # per run: Instagram treats bursts of identical replies as spam
DM_WINDOW = dt.timedelta(days=7)
STATE = ROOT / "dashboard-data" / "comments-state.json"


def call(method, path, data=None, base=None, token=None):
    params = {"access_token": token or os.environ["IG_TOKEN"]}
    url = f"{base or API}/{path}"
    body = None
    if method == "GET":
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode({**params, **(data or {})})
    else:
        body = urllib.parse.urlencode({**params, **{k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in (data or {}).items()}}).encode()
    req = urllib.request.Request(url, data=body, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e).get("error", {})
        except Exception:
            err = {}
        raise RuntimeError(f"HTTP {e.code}: {err.get('message', 'error')} (code {err.get('code')})") from None


def settings():
    try:
        s = json.loads((ROOT / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    c = {"enabled": False, "public_reply": True, "mention": True, "dm": True, "days": 14, "keywords": []}
    c.update(s.get("comments") or {})
    return c


def load_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(p, d):
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def parse(ts):
    return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00").replace("+0000", "+00:00"))


def keyword_hit(text, keyword):
    return bool(keyword) and re.search(rf"(?<![^\W_]){re.escape(keyword)}(?![^\W_])", text or "", re.I) is not None


def media_id(ep, st):
    """The reel's id: saved at posting, else found by the metrics sync, else matched by its link."""
    _m = st.get("metrics")
    _mid_from_metrics = next((m.get("media_id") for m in (_m if isinstance(_m, list) else []) if m.get("media_id")), None)
    mid = st.get("ig_media_id") or _mid_from_metrics
    if mid:
        return mid
    code = (st.get("ig_url") or "").rstrip("/").split("/")[-1]
    if not code:
        return None
    page = call("GET", f"{IG_ID}/media", {"fields": "id,permalink", "limit": 50})
    for m in page.get("data", []):
        if code in (m.get("permalink") or ""):
            return m["id"]
    return None


def comments(mid):
    out, page = [], call("GET", f"{mid}/comments", {"fields": "id,text,timestamp,username,from", "limit": 50})
    while True:
        out += page.get("data", [])
        nxt = (page.get("paging") or {}).get("next")
        if not nxt or len(out) >= 500:
            return out
        with urllib.request.urlopen(nxt, timeout=30) as r:
            page = json.load(r)


def page_token():
    """The Facebook Page linked to the Instagram account, and its token (the Messenger-platform way to send)."""
    for p in call("GET", "me/accounts", {"fields": "id,access_token,instagram_business_account"}).get("data", []):
        if (p.get("instagram_business_account") or {}).get("id") == IG_ID:
            return p["id"], p["access_token"]
    return None, None


def send_private(comment_id, message):
    """POST one private reply. Tries the Instagram account's own messages edge, then the linked Page's."""
    msg = {"recipient": {"comment_id": comment_id}, "message": message}
    errors = []
    try:
        return call("POST", f"{IG_ID}/messages", msg)
    except RuntimeError as e:
        errors.append(str(e))
    try:
        pid, ptok = page_token()
        if pid:
            return call("POST", f"{pid}/messages", msg, token=ptok)
        errors.append("no Facebook Page linked to this Instagram account")
    except RuntimeError as e:
        errors.append(str(e))
    raise RuntimeError(" / ".join(errors))


def private_reply(comment_id, rule):
    """The resource as one private reply; returns how it went ("button" or "text"). A link goes on a tap button: in the
    Requests folder (people who do not follow the account) a typed link is plain text. Text + link when Instagram
    refuses the button; when the text is refused too, that error is raised as before."""
    text = (rule.get("resource_message") or "").strip()
    link = (rule.get("resource_link") or "").strip()
    if link and text:
        title = (rule.get("button_title") or "").strip()[:20] or "Open link"
        button = {"attachment": {"type": "template", "payload": {
            "template_type": "button", "text": text[:640],
            "buttons": [{"type": "web_url", "url": link, "title": title}]}}}
        try:
            send_private(comment_id, button)
            return "button"
        except RuntimeError:
            pass                                 # button refused: the text below says whether messages work at all
    send_private(comment_id, {"text": resource_of(rule)[:1000]})
    return "text"


def pick_reply(replies, recent):
    """A public reply not among the last few used on this reel (as many as the list allows)."""
    keep = min(len(replies) - 1, 4)
    fresh = [k for k in range(len(replies)) if k not in (recent[-keep:] if keep > 0 else [])]
    return random.choice(fresh or list(range(len(replies))))


def rules_for(ar, channel_rules):
    """What a reel answers: its own keyword first (auto-reply.json), then the channel keywords (settings.json
    comments.keywords, switched on, not the same word as the reel's own)."""
    out = []
    if ar and ar.get("keyword"):
        out.append({**ar, "source": "episode"})
    own = {r["keyword"].lower() for r in out}
    for r in channel_rules or []:
        if r.get("enabled", True) and r.get("keyword") and r["keyword"].lower() not in own:
            out.append({**r, "source": "channel"})
            own.add(r["keyword"].lower())
    return out


def resource_of(rule):
    return "\n\n".join(x for x in [(rule.get("resource_message") or "").strip(), (rule.get("resource_link") or "").strip()] if x)


def run(args):
    dry = "--dry" in args
    only = [a for a in args if not a.startswith("--")]
    cfg = settings()
    if not os.environ.get("IG_TOKEN") or not IG_ID:
        return {"ok": False, "error": "IG_TOKEN or IG_USER_ID is missing (home page: Instagram token)"}
    state = load_json(STATE, {})
    today = dt.date.today().isoformat()
    retry = "--retry-dm" in args                                                 # Check now: try again after a fix
    dm_ok = cfg.get("dm", True) and (retry or state.get("dm_blocked_day") != today)  # else a refusal is retried daily
    try:
        own = (call("GET", IG_ID, {"fields": "username"}).get("username") or "").lower()
    except RuntimeError as e:
        return {"ok": False, "error": f"Instagram: {e}"}
    now = dt.datetime.now(IST)
    summary = {"ok": True, "dry": dry, "reels": 0, "matched": 0, "replied": 0, "messaged": 0, "errors": [], "dm_blocked": None}
    actions = 0

    def block(e):
        nonlocal dm_ok
        dm_ok = False
        state["dm_blocked_day"], state["dm_error"] = today, str(e)[:400]
        summary["dm_blocked"] = str(e)[:400]

    for ep in sorted(p.name for p in ROOT.iterdir() if re.match(r"^e\d{3}-[a-z0-9-]+$", p.name)):
        if only and ep not in only:
            continue
        d = ROOT / ep
        st = load_json(d / "status.json", {})
        rules = rules_for(load_json(d / "auto-reply.json", None), cfg.get("keywords"))
        if not st.get("posted_at") or not rules:
            continue
        if now - parse(st["posted_at"]) > dt.timedelta(days=float(cfg.get("days", 14))):
            continue
        try:
            mid = media_id(ep, st)
        except RuntimeError as e:
            summary["errors"].append(f"{ep}: {e}")
            continue
        if not mid:
            summary["errors"].append(f"{ep}: reel not found on the account yet")
            continue
        summary["reels"] += 1
        rec = load_json(d / "comments.json", {})
        rec.setdefault("handled", {})
        rec.setdefault("people", [])
        rec.setdefault("turns", {})
        rec.setdefault("recent", {})
        rec["keyword"] = rules[0]["keyword"] if rules[0]["source"] == "episode" else None
        try:
            cs = comments(mid)
        except RuntimeError as e:
            summary["errors"].append(f"{ep}: {e}")
            continue
        for c in sorted(cs, key=lambda c: c.get("timestamp") or ""):
            cid = c["id"]
            who = ((c.get("from") or {}).get("id") or c.get("username") or "").lower()
            if cid in rec["handled"] or (c.get("username") or "").lower() == own:
                continue
            rule = next((r for r in rules if keyword_hit(c.get("text"), r["keyword"])), None)
            if not rule:
                continue
            if who and who in rec["people"]:          # one reply per person per reel
                rec["handled"][cid] = {"at": now.isoformat(timespec="seconds"), "skip": "already answered this person",
                                       "keyword": rule["keyword"]}
                continue
            if actions >= MAX_ACTIONS:
                break
            summary["matched"] += 1
            kw = rule["keyword"]
            h = {"at": now.isoformat(timespec="seconds"), "user": c.get("username"), "keyword": kw, "source": rule["source"]}
            replies = [r for r in rule.get("public_replies") or [] if r.strip()]
            resource = resource_of(rule)
            if cfg.get("public_reply", True) and replies:
                turn = rec["turns"].get(kw.lower(), 0)
                recent = rec["recent"].setdefault(kw.lower(), [])
                pick = pick_reply(replies, recent)
                text = replies[pick]
                if cfg.get("mention", True) and c.get("username") and not text.startswith("@"):
                    text = f"@{c['username']} {text}"
                if dry:
                    print(f"{ep}: would reply to @{c.get('username')} ({kw}): {text}")
                else:
                    try:
                        call("POST", f"{cid}/replies", {"message": text})
                        h["public"] = "sent"
                        rec["turns"][kw.lower()] = turn + 1
                        recent[:] = (recent + [pick])[-10:]
                        summary["replied"] += 1
                    except RuntimeError as e:
                        h["public"] = f"failed: {e}"
                        summary["errors"].append(f"{ep}: reply: {e}")
            if cfg.get("dm", True) and resource:
                if c.get("timestamp") and now - parse(c["timestamp"]) > DM_WINDOW:
                    h["dm"] = "too old for a private reply (7 days)"
                elif not dm_ok:
                    h["dm"] = "waiting: messages are blocked today"
                    h["dm_pending"] = True
                elif dry:
                    how = "with a button" if (rule.get("resource_link") or "").strip() else "as text"
                    print(f"{ep}: would message @{c.get('username')} ({kw}, {how}): {resource[:80]}…")
                else:
                    try:
                        h["dm_as"] = private_reply(cid, rule)
                        h["dm"] = "sent"
                        summary["messaged"] += 1
                    except RuntimeError as e:
                        h["dm"] = f"failed: {e}"
                        h["dm_pending"] = True
                        block(e)
            if not dry:
                rec["handled"][cid] = h
                if who:
                    rec["people"].append(who)
            actions += 1
        # people whose message was blocked earlier get it once messages work again (within 7 days of the comment)
        if dm_ok and not dry:
            by_kw = {r["keyword"].lower(): r for r in rules}
            for cid, h in rec["handled"].items():
                if not h.get("dm_pending") or actions >= MAX_ACTIONS or now - parse(h["at"]) >= DM_WINDOW:
                    continue
                rule = by_kw.get(str(h.get("keyword") or rec.get("keyword") or "").lower())
                resource = resource_of(rule) if rule else ""
                if not resource:
                    h.update(dm="no message for this keyword any more", dm_pending=False)
                    continue
                try:
                    h["dm_as"] = private_reply(cid, rule)
                    h.update(dm="sent", dm_pending=False)
                    summary["messaged"] += 1
                except RuntimeError as e:
                    block(e)
                    break
                actions += 1
        if not dry:
            done = [h for h in rec["handled"].values() if "skip" not in h]
            rec["counts"] = {"matched": len(done), "replied": len([h for h in done if h.get("public") == "sent"]),
                             "messaged": len([h for h in done if h.get("dm") == "sent"])}
            bk = {}
            for h in done:
                k = str(h.get("keyword") or rec.get("keyword") or "?")
                b = bk.setdefault(k, {"matched": 0, "replied": 0, "messaged": 0})
                b["matched"] += 1
                b["replied"] += h.get("public") == "sent"
                b["messaged"] += h.get("dm") == "sent"
            rec["by_keyword"] = bk
            rec["checked_at"] = now.isoformat(timespec="seconds")
            save_json(d / "comments.json", rec)
    if summary["messaged"] and not summary["dm_blocked"]:
        state.pop("dm_error", None)
        state.pop("dm_blocked_day", None)                  # messages work again: the 5-minute checks send them today
        state["dm_works_since"] = state.get("dm_works_since") or today
    state["last_run"] = now.isoformat(timespec="seconds")
    if not dry:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        save_json(STATE, state)
    return summary


if __name__ == "__main__":
    out = run(sys.argv[1:])
    print(json.dumps(out, ensure_ascii=False))
    sys.exit(0 if out.get("ok") else 1)
