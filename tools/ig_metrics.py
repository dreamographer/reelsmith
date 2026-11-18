"""Pull reel stats for posted episodes from the Instagram API (Instagram Login) into each status.json.

usage: python tools/ig_metrics.py [--dry] [eNNN-slug ...]

Read-only stats; nothing is ever posted.
Token: IG_TOKEN in .env, loaded here; never printed, never passed as an argument.
Works with a Meta app that has the Instagram use case. One way: the Instagram API with Unified Login: system-user token on graph.facebook.com, account ID from
/me/assigned_instagram_accounts. An Instagram Login token (graph.instagram.com) also works as a fallback.

For each episode with posted_at it finds the matching reel on the account (by ig_url, else by the caption's first
words, else the reel posted closest to posted_at within 3 h), reads its insights and writes a metrics snapshot:
  - "latest" (always replaced) and the age bucket 24h / 72h / 7d if that label is not recorded yet
  - fields: views, reach, likes, comments, shares, saves, follows (null: not given for reels), plus
    avg_watch_s, total_watch_s, interactions, media_id, source "api"
Fills ig_url only when it is empty. With an Instagram Login token it also refreshes the 60-day token once a day. Unified-login tokens are managed in the
App Dashboard (expiry is set by the configuration).
"""
import datetime as dt
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
load_env()
API = "https://graph.facebook.com/v27.0"
IG_ID = "me"
UNIFIED = True
ACCOUNT_ID = os.environ.get("IG_USER_ID", "")   # the channel's Instagram account id, in the channel .env
IST = dt.datetime.now().astimezone().tzinfo   # this computer's time zone
METRICS = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions",
           "ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]
BUCKETS = [("7d", dt.timedelta(days=7)), ("72h", dt.timedelta(hours=72)), ("24h", dt.timedelta(hours=24))]


def get(path, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e).get("error", {})
        except Exception:
            err = {}
        raise RuntimeError(f"HTTP {e.code}: {err.get('message', 'error')} (code {err.get('code')})") from None


def detect():
    """Find the account and API host: unified-login token, then a Business Settings system-user token
    (both graph.facebook.com), then an Instagram Login token (graph.instagram.com)."""
    global API, IG_ID, UNIFIED
    try:
        accts = get("me/assigned_instagram_accounts", fields="id,username").get("data", [])
        if accts:
            IG_ID = accts[0]["id"]
            return accts[0].get("username")
    except RuntimeError:
        pass
    try:
        name = get(ACCOUNT_ID, fields="username").get("username")
        IG_ID = ACCOUNT_ID
        return name
    except RuntimeError as e:
        fb_err = e
    if os.environ.get("IG_TOKEN", "").startswith("EAA"):  # a Facebook/system-user token: graph.instagram.com cannot read it
        raise fb_err
    API, IG_ID, UNIFIED = "https://graph.instagram.com", "me", False
    return get("me", fields="username").get("username")


def all_media():
    out, page = [], get(f"{IG_ID}/media", fields="id,caption,timestamp,permalink,media_product_type", limit=50)
    while True:
        out += page.get("data", [])
        nxt = page.get("paging", {}).get("next")
        if not nxt or len(out) > 500:
            return out
        with urllib.request.urlopen(nxt, timeout=30) as r:
            page = json.load(r)


def insights(media_id):
    vals = {}
    try:
        data = get(f"{media_id}/insights", metric=",".join(METRICS))["data"]
    except RuntimeError:  # one unsupported metric fails the whole call: ask one by one
        data = []
        for m in METRICS:
            try:
                data += get(f"{media_id}/insights", metric=m)["data"]
            except RuntimeError:
                pass
    for row in data:
        v = row.get("values", [{}])[0].get("value") if row.get("values") else row.get("total_value", {}).get("value")
        vals[row["name"]] = v
    return vals


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", s or "")).strip()[:40]


def parse(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00").replace("+0000", "+00:00"))


def match(ep, st, media):
    reels = [m for m in media if m.get("media_product_type") == "REELS"]
    if st.get("ig_url"):
        code = st["ig_url"].rstrip("/").split("/")[-1]
        for m in reels:
            if code and code in (m.get("permalink") or ""):
                return m
    cap = ROOT / ep / "caption.txt"
    if cap.exists():
        key = norm(cap.read_text().splitlines()[0])
        for m in reels:
            if key and norm((m.get("caption") or "").splitlines()[0] if m.get("caption") else "") == key:
                return m
    posted = dt.datetime.fromisoformat(st["posted_at"])
    near = sorted(reels, key=lambda m: abs(parse(m["timestamp"]) - posted))
    if near and abs(parse(near[0]["timestamp"]) - posted) <= dt.timedelta(hours=3):
        return near[0]
    return None


def refresh_token():
    """Long-lived tokens last 60 days; refresh once a day so it never expires. Rewrites only the IG_TOKEN line."""
    stamp = ROOT / "dashboard-data" / "ig_token_refreshed"
    if stamp.exists() and dt.datetime.now().timestamp() - stamp.stat().st_mtime < 86400:
        return
    try:
        new = get("refresh_access_token", grant_type="ig_refresh_token").get("access_token")
    except RuntimeError as e:
        print(f"token refresh skipped: {e}")
        return
    if new and new != os.environ["IG_TOKEN"]:
        env = next((f for f in (ROOT / ".env", ENGINE / ".env") if f.is_file() and "IG_TOKEN=" in f.read_text()), ROOT / ".env")
        lines = env.read_text().splitlines() if env.is_file() else ["IG_TOKEN="]
        lines = [f"IG_TOKEN={new}" if ln.startswith("IG_TOKEN=") else ln for ln in lines]
        env.write_text("\n".join(lines) + "\n")
        os.environ["IG_TOKEN"] = new
    stamp.parent.mkdir(exist_ok=True)
    stamp.touch()
    print("token refreshed (valid 60 days from now)")


def main(args):
    dry = "--dry" in args
    only = [a for a in args if not a.startswith("--")]
    if not os.environ.get("IG_TOKEN"):
        print("IG_TOKEN is not set in .env (add it in the App Dashboard step; never paste it in chat)")
        return 2
    print(f"@{detect()} · {'graph.facebook.com' if UNIFIED else 'graph.instagram.com'}")
    if not dry and not UNIFIED:
        refresh_token()
    media = all_media()
    now = dt.datetime.now(IST)
    for d in sorted(ROOT.glob("e[0-9][0-9][0-9]-*/status.json")):
        ep = d.parent.name
        if only and ep not in only:
            continue
        st = json.loads(d.read_text())
        if not st.get("posted_at"):
            continue
        m = match(ep, st, media)
        if not m:
            print(f"{ep}: no matching reel found")
            continue
        v = insights(m["id"])
        snap = {"at": now.isoformat(timespec="seconds"), "views": v.get("views"), "reach": v.get("reach"),
                "likes": v.get("likes"), "comments": v.get("comments"), "shares": v.get("shares"),
                "saves": v.get("saved"), "follows": None, "interactions": v.get("total_interactions"),
                "avg_watch_s": round(v["ig_reels_avg_watch_time"] / 1000, 1) if v.get("ig_reels_avg_watch_time") else None,
                "total_watch_s": round(v["ig_reels_video_view_total_time"] / 1000) if v.get("ig_reels_video_view_total_time") else None,
                "media_id": m["id"], "source": "api"}
        age = now - dt.datetime.fromisoformat(st["posted_at"])
        have = {x.get("label") for x in st.get("metrics", []) if isinstance(x, dict)}
        due = next((lab for lab, t in BUCKETS if age >= t), None)  # only the bucket the reel is in now
        labels = ["latest"] + ([due] if due and due not in have else [])
        print(f"{ep}: views {snap['views']} · reach {snap['reach']} · shares {snap['shares']} · saves {snap['saves']}"
              f" · avg watch {snap['avg_watch_s']} s → {', '.join(labels)}{' (dry)' if dry else ''}")
        if dry:
            continue
        st["metrics"] = [x for x in st.get("metrics", []) if not (isinstance(x, dict) and x.get("label") in labels)]
        st["metrics"] += [{"label": lab, **snap} for lab in labels]
        if not st.get("ig_url") and m.get("permalink"):
            st["ig_url"] = m["permalink"]
        st.setdefault("history", []).append({"at": snap["at"], "event": "metrics:api", "note": ",".join(labels)})
        tmp = d.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2))
        tmp.replace(d)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except RuntimeError as e:
        if "code 190" in str(e):
            print("Instagram error:", e, flush=True)
            print("Instagram rejected IG_TOKEN in .env (expired, revoked or pasted wrong). Make a new one: Business "
                  "Settings → System users → your system user → Generate token (never expires; instagram_basic, "
                  "instagram_manage_insights, instagram_content_publish, instagram_manage_comments) and replace the "
                  "IG_TOKEN= line: one line, no quotes or spaces.")
            raise SystemExit(3)
        raise
