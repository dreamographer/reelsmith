"""Learn from what actually reached people: posted episodes' Instagram metrics vs their predicted scores. Stdlib only.

usage: python tools/reach_learn.py
writes topics/LEARNINGS.json and prints a table. Uses each posted episode's latest metrics snapshot (7d > 72h > 24h).
Rates per reach (Instagram's own signals for Reels: watch time, sends per reach, likes per reach; plus saves, comments):
  share_rate = shares/reach, save_rate, comment_rate, like_rate, follow_rate.
Groups by pillar and format, and checks whether the predicted `reach` score (topic.json scores.reach) tracked real reach.
Read by Claude when scoring topics (CLAUDE.md "Topic scoring", step 5b). Needs 5+ posted episodes before it means much.
"""
import datetime as dt
import json
import pathlib
import re
import statistics as stats

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
OUT = ROOT / "topics" / "LEARNINGS.json"
ORDER = {"7d": 3, "72h": 2, "24h": 1}


def load(p):
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


rows = []
for d in sorted(ROOT.iterdir()):
    if not (d.is_dir() and re.match(r"^e\d{3}-[a-z0-9-]+$", d.name)):
        continue
    st, tp = load(d / "status.json"), load(d / "topic.json")
    if not st.get("posted_at") or st.get("rejected"):
        continue
    ms = [m for m in st.get("metrics", []) if isinstance(m, dict) and m.get("reach")]
    if not ms:
        continue
    m = max(ms, key=lambda m: ORDER.get(m.get("label"), 0))
    r = m["reach"]
    rate = lambda k: round((m.get(k) or 0) / r, 4)
    rows.append({"episode": d.name, "pillar": tp.get("pillar") or "?", "format": tp.get("format") or "?",
                 "label": m.get("label"), "reach": r, "views": m.get("views"),
                 "share_rate": rate("shares"), "save_rate": rate("saves"), "comment_rate": rate("comments"),
                 "like_rate": rate("likes"), "follow_rate": rate("follows"),
                 "predicted_reach": (tp.get("scores") or {}).get("reach"), "predicted_total": (tp.get("scores") or {}).get("total")})


def group(key):
    out = {}
    for g in sorted({x[key] for x in rows}):
        xs = [x for x in rows if x[key] == g]
        out[g] = {"n": len(xs), "median_reach": stats.median(x["reach"] for x in xs),
                  **{k: round(stats.mean(x[k] for x in xs), 4) for k in ("share_rate", "save_rate", "comment_rate", "follow_rate")}}
    return out


def corr(pairs):
    if len(pairs) < 4:
        return None
    try:
        return round(stats.correlation([a for a, _ in pairs], [b for _, b in pairs]), 2)
    except stats.StatisticsError:
        return None


med = stats.median(x["reach"] for x in rows) if rows else None
res = {"generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
       "posted_with_metrics": len(rows), "channel_median_reach": med,
       "by_pillar": group("pillar"), "by_format": group("format"),
       "predicted_vs_real_reach_corr": corr([(x["predicted_reach"], x["reach"]) for x in rows if x["predicted_reach"] is not None]),
       "episodes": rows,
       "note": "fewer than 5 posted episodes: treat as anecdotes, do not adjust scores yet" if len(rows) < 5 else ""}
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(f"{len(rows)} posted episodes with metrics → {OUT.relative_to(ROOT)}  (channel median reach {med})")
for x in rows:
    print(f"  {x['episode'][:34]:<34} {x['pillar']:<8} {x['format']:<6} reach {x['reach']:>7}  share {x['share_rate']:.2%}  save {x['save_rate']:.2%}  comment {x['comment_rate']:.2%}  predicted {x['predicted_reach']}")
if res["note"]:
    print("  note:", res["note"])
