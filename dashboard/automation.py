"""Full automation for one channel (owner, 8 Dec 2026): the schedule maths, kept free of the server so it can be tested.

What the owner asked for:
- The only human step is putting topics in the queue.
- Three videos a day, made at fixed times 5 hours apart (settings.json automation.start, default 06:00 → 06, 11, 16),
  each in a style drawn at random from the channel's automation style pool. No storyboard or video approval.
- One post a day at a random time between 09:00 and 21:00. Five hours before it, the next ready video goes to
  Telegram: approve (posts now, normal or trial), ask for changes, or decline. With no answer it posts as a normal reel
  at the planned time. Videos the owner already approved go first, oldest approval first (owner, 18 Dec 2026):
  they get no question, only a note, and post at the planned time. After a decline or a change request the next ready video gets its own 5-hour window, if that
  still posts by 21:00; otherwise the day has no post.
- Backlog limit (owner, 8 Dec 2026): at most max_waiting (7) automated videos waiting to post, counting the ones
  still being made. When it is full, makes pause; when a post frees a place, the next make runs at once (one per
  freed place, still at most makes_per_day a day), so the backlog refills instead of waiting for the next slot.
- Every channel runs its own automation; while it is on, the daily runner and the daily posting job of that channel
  stay idle.

The server (server.py, "Full automation") does the work; this module only decides when.
"""
import random
from datetime import datetime, timedelta

DEFAULTS = {
    "enabled": False,
    "start": "06:00",          # first make of the day
    "makes_per_day": 3,
    "every_hours": 5,
    "post_from": "09:00",      # the post itself lands in this window
    "post_to": "21:00",
    "window_hours": 5,         # Telegram reminder this long before the post
    "styles": [],              # style ids the makes draw from
    "max_waiting": 7,          # backlog limit: no new make while this many automated videos are made or being made
}


def config(settings):
    """settings.json → the automation settings with defaults filled in."""
    out = dict(DEFAULTS)
    out.update({k: v for k, v in ((settings or {}).get("automation") or {}).items() if k in DEFAULTS})
    out["styles"] = [s for s in out.get("styles") or [] if isinstance(s, str)]
    return out


def at(day, hhmm, tz):
    h, m = (int(x) for x in str(hhmm).split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=tz)


def make_slots(day, cfg, tz):
    """The make times of one day: start, start + every, … (only those that fall on that day)."""
    first = at(day, cfg["start"], tz)
    out = []
    for k in range(int(cfg["makes_per_day"])):
        t = first + timedelta(hours=float(cfg["every_hours"]) * k)
        if t.date() == day:
            out.append(t)
    return out


def due_make(now, slots, done):
    """Which slot to run now: the latest slot whose time has passed and that is not done. Older passed slots that were
    never run (the app was closed) are returned as missed, so they do not all fire at once when it opens again.
    A slot held back by a full backlog is not done: it runs as soon as there is room (see backlog_room)."""
    passed = [i for i, t in enumerate(slots) if t <= now and str(i) not in done]
    if not passed:
        return None, []
    return passed[-1], passed[:-1]


def backlog_room(waiting, cfg):
    """How many more videos may be started now: max_waiting minus the automated videos made or being made."""
    return max(0, int(cfg.get("max_waiting") or 0) - int(waiting)) if cfg.get("max_waiting") else 99


def plan_post(day, now, cfg, tz, rng=random):
    """Today's post: a random minute in [post_from, post_to], the reminder window_hours before it. If the reminder
    time has already gone (the app opened late, or automation was switched on mid-day), the reminder goes now and the
    post window_hours later, if that is still by post_to. Returns None when no post fits today."""
    lo, hi = at(day, cfg["post_from"], tz), at(day, cfg["post_to"], tz)
    win = timedelta(hours=float(cfg["window_hours"]))
    span = int((hi - lo).total_seconds() // 60)
    post_at = lo + timedelta(minutes=rng.randint(0, max(0, span)))
    remind_at = post_at - win
    if remind_at < now:
        return window_from(now, cfg, hi)
    return {"post_at": post_at, "remind_at": remind_at}


def window_from(now, cfg, post_to):
    """A reminder sent now: the post goes window_hours later, if that is still by post_to (else None)."""
    post_at = now + timedelta(hours=float(cfg["window_hours"]))
    if post_at > post_to:
        return None
    return {"post_at": post_at, "remind_at": now}


def post_deadline(day, cfg, tz):
    return at(day, cfg["post_to"], tz)


def posting_order(items):
    """Which ready video posts next (owner, 18 Dec 2026): the approved pool first, as a queue (oldest approval first),
    then the videos nobody has reviewed yet, oldest render first. items: dicts with id, approved_at (epoch seconds, or
    None when not approved) and rendered_at (epoch seconds)."""
    approved = sorted((x for x in items if x.get("approved_at") is not None), key=lambda x: (x["approved_at"], x["rendered_at"]))
    rest = sorted((x for x in items if x.get("approved_at") is None), key=lambda x: x["rendered_at"])
    return [x["id"] for x in approved + rest]


def choose_style(pool, usable, rng=random):
    """A random style from the pool, among those that can run right now (known and, if they need Moda, Moda ready)."""
    ok = [s for s in pool if s in usable]
    return rng.choice(ok) if ok else None
