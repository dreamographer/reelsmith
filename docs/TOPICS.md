# TOPICS.md: finding and scoring topics

Each channel keeps its own `topics/shortlist.json`. What a good topic is, where topics come from and what to avoid
are in the channel's `CHANNEL.md`; this page is the method and the file format.

## Method

1. Gather candidates the way CHANNEL.md says: named books and texts, a list of source sites, Claude's own research,
   and the fetcher `python reel.py scout`, which reads this channel's own source list (`topics/sources.json`, see
   "Source list" below) and writes `topics/candidates.json`. The dashboard's **Find topics** button runs the fetcher
   and then asks Claude to do the rest of this method. Candidates are raw material: drop every one that does not fit
   the channel, and when the file is empty (no source list, or every source failed) research the topics yourself.
2. Read the current shortlist and every `e*/topic.json`. Drop what is already made or was skipped.
3. Think in stories, not entries: one story with a beginning, a turn and an ending per candidate.
4. Drop what CHANNEL.md says to stay away from.
5. Check the 15 to 20 best against a named source plus one more. Note the source.
6. Score 0 to 10 and keep 10 to 12, sorted by total. Default scores and weights (a channel may set its own in
   CHANNEL.md):

   | Score | Question | Weight |
   |---|---|---|
   | `story` | hook question, a turn, someone to feel for, an ending that lands? | 0.35 |
   | `lesser_known` | will the audience say "I never heard this"? | 0.15 |
   | `calendar` | tied to a date, season or trend in the next 14 days? 0 if none | 0.15 |
   | `reach` | would someone send it to a friend or a family group? | 0.15 |
   | `visual` | can the pictures show it well within the channel's respect rules? | 0.10 |
   | `facts` | from a named, checkable source? | 0.10 |

7. Reply with the top three, one line each. The owner queues topics on the dashboard's Topics page.

## Source list

`topics/sources.json` says where this channel's candidates are fetched from. It is different for every channel,
because the sources follow what the channel is about. Write it when the channel is set up, and change it when the
candidates stop fitting (too much noise, a source that died, a new kind of topic the owner wants).

```json
{"sources": [
  {"type": "google_news", "name": "news_emi", "query": "\"no-cost EMI\" OR \"credit card\" charges India", "days": 14, "pillar": "fine-print"},
  {"type": "reddit", "name": "reddit_pf", "sub": "personalfinanceindia", "period": "week", "n": 20},
  {"type": "rss", "name": "regulator", "url": "https://example.org/press.xml"},
  {"type": "calendar", "days": 30}
]}
```

Types: `google_news` (query, days), `reddit` (sub, period), `rss` (url), `google_trends` (geo), `wikipedia_category`
(category, lang), `wikipedia_mostread` (lang), `calendar` (dated events from `topics/calendar.json`: `{"events":
[{"name", "start", "end", "stories", "url"}]}`), and `builtin` (a fetcher written for one niche; the purana and
Kerala ones are listed in `tools/scout.py`). `name`, `pillar` and `n` are optional. Choose sources that give story
material for this niche and that you have checked exist; five to eight are enough. A channel whose topics come
from books or from Claude's own research needs no source list.

## File format

```json
{
  "generated_at": "2026-11-18T10:00:00+05:30",
  "items": [
    {
      "id": "t-20261118-01",
      "title": "Short English title",
      "pillar": "the channel's own category",
      "format": "reel",
      "hook": "The hook question in the channel's language. (English meaning in brackets.)",
      "why": "The story in two lines: setup, turn, ending.",
      "source_text": "Named source, with chapter or section",
      "scores": {"story": 9, "lesser_known": 7, "calendar": 0, "reach": 8, "visual": 8, "facts": 9, "total": 7.7},
      "sources": [{"name": "…", "url": "https://…"}],
      "post_by": null, "post_by_why": null, "priority": null,
      "status": "new",
      "episode_id": null
    }
  ]
}
```

`id` is `t-<YYYYMMDD>-<NN>`, unique in the file. Every item starts with `"status": "new"` and `"episode_id": null`;
the dashboard changes them (queued, picked, skipped). `post_by` is an ISO date for a topic tied to a day, with
`post_by_why` in one or two plain sentences and `"priority": "high"` when it is within 7 days. Use only URLs you have
opened.

After five or more posted episodes, `python reel.py reach_learn` writes `topics/LEARNINGS.json` (which categories
beat the channel's median reach); use it to nudge `reach` up or down and say so.
