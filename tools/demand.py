"""Audience-demand check for topics: how many people look this up, and is interest rising? Stdlib only.

Proxy for search demand: Wikipedia daily pageviews (English + Malayalam) over the last 60 days.
Feeds the `demand` part of the Instagram reach score (CLAUDE.md "Topic scoring").

usage:
  python tools/demand.py "Ship of Theseus" "Voynich manuscript"   # print JSON per title
  python tools/demand.py --shortlist                              # annotate topics/shortlist.json items with "demand"
Article per shortlist item: its first wikipedia.org source, else Wikipedia search on the title.
demand score 0-10 = 2*log10(avg daily en views over last 30 days), +1 if the last 30 days are >=1.5x the 30 before,
+0.5 if a Malayalam article exists (capped at 10). 10 views/day ≈ 2, 1k ≈ 6, 100k ≈ 10.
"""
import datetime as dt
import json
import math
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
SHORTLIST = ROOT / "topics" / "shortlist.json"
UA = {"User-Agent": "reelsmith-demand/0.1 (topic research script)"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.loads(r.read())


def api(lang, **p):
    return get(f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(p, format="json", formatversion=2)))


def resolve(title):
    """Canonical English article title (follows redirects), or a search hit."""
    q = api("en", action="query", titles=title, redirects=1, prop="langlinks", lllang="ml")["query"]
    pg = q["pages"][0]
    if pg.get("missing"):
        hits = api("en", action="query", list="search", srsearch=title, srlimit=1)["query"]["search"]
        if not hits:
            return None, None
        return resolve(hits[0]["title"]) if hits[0]["title"] != title else (None, None)
    ml = (pg.get("langlinks") or [{}])[0].get("title")
    return pg["title"], ml


def views(lang, title, days=60):
    end = dt.date.today() - dt.timedelta(days=1)
    start = end - dt.timedelta(days=days - 1)
    t = urllib.parse.quote(title.replace(" ", "_"), safe="")
    try:
        d = get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/{lang}.wikipedia/all-access/user/{t}/daily/{start:%Y%m%d}00/{end:%Y%m%d}00")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return [0] * days
        raise
    by = {i["timestamp"][:8]: i["views"] for i in d["items"]}
    return [by.get((start + dt.timedelta(days=k)).strftime("%Y%m%d"), 0) for k in range(days)]


def demand(title):
    en, ml = resolve(title)
    if not en:
        return {"query": title, "article": None, "score": None, "note": "no Wikipedia article found"}
    v = views("en", en)
    recent, before = sum(v[30:]) / 30, sum(v[:30]) / 30
    trend = round(recent / before, 2) if before else None
    ml_avg = round(sum(views("ml", ml)[30:]) / 30, 1) if ml else None
    score = 2 * math.log10(max(recent, 1)) + (1 if trend and trend >= 1.5 else 0) + (0.5 if ml else 0)
    return {"query": title, "article": en, "en_daily": round(recent), "trend": trend,
            "ml_article": ml, "ml_daily": ml_avg, "score": round(min(10, score), 1)}


def wiki_title(item):
    for s in item.get("sources", []):
        u = s.get("url") or ""
        if "wikipedia.org/wiki/" in u and "en.wikipedia" in u:
            return urllib.parse.unquote(u.split("/wiki/", 1)[1].split("#")[0]).replace("_", " ")
    return item.get("title", "")


def main(argv):
    if argv[:1] == ["--shortlist"]:
        data = json.loads(SHORTLIST.read_text())
        for it in data["items"]:
            try:
                it["demand"] = demand(wiki_title(it))
            except Exception as e:  # one bad lookup must not stop the rest
                it["demand"] = {"query": wiki_title(it), "score": None, "note": f"{type(e).__name__}: {e}"[:200]}
            d = it["demand"]
            print(f"{str(d.get('score')):>5}  {d.get('en_daily', '-'):>7}/day  trend {d.get('trend')}  ml {'yes' if d.get('ml_article') else 'no '}  {it['title'][:60]}")
            time.sleep(0.2)
        SHORTLIST.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        return 0
    if not argv:
        print(__doc__)
        return 2
    print(json.dumps([demand(t) for t in argv], ensure_ascii=False, indent=1))
    return 0


raise SystemExit(main(sys.argv[1:]))
