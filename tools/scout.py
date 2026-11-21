"""Topic fetcher: gathers fresh topic candidates from THIS channel's own sources. Stdlib only.

usage: python reel.py scout
reads  topics/sources.json   the channel's source list (below). Every channel has its own: a purana channel reads
                             epics and temple lists, a money channel reads finance news and money forums.
writes topics/candidates.json:
  {"generated_at": iso, "note": str or null, "errors": [{"source", "error"}], "counts": {source: n},
   "items": [{"title", "source", "pillar_hint", "url" (or null), "extra" (or null), "traffic" (always null, kept for old readers)}]}

topics/sources.json: {"sources": [ {...}, ... ]}, one object per source. "name" (shown in counts and errors), "pillar"
(the channel's own category for what this source gives) and "n" (how many to keep) are optional on every type.
  {"type": "google_news", "query": "no-cost EMI India", "days": 14}            Google News search; also "hl" (en-IN), "gl" (IN)
  {"type": "reddit", "sub": "personalfinanceindia", "period": "week"}          top posts of a subreddit (day/week/month/year)
  {"type": "rss", "url": "https://example.org/feed.xml"}                       any RSS or Atom feed
  {"type": "google_trends", "geo": "IN"}                                       today's searches in a country or region (IN-KL)
  {"type": "wikipedia_category", "category": "Personal finance", "lang": "en"} article titles in a category, a new slice each day
  {"type": "wikipedia_mostread", "lang": "ml"}                                 most-read articles yesterday
  {"type": "calendar", "days": 21}                                             dated events from topics/calendar.json
  {"type": "builtin", "name": "wiki_purana"}                                   a fetcher written for one niche, see BUILTIN

No sources.json: nothing is fetched, candidates.json is written empty with a note, and Claude researches the topics
itself from CHANNEL.md (docs/TOPICS.md). One source failing never stops the others; failures go in "errors".
Candidates are only raw material: Claude checks, scores and writes topics/shortlist.json per docs/TOPICS.md.

The builtin fetchers below were written for the first channel (purana, itihasa and Kerala temple legends, and before
that Kerala general knowledge); they run only for a channel that lists them.
"""
import datetime as dt
import html
import json
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
OUT = ROOT / "topics" / "candidates.json"
UA = {"User-Agent": "reelsmith-scout/0.3 (topic research script)"}
IST = dt.datetime.now().astimezone().tzinfo   # this computer's time zone
SKIP = re.compile(r"^(Main_Page|Special:|File:|Wikipedia:|Portal:|Help:|Category:|Template:|Talk:|User:|-$|Undefined$)")


def get(url, timeout=30):
    for wait in (0, 5, 15, 40):  # Wikimedia rate-limits bursts (HTTP 429): back off and retry
        if wait:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait == 40:
                raise


def strip(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h or ""))).strip()


def item(title, source, pillar, url=None, extra=None):
    return {"title": title[:300], "source": source, "pillar_hint": pillar, "url": url, "extra": (extra or None) and extra[:400], "traffic": None}


def wiki_dyk(n=80):
    d = json.loads(get("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "parse", "page": "Wikipedia:Recent additions", "prop": "text", "format": "json", "formatversion": 2, "redirects": 1})))
    out = []
    for li in re.findall(r"<li[^>]*>(.*?)</li>", d["parse"]["text"], re.S):
        t = strip(li)
        if not t.startswith("..."):
            continue
        m = re.search(r'<b>\s*<a href="/wiki/([^"#]+)"', li) or re.search(r'<a href="/wiki/([^"#:]+)"', li)
        url = "https://en.wikipedia.org/wiki/" + m.group(1) if m else None
        out.append(item(t, "wiki_dyk", "fact", url))
        if len(out) >= n:
            break
    return out


def wiki_onthisday(days=7):
    out, today = [], dt.datetime.now(IST).date()
    for k in range(days):
        day = today + dt.timedelta(days=k)
        d = json.loads(get(f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/{day.month:02d}/{day.day:02d}"))
        for ev in d.get("selected", []):
            page = (ev.get("pages") or [{}])[0]
            url = (page.get("content_urls") or {}).get("desktop", {}).get("page")
            out.append(item(f"{day:%d %b} {ev.get('year')}: {ev.get('text', '')}", "wiki_onthisday", "today" if k == 0 else "history", url,
                            page.get("extract")))
    return out


def reddit(sub, source, pillar, n, period="week"):
    """Reddit's JSON API blocks scripts (403); its public Atom feed still works."""
    ns = {"a": "http://www.w3.org/2005/Atom"}
    url = f"https://www.reddit.com/r/{sub}/top/.rss?t={period}&limit={n}"
    time.sleep(4)  # Reddit rate-limits back-to-back feed reads (429)
    try:
        raw = get(url)
    except urllib.error.HTTPError as e:
        if e.code != 429:
            raise
        try:
            time.sleep(20)
            raw = get(url)
        except urllib.error.HTTPError as e2:
            if e2.code != 429:
                raise
            time.sleep(45)
            raw = get(url)
    root = ET.fromstring(raw)
    out = []
    for e in root.findall("a:entry", ns):
        title = strip(e.findtext("a:title", "", ns))
        link = (e.find("a:link", ns).get("href") if e.find("a:link", ns) is not None else None)
        out.append(item(title, source, pillar, link, f"r/{sub}"))
    return out[:n]


def trends(geo, source, n=20):
    """Google Trends daily search trends (RSS). Title = the search; extra = traffic + the top news headline behind it."""
    ns = {"ht": "https://trends.google.com/trending/rss"}
    root = ET.fromstring(get(f"https://trends.google.com/trending/rss?geo={geo}"))
    out = []
    for i in root.iter("item"):
        news = i.find("ht:news_item", ns)
        head = strip(news.findtext("ht:news_item_title", "", ns)) if news is not None else ""
        url = news.findtext("ht:news_item_url", None, ns) if news is not None else None
        out.append(item(strip(i.findtext("title")), source, "today", url,
                        f"{i.findtext('ht:approx_traffic', '', ns)} searches · {head}".strip(" ·")))
    return out[:n]


def news_kerala(n=15):
    root = ET.fromstring(get("https://news.google.com/rss/search?q=Kerala+when:7d&hl=en-IN&gl=IN&ceid=IN:en"))
    return [item(strip(i.findtext("title")), "news_kerala", "today", i.findtext("link")) for i in root.iter("item")][:n]


def wiki_paradoxes(n=25):
    """Paradoxes and thought experiments (Ship of Theseus, Fermi paradox, Monty Hall...). A different slice each day."""
    pool = []
    for page in ("List of paradoxes", "List of thought experiments"):
        d = json.loads(get("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "parse", "page": page, "prop": "text", "format": "json", "formatversion": 2, "redirects": 1})))
        for li in re.findall(r"<li[^>]*>(.*?)</li>", d["parse"]["text"], re.S):
            m = re.match(r'\s*<a href="/wiki/([^"#:]+)"', li)  # real entries start with the article link
            if not m:
                continue
            t = strip(li)
            # keep "Name: description" / "Name – description" entries; drop see-also and navbox links
            parts = re.split(r"\s*[:–—]\s+", t, maxsplit=1)
            if len(parts) != 2 or len(parts[1]) < 25 or len(t) > 400 or parts[0].lower().startswith(("list", "lists")):
                continue
            pool.append(item(t, "wiki_paradoxes", "paradox", "https://en.wikipedia.org/wiki/" + m.group(1)))
    if not pool:
        return []
    k = (dt.datetime.now(IST).timetuple().tm_yday * n) % len(pool)
    return (pool[k:] + pool[:k])[:n]


# Famous, family-friendly unsolved mysteries (no true crime). Always in the pool; the categories add obscure ones.
FAMOUS_MYSTERIES = [  # India / Kerala angle only (Kerala-first, 16 Nov 2026)
    "Indus script", "Roopkund Lake", "Kuldhara", "Dwarka", "Kodinhi", "Jatinga", "Lonar Lake", "Bhangarh Fort",
    "Lepakshi", "Kailasa temple, Ellora", "Muziris", "North Sentinel Island", "Konark Sun Temple", "Magnetic Hill (Ladakh)",
]
MYSTERY_CATS = ["Undeciphered writing systems", "Ghost ships", "Unidentified sounds", "Unexplained phenomena", "Lost works"]


def wiki_mysteries(n=6):
    """Unsolved mysteries for the `mystery` pillar. 8 famous + the rest from categories, a different slice each day."""
    def api(**p):
        return json.loads(get("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(p, format="json", formatversion=2))))
    cat = []
    for c in MYSTERY_CATS:
        for m in api(action="query", list="categorymembers", cmtitle="Category:" + c, cmnamespace=0, cmlimit=100)["query"]["categorymembers"]:
            t = m["title"]
            if not t.lower().startswith(("list of", "lists of")) and t not in cat and t not in FAMOUS_MYSTERIES:
                cat.append(t)
    day = dt.datetime.now(IST).timetuple().tm_yday
    rot = lambda xs, k: (xs[k % len(xs):] + xs[:k % len(xs)]) if xs else []
    pick = rot(FAMOUS_MYSTERIES, day * 6)[:6]  # categories (global) paused: Kerala-first
    out = []
    for i in range(0, len(pick), 20):  # extracts: max 20 titles per call
        q = api(action="query", prop="extracts", exintro=1, explaintext=1, exsentences=2, redirects=1, titles="|".join(pick[i:i + 20]))
        fam = set(FAMOUS_MYSTERIES)
        for r in q["query"].get("normalized", []) + q["query"].get("redirects", []):
            if r["from"] in fam:
                fam.add(r["to"])
        for pg in q["query"]["pages"]:
            if pg.get("missing") or not pg.get("extract"):
                continue
            t = pg["title"]
            out.append(item(f"{t}: {pg['extract']}", "wiki_mysteries", "mystery",
                            "https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")),
                            "famous" if t in fam else None))
    return out


def wiki_mostread(n=20):
    for back in (1, 2):
        day = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=back)
        try:
            d = json.loads(get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/{day:%Y/%m/%d}"))
            break
        except urllib.error.HTTPError as e:
            if e.code != 404 or back == 2:
                raise
    out = []
    for a in d["items"][0]["articles"]:
        t = a["article"]
        if SKIP.match(t):
            continue
        out.append(item(t.replace("_", " "), "wiki_mostread", "trending", "https://en.wikipedia.org/wiki/" + urllib.parse.quote(t),
                        f"{a.get('views', 0)} views on {day}"))
        if len(out) >= n:
            break
    return out


def news_hooks(n=10):
    root = ET.fromstring(get("https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-IN&gl=IN&ceid=IN:en"))
    return [item(strip(i.findtext("title")), "news_hooks", "news-hook", i.findtext("link")) for i in root.iter("item")][:n]


KERALA_CATS = {"Hindu temples in Kerala": "place"}  # Hindu Puranam: temple legends only (the old Kerala-first list is in git-less history: forts, beaches, culture…)


def wiki_kerala(n=40):
    """Kerala places, culture and history from Wikipedia categories (one level of subcategories, e.g. temples by
    district), a different slice each day, with a two-sentence summary. pillar_hint place / culture / history."""
    def api(**p):
        return json.loads(get("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(p, format="json", formatversion=2))))
    pool = {}
    for c, pillar in KERALA_CATS.items():
        try:
            mem = api(action="query", list="categorymembers", cmtitle="Category:" + c, cmlimit=200)["query"]["categorymembers"]
        except Exception:
            continue
        subs = [m["title"] for m in mem if m.get("ns") == 14][:12]
        pages = [m["title"] for m in mem if m.get("ns") == 0]
        for sc in subs:
            try:
                pages += [m["title"] for m in api(action="query", list="categorymembers", cmtitle=sc, cmnamespace=0,
                                                   cmlimit=100)["query"]["categorymembers"]]
            except Exception:
                pass
        for t in pages:
            if not t.lower().startswith(("list of", "lists of")):
                pool.setdefault(t, pillar)
    titles = sorted(pool)
    day = dt.datetime.now(IST).timetuple().tm_yday
    k = (day * n) % len(titles) if titles else 0
    pick = (titles[k:] + titles[:k])[:n]
    out = []
    for i in range(0, len(pick), 20):
        q = api(action="query", prop="extracts", exintro=1, explaintext=1, exsentences=2, redirects=1, titles="|".join(pick[i:i + 20]))
        back = {r["to"]: r["from"] for r in q["query"].get("normalized", []) + q["query"].get("redirects", [])}
        for pg in q["query"]["pages"]:
            if pg.get("missing") or not pg.get("extract"):
                continue
            t = pg["title"]
            out.append(item(f"{t}: {pg['extract']}", "wiki_kerala", pool.get(t) or pool.get(back.get(t), "place"),
                            "https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_"))))
    return out


def ml_mostread(n=25):
    """Malayalam Wikipedia most-read yesterday: what Malayalis are curious about right now. pillar_hint today."""
    for back in (1, 2):
        day = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=back)
        try:
            d = json.loads(get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/ml.wikipedia/all-access/{day:%Y/%m/%d}"))
            break
        except urllib.error.HTTPError as e:
            if e.code != 404 or back == 2:
                raise
    out = []
    for a in d["items"][0]["articles"]:
        t = a["article"]
        if SKIP.match(t) or ":" in t:
            continue
        out.append(item(t.replace("_", " "), "ml_mostread", "today", "https://ml.wikipedia.org/wiki/" + urllib.parse.quote(t),
                        f"{a.get('views', 0)} views on ml.wikipedia {day}"))
        if len(out) >= n:
            break
    return out


def news_ml_film(n=15):
    """Malayalam cinema and OTT news, last 7 days: the "film everyone watched → the real Kerala story" bridge (Jatayu)."""
    root = ET.fromstring(get("https://news.google.com/rss/search?q=Malayalam+movie+OR+Mollywood+when:7d&hl=en-IN&gl=IN&ceid=IN:en"))
    return [item(strip(i.findtext("title")), "news_ml_film", "today", i.findtext("link")) for i in root.iter("item")][:n]


# ---------- Hindu Puranam (founder, 17 Nov 2026): purana / itihasa / aithihya stories with story value ----------
PURANA_CATS = {  # category → pillar_hint
    "Characters in the Mahabharata": "itihasa", "Characters in the Ramayana": "itihasa",
    "Characters in the Bhagavata Purana": "purana", "Puranas": "purana", "Hindu mythology": "purana",
    "Characters in Hindu mythology": "purana", "Bhagavad Gita": "gita", "Kerala folklore": "aithihyam",
}


def wiki_api(host, **p):
    return json.loads(get(f"https://{host}/w/api.php?" + urllib.parse.urlencode(dict(p, format="json", formatversion=2))))


def wiki_purana(n=45):
    """Characters and stories from the Mahabharata, Ramayana, Bhagavatam, Puranas, Gita and Kerala folklore
    (Wikipedia categories + one level of subcategories), a different slice each day, with a 3-sentence summary
    so the scorer can judge the story. pillar_hint itihasa / purana / gita / aithihyam."""
    pool = {}
    for c, pillar in PURANA_CATS.items():
        try:
            mem = wiki_api("en.wikipedia.org", action="query", list="categorymembers", cmtitle="Category:" + c, cmlimit=500)["query"]["categorymembers"]
        except Exception:
            continue
        pages = [m["title"] for m in mem if m.get("ns") == 0]
        for sc in [m["title"] for m in mem if m.get("ns") == 14][:8]:
            try:
                pages += [m["title"] for m in wiki_api("en.wikipedia.org", action="query", list="categorymembers", cmtitle=sc,
                                                        cmnamespace=0, cmlimit=200)["query"]["categorymembers"]]
            except Exception:
                pass
            time.sleep(0.5)
        for t in pages:
            if not t.lower().startswith(("list of", "lists of", "category")):
                pool.setdefault(t, pillar)
        time.sleep(0.5)
    titles = sorted(pool)
    day = dt.datetime.now(IST).timetuple().tm_yday
    k = (day * n) % len(titles) if titles else 0
    pick = (titles[k:] + titles[:k])[:n]
    out = []
    for i in range(0, len(pick), 20):
        q = wiki_api("en.wikipedia.org", action="query", prop="extracts", exintro=1, explaintext=1, exsentences=3,
                     redirects=1, titles="|".join(pick[i:i + 20]))
        back = {r["to"]: r["from"] for r in q["query"].get("normalized", []) + q["query"].get("redirects", [])}
        for pg in q["query"]["pages"]:
            if pg.get("missing") or not pg.get("extract"):
                continue
            t = pg["title"]
            out.append(item(f"{t}: {pg['extract']}", "wiki_purana", pool.get(t) or pool.get(back.get(t), "purana"),
                            "https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_"))))
        time.sleep(0.5)
    return out


def aithihyamala(n=15):
    """Kottarathil Sankunni's Aithihyamala (1909, public domain): Kerala legends of temples, families, healers,
    elephants and yakshis. Chapter titles from Malayalam Wikisource, a different slice each day. pillar aithihyam."""
    links = wiki_api("ml.wikisource.org", action="parse", page="ഐതിഹ്യമാല", prop="links")["parse"]["links"]
    ch = [l["title"] for l in links if l.get("ns") == 0 and "/" in l["title"]]
    day = dt.datetime.now(IST).timetuple().tm_yday
    k = (day * n) % len(ch) if ch else 0
    return [item(t.split("/", 1)[1], "aithihyamala", "aithihyam", "https://ml.wikisource.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")),
                 "Aithihyamala (Kottarathil Sankunni)") for t in (ch[k:] + ch[:k])[:n]]


def festival_calendar(days=21):
    """Upcoming Hindu festivals and seasons from topics/calendar.json (curated; verify dates when scoring).
    Each becomes a 'calendar hook' candidate: pair it with a story tied to that festival. pillar festival."""
    cal = json.loads((ROOT / "topics" / "calendar.json").read_text()).get("events", [])
    today = dt.datetime.now(IST).date()
    out = []
    for e in cal:
        try:
            a = dt.date.fromisoformat(e["start"])
            b = dt.date.fromisoformat(e.get("end") or e["start"])
        except (KeyError, ValueError):
            continue
        if b >= today and (a - today).days <= days:
            out.append(item(f"{e['name']} ({e['start']}{' to ' + e['end'] if e.get('end') else ''}): {e.get('stories', '')}",
                            "festival_calendar", "festival", e.get("url"), "verify date" if e.get("verify") else None))
    return out


# ---------- source types any channel can use (topics/sources.json) ----------
def google_news(query, n=15, days=7, hl="en-IN", gl="IN", source="google_news", pillar="today"):
    q = urllib.parse.urlencode({"q": f"{query} when:{int(days)}d", "hl": hl, "gl": gl, "ceid": f"{gl}:{hl.split('-')[0]}"})
    root = ET.fromstring(get("https://news.google.com/rss/search?" + q))
    return [item(strip(i.findtext("title")), source, pillar, i.findtext("link"), (i.findtext("pubDate") or "")[:16])
            for i in root.iter("item")][:n]


def rss(url, n=15, source="rss", pillar=None):
    """Any RSS 2.0 or Atom feed."""
    root = ET.fromstring(get(url))
    atom = "{http://www.w3.org/2005/Atom}"
    out = []
    for i in root.iter("item"):
        out.append(item(strip(i.findtext("title")), source, pillar, (i.findtext("link") or "").strip() or None, strip(i.findtext("description"))))
    for e in root.iter(atom + "entry"):
        link = e.find(atom + "link")
        out.append(item(strip(e.findtext(atom + "title")), source, pillar, link.get("href") if link is not None else None,
                        strip(e.findtext(atom + "summary"))))
    return [o for o in out if o["title"]][:n]


def wikipedia_category(category, lang="en", n=30, source="wikipedia_category", pillar=None):
    """Article titles in one Wikipedia category, a different slice each day."""
    host = f"{lang}.wikipedia.org"
    mem = wiki_api(host, action="query", list="categorymembers", cmtitle="Category:" + category, cmnamespace=0, cmlimit=500)["query"]["categorymembers"]
    t = [m["title"] for m in mem]
    k = (dt.datetime.now(IST).timetuple().tm_yday * n) % len(t) if t else 0
    return [item(x, source, pillar, f"https://{host}/wiki/" + urllib.parse.quote(x.replace(" ", "_")), "Category: " + category)
            for x in (t[k:] + t[:k])[:n]]


def wikipedia_mostread(lang="en", n=20, source="wikipedia_mostread", pillar="today"):
    day = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
    d = json.loads(get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{lang}.wikipedia/all-access/{day:%Y/%m/%d}"))
    out = []
    for a in d["items"][0]["articles"]:
        if SKIP.match(a["article"]):
            continue
        out.append(item(a["article"].replace("_", " "), source, pillar, f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(a["article"]),
                        f"{a['views']} views yesterday"))
        if len(out) >= n:
            break
    return out


def calendar(days=21, source="calendar", pillar="calendar"):
    """Dated events from topics/calendar.json that start within `days`. An empty calendar is not an error."""
    return [dict(i, source=source, pillar_hint=pillar) for i in festival_calendar(days)]


BUILTIN = {"wiki_purana": wiki_purana, "aithihyamala": aithihyamala, "festival_calendar": festival_calendar,
           "temple_legends": lambda: [dict(i, source="temple_legends", pillar_hint="temple") for i in wiki_kerala(25)
                                      if i["pillar_hint"] == "place"],
           "ml_mostread": ml_mostread, "news_ml_film": news_ml_film, "wiki_kerala": wiki_kerala, "wiki_dyk": wiki_dyk,
           "wiki_onthisday": wiki_onthisday, "wiki_paradoxes": wiki_paradoxes, "wiki_mysteries": wiki_mysteries,
           "wiki_mostread": wiki_mostread, "news_hooks": news_hooks, "news_kerala": news_kerala}
EMPTY_OK = {"calendar", "festival_calendar"}        # nothing dated soon is normal


def plan():
    """[(name, function)] from topics/sources.json, or None when the channel has no source list."""
    f = ROOT / "topics" / "sources.json"
    if not f.exists():
        return None
    out = []
    for k, src in enumerate(json.loads(f.read_text(encoding="utf-8")).get("sources", [])):
        t = src.get("type")
        name = src.get("name") or f"{t}_{k + 1}"
        kw = {a: src[a] for a in ("n", "pillar") if src.get(a) is not None}
        if t == "builtin":
            fn = BUILTIN.get(src.get("name"))
            out.append((name, fn or (lambda name=name: (_ for _ in ()).throw(ValueError(f"no builtin source called {name}")))))
        elif t == "google_news":
            out.append((name, lambda s=src, kw=kw, name=name: google_news(s["query"], days=s.get("days", 7), hl=s.get("hl", "en-IN"),
                                                                        gl=s.get("gl", "IN"), source=name, **kw)))
        elif t == "reddit":
            out.append((name, lambda s=src, name=name: reddit(s["sub"], name, s.get("pillar"), s.get("n", 15), s.get("period", "week"))))
        elif t == "rss":
            out.append((name, lambda s=src, kw=kw, name=name: rss(s["url"], source=name, **kw)))
        elif t == "google_trends":
            out.append((name, lambda s=src, name=name: [dict(i, pillar_hint=s.get("pillar") or i["pillar_hint"])
                                                        for i in trends(s.get("geo", "IN"), name, s.get("n", 20))]))
        elif t == "wikipedia_category":
            out.append((name, lambda s=src, kw=kw, name=name: wikipedia_category(s["category"], s.get("lang", "en"), source=name, **kw)))
        elif t == "wikipedia_mostread":
            out.append((name, lambda s=src, kw=kw, name=name: wikipedia_mostread(s.get("lang", "en"), source=name, **kw)))
        elif t == "calendar":
            EMPTY_OK.add(name)
            out.append((name, lambda s=src, kw=kw, name=name: calendar(s.get("days", 21), source=name, **kw)))
        else:
            out.append((name, lambda t=t: (_ for _ in ()).throw(ValueError(f"unknown source type {t!r} (see the top of tools/scout.py)"))))
    return out


def main():
    items, errors, counts, note = [], [], {}, None
    try:
        sources = plan()
    except (ValueError, AttributeError) as e:
        sources, note = [], f"topics/sources.json could not be read: {e}"
    if sources is None:
        sources, note = [], ("This channel has no topic source list yet (topics/sources.json), so nothing was fetched. "
                             "Claude researches the topics from CHANNEL.md, or writes a source list first (docs/TOPICS.md).")
    try:  # previous run, so a source that fails today can fall back to its last results
        old = json.loads(OUT.read_text())["items"]
    except Exception:
        old = []
    for name, fn in sources:
        try:
            got = fn()
            if not got and name not in EMPTY_OK and getattr(fn, "__name__", "") != "festival_calendar":
                raise RuntimeError("returned no items")
            items += got
            counts[name] = len(got)
        except Exception as e:  # one dead source must not stop the scout
            prev = [dict(i, stale=True) for i in old if i.get("source") == name]
            items += prev
            counts[name] = len(prev)
            errors.append({"source": name, "error": f"{type(e).__name__}: {e}"[:300] + (f" (reused {len(prev)} from last run)" if prev else "")})
    if sources and not items:
        note = "No source returned anything this time (see errors). Claude researches the topics from CHANNEL.md instead."
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generated_at": dt.datetime.now(IST).isoformat(timespec="seconds"), "note": note, "errors": errors,
                               "counts": counts, "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(items)} candidates → {OUT.relative_to(ROOT)}")
    for k, v in counts.items():
        print(f"  {k:<24} {v}")
    for e in errors:
        print(f"  ! {e['source']}: {e['error']}")
    if note:
        print(note)


main()
