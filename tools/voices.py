"""Voices for characters: search ElevenLabs' Voice Library, keep this channel's cast, fill an episode's voices.json.

usage: python reel.py voices find [--gender female] [--age young|middle_aged|old] [--words "warm grandmother"]
                                  [--lang ml] [--accent indian] [--use narrative_story] [--n 15] [--json]
       python reel.py voices mine [--words "..."]          voices already in this ElevenLabs account
       python reel.py voices cast [--json]                 this channel's cast (channels/<slug>/brand/voices.json)
       python reel.py voices cast set <ROLE> <voice_id> --for "who this voice plays"
       python reel.py voices cast remove <ROLE>
       python reel.py voices fill <episode>                 map every @NAME: in vo.txt to a voice (writes voices.json)
       python reel.py voices narrator <episode> [<ROLE|voice_id>]   who narrates; with a value, choose it for this episode

Searching and listing are free: no speech is generated, no credits are spent. The preview link is ElevenLabs' own
sample, usually English.

Language (owner, 12 Dec 2026): a voice does not have to be labelled with the channel's language. ElevenLabs' v3/v4
models speak the narration's language with any voice, so `find` searches every language unless --lang is given; the
"speaks" column shows the languages ElevenLabs has verified for that voice, which is a hint, not a rule.

Cast (one per channel, never shared): channels/<slug>/brand/voices.json
    {"OLD_WOMAN": {"id": "...", "name": "...", "for": "grandmothers, elderly women", "labels": {...},
                   "preview_url": "...", "approved": false, "added": "2026-12-12"}, ...}
A role is a kind of voice (OLD_WOMAN, YOUNG_MAN, CHILD) or a character who comes back (ALLO). The owner marks a voice
approved after listening (dashboard, Voice and build tab); Claude adds voices with approved false.

An episode's voices.json maps each character to a cast role or a voice id:  {"SREEJITH": "YOUNG_MAN", "AMMA": "OLD_WOMAN"}
tools/vo_elevenlabs.py reads a role through the cast; a character with no entry whose name is a cast role (ALLO) uses
that role's voice; anything else falls back to the narrator.

Narrator (owner, 28 Dec 2026): settings.json "use_default_voice" false switches the channel's default voice off. The
narrator is then the episode's own voice (status.json), else "NARRATOR" in the episode's voices.json (a cast role or a
voice id), else one is chosen when the voice is recorded: an approved cast voice, then a Voice Library search.
candidates() lists the voices to try, best first; it also serves when a voice turns out to be unavailable.

Library voices with their own price per character are left out (they bill more than the plan). On the Free plan
ElevenLabs refuses library voices in speech; paid plans use them directly by id.
The API key comes from .env (ELEVENLABS_API_KEY), never from code or arguments.
"""
import argparse
import datetime
import json
import re
import sys

from _paths import CHANNEL as ROOT, HAS_CHANNEL, channel_info, episode, load_env

ROLE_RE = re.compile(r"^[A-Z0-9_]{2,30}$")
ID_RE = re.compile(r"^[A-Za-z0-9]{10,40}$")
SPEAKER = re.compile(r"^@([A-Za-z0-9_ -]+):")


def client():
    load_env()
    from elevenlabs import ElevenLabs
    return ElevenLabs()


def cast_path():
    if not HAS_CHANNEL:
        sys.exit("choose a channel first: python reel.py use <slug>")
    return ROOT / "brand" / "voices.json"


def read_cast():
    p = cast_path()
    try:
        d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:
        d = {}
    return {k.upper(): v for k, v in d.items() if isinstance(v, dict) and v.get("id")}


def write_cast(cast):
    p = cast_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cast, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def langs(v):
    out = []
    for x in getattr(v, "verified_languages", None) or []:
        code = getattr(x, "language", None) or (x.get("language") if isinstance(x, dict) else None)
        if code and code not in out:
            out.append(code)
    if getattr(v, "language", None) and v.language not in out:
        out.insert(0, v.language)
    return out


def row(v):
    return {"id": v.voice_id, "name": v.name, "gender": getattr(v, "gender", None), "age": getattr(v, "age", None),
            "accent": getattr(v, "accent", None), "use_case": getattr(v, "use_case", None), "speaks": langs(v),
            "description": (getattr(v, "description", None) or "")[:200], "preview_url": getattr(v, "preview_url", None),
            "used_1y": getattr(v, "usage_character_count_1y", None) or 0}


def find(a):
    kw = {"page_size": min(max(a.n * 2, 10), 100), "include_custom_rates": False, "sort": "usage_character_count_1y"}
    for k, v in (("gender", a.gender), ("age", a.age), ("accent", a.accent), ("language", a.lang), ("search", a.words),
                 ("use_cases", a.use)):
        if v:
            kw[k] = v
    res = client().voices.get_shared(**kw)
    rows = [row(v) for v in (res.voices or []) if (getattr(v, "rate", None) or 1) <= 1 and not getattr(v, "fiat_rate", None)]
    pref = channel_info().get("language_code")
    if pref and not a.lang:   # voices verified in the channel's language first, the rest keep their order
        rows.sort(key=lambda r: pref not in r["speaks"])
    return rows[:a.n]


def mine(words):
    res = client().voices.search(search=words or None, page_size=100)
    out = []
    for v in res.voices or []:
        lab = v.labels or {}
        out.append({"id": v.voice_id, "name": v.name, "gender": lab.get("gender"), "age": lab.get("age"),
                    "accent": lab.get("accent"), "use_case": lab.get("use_case") or lab.get("use case"),
                    "speaks": langs(v),
                    "description": (v.description or "")[:200], "preview_url": v.preview_url, "category": v.category})
    return out


def lookup(vid):
    """Name, labels and preview of a voice in the account or the Voice Library."""
    from elevenlabs.core.api_error import ApiError
    c = client()
    try:
        v = c.voices.get(vid)
        lab = v.labels or {}
        return {"name": v.name, "labels": {k: lab[k] for k in ("gender", "age", "accent") if lab.get(k)},
                "preview_url": v.preview_url, "in_account": True}
    except ApiError as e:
        if e.status_code not in (400, 404):
            raise
    for kw in ({"search": vid}, {"search": vid, "page_size": 100}):
        for v in c.voices.get_shared(**kw).voices or []:
            if v.voice_id == vid:
                r = row(v)
                return {"name": r["name"], "labels": {k: r[k] for k in ("gender", "age", "accent") if r[k]},
                        "speaks": r["speaks"], "preview_url": r["preview_url"], "in_account": False}
    return None


def speakers(ep):
    f = ep / "vo.txt"
    names = []
    for line in (f.read_text(encoding="utf-8").splitlines() if f.exists() else []):
        m = SPEAKER.match(line.strip())
        if m and m.group(1).strip().upper() not in names:
            names.append(m.group(1).strip().upper())
    return names


def resolve(ep, cast=None):
    """{NAME: {"voice": id or None, "role": role or None}} for every @NAME: speaker in the episode."""
    cast = read_cast() if cast is None else cast
    try:
        m = {k.upper(): str(v) for k, v in json.loads((ep / "voices.json").read_text(encoding="utf-8")).items()}
    except (OSError, ValueError):
        m = {}
    out = {}
    for name in speakers(ep):
        val = m.get(name)
        if val and val.upper() in cast:
            out[name] = {"role": val.upper(), "voice": cast[val.upper()]["id"]}
        elif val and ID_RE.match(val):
            out[name] = {"role": None, "voice": val}
        elif name in cast:
            out[name] = {"role": name, "voice": cast[name]["id"]}
        else:
            out[name] = {"role": None, "voice": None}
    return out


BUILTIN_VOICE = "pNInz6obpgDQGcFmaJgB"   # used only while the default voice is on and the channel has none


def read_obj(p):
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def use_default():
    """False when the owner switched the channel's default voice off."""
    return read_obj(ROOT / "settings.json").get("use_default_voice") is not False


def default_voice():
    return (read_obj(ROOT / "settings.json").get("voice") or {}).get("id") or BUILTIN_VOICE


def story_narrator(ep, cast=None):
    """The NARRATOR entry of the episode's voices.json as (voice id, role), or (None, None)."""
    cast = read_cast() if cast is None else cast
    val = str({k.upper(): v for k, v in read_obj(ep / "voices.json").items()}.get("NARRATOR") or "")
    if val.upper() in cast:
        return cast[val.upper()]["id"], val.upper()
    return (val, None) if ID_RE.match(val) else (None, None)


def narrator(ep):
    """{"id", "name", "source"}: source is episode, channel, story (voices.json) or auto (chosen when recording; id None)."""
    st = read_obj(ep / "status.json").get("voice") or {}
    if st.get("id"):
        return {"id": st["id"], "name": st.get("name"), "source": "episode"}
    if use_default():
        cv = read_obj(ROOT / "settings.json").get("voice") or {}
        return {"id": default_voice(), "name": cv.get("name") if cv.get("id") else None, "source": "channel"}
    cast = read_cast()
    vid, role = story_narrator(ep, cast)
    if vid:
        return {"id": vid, "name": cast[role].get("name") if role else None, "source": "story"}
    return {"id": None, "name": None, "source": "auto"}


def set_episode_voice(ep, name, value):
    """Point a character (or NARRATOR) of this episode at a cast role or a voice id."""
    m = {k.upper(): v for k, v in read_obj(ep / "voices.json").items()}
    m[name.upper()] = value
    (ep / "voices.json").write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def traits(vid, role=None, cast=None):
    """Gender and age of a voice, so its replacement fits: cast labels, then ElevenLabs, then the role's name."""
    cast = read_cast() if cast is None else cast
    lab = next((v.get("labels") or {} for v in cast.values() if v["id"] == vid), {})
    if not lab.get("gender") and vid:
        try:
            lab = (lookup(vid) or {}).get("labels") or {}
        except Exception as e:  # a voice that is gone often cannot be looked up either
            print(f"could not look up voice {vid}: {type(e).__name__}", file=sys.stderr)
    out = {k: str(lab[k]).lower().replace(" ", "_").replace("-", "_") for k in ("gender", "age") if lab.get(k)}
    words = set(re.split(r"[^A-Z]+", (role or "").upper()))
    if "gender" not in out:
        if words & {"WOMAN", "GIRL", "MOTHER", "GRANDMOTHER", "LADY", "QUEEN", "FEMALE"}:
            out["gender"] = "female"
        elif words & {"MAN", "BOY", "FATHER", "GRANDFATHER", "KING", "MALE"}:
            out["gender"] = "male"
    return out


def candidates(ep, who=None, like=None, exclude=()):
    """Voices to try for the narrator (who None) or a character, best first: {"id", "name", "role", "from"}.

    Order: the story's chosen narrator, the channel default (only while it is on), approved cast voices, the Voice
    Library, this account's own voices. `like` = gender/age to match. Lazy: a search runs only when it is reached."""
    like, cast, seen = like or {}, read_cast(), set(exclude)
    if not use_default():
        seen |= {default_voice(), BUILTIN_VOICE}

    def fits(labels):
        return not like.get("gender") or (labels.get("gender") or "").lower() == like["gender"]

    def fresh(rows, n=3):
        for r in rows:
            if n and r["id"] not in seen:
                seen.add(r["id"])
                n -= 1
                yield r

    if who is None:
        if use_default():
            yield from fresh([{"id": default_voice(), "name": "channel default", "role": None, "from": "channel default"}])
        else:
            vid, role = story_narrator(ep, cast)
            if vid:
                yield from fresh([{"id": vid, "name": cast[role].get("name") if role else None, "role": role, "from": "story"}])
    ok = [{"id": v["id"], "name": v.get("name"), "role": k, "from": "approved cast", "labels": v.get("labels") or {}}
          for k, v in cast.items() if v.get("approved") and fits(v.get("labels") or {})]
    num = re.match(r"e(\d+)", ep.name)
    turn = int(num.group(1)) % len(ok) if ok and num else 0
    ok = ok[turn:] + ok[:turn]                      # episodes take turns between the approved voices
    if who is None:
        ok.sort(key=lambda r: not r["role"].startswith("NARRATOR"))
    elif like.get("age"):
        ok.sort(key=lambda r: (r["labels"].get("age") or "").lower() != like["age"])
    yield from fresh(ok, len(ok))

    lang, g, age = channel_info().get("language_code"), like.get("gender"), like.get("age")
    use = "narrative_story" if who is None else None
    tried = []
    for q in ((lang, age, use), (None, age, use), (lang, None, None), (None, None, None)):
        if q in tried:
            continue
        tried.append(q)
        try:
            rows = find(argparse.Namespace(n=15, gender=g, age=q[1], accent=None, lang=q[0], words=None, use=q[2]))
        except Exception as e:
            print(f"voice search failed: {type(e).__name__}", file=sys.stderr)
            break
        yield from fresh([{"id": r["id"], "name": r["name"], "role": None, "from": "Voice Library"} for r in rows])
    try:
        rows = [r for r in mine(None) if fits(r)]
    except Exception as e:
        print(f"could not list this account's voices: {type(e).__name__}", file=sys.stderr)
        rows = []
    yield from fresh([{"id": r["id"], "name": r["name"], "role": None, "from": "this account"} for r in rows])


def show(rows, as_json):
    if as_json:
        print(json.dumps(rows, ensure_ascii=False))
        return
    for i, r in enumerate(rows, 1):
        print(f"{i:2}. {r['id']}  {r['name'][:40]:40} {r.get('gender') or '':7} {r.get('age') or '':12} "
              f"{r.get('accent') or '':12} speaks: {','.join((r.get('speaks') or [])[:6]) or '?'}\n"
              f"      {r.get('description') or ''}\n      preview: {r.get('preview_url') or '-'}")
    if not rows:
        print("no voices found: use fewer filters or other words")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["find", "mine", "cast", "fill", "narrator"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--gender")
    ap.add_argument("--age")
    ap.add_argument("--accent")
    ap.add_argument("--lang", help="only voices labelled with this language (default: every language)")
    ap.add_argument("--use", help="use case, e.g. narrative_story, characters_animation, conversational")
    ap.add_argument("--words")
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--for", dest="for_", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.cmd == "find":
        show(find(a), a.json)
        return
    if a.cmd == "mine":
        show(mine(a.words), a.json)
        return
    if a.cmd == "narrator":
        if len(a.args) not in (1, 2):
            sys.exit("usage: voices narrator <episode> [<ROLE|voice_id>]")
        ep = episode(a.args[0])
        if len(a.args) == 2:
            val = a.args[1].upper() if a.args[1].upper() in read_cast() else a.args[1]
            if val not in read_cast() and not (ID_RE.match(val) and lookup(val)):
                sys.exit(f"{a.args[1]} is not a cast role, nor a voice in this account or the Voice Library")
            set_episode_voice(ep, "NARRATOR", val)
        r = narrator(ep)
        if a.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            print(f"{ep.name}: narrator " + (f"{r['id']} {r['name'] or ''} ({r['source']})" if r["id"] else
                                             "not chosen yet: picked when the voice is recorded"))
        if len(a.args) == 2 and r["source"] != "story":
            print(f"note: the {r['source']} voice is used instead; the choice counts when the default voice is off and "
                  "the owner set no voice for this episode")
        return
    if a.cmd == "fill":
        if not a.args:
            sys.exit("usage: voices fill <episode>")
        ep = episode(a.args[0])
        res = resolve(ep)
        if not res:
            print(f"{ep.name}: no @NAME: lines in vo.txt; the narrator reads everything")
            return
        cast = read_cast()
        m = {}
        try:
            m = {k.upper(): v for k, v in json.loads((ep / "voices.json").read_text(encoding="utf-8")).items()}
        except (OSError, ValueError):
            pass
        for name, r in res.items():
            if r["voice"] and name not in m:
                m[name] = r["role"] or r["voice"]
        (ep / "voices.json").write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        missing = [n for n, r in res.items() if not r["voice"]]
        for name, r in res.items():
            print(f"  {name:16} " + (f"{r['role'] or '-':14} {r['voice']}  {cast.get(r['role'] or '', {}).get('name', '')}"
                                     if r["voice"] else "NO VOICE: the narrator would read it"))
        if missing:
            print("give each a voice: a cast role in voices.json (`voices cast`), or find one (`voices find`) and add it "
                  "(`voices cast set ROLE <id> --for \"...\"`)")
            sys.exit(1)
        return
    # cast
    cast = read_cast()
    if not a.args:
        if a.json:
            print(json.dumps(cast, ensure_ascii=False))
            return
        for role, v in cast.items():
            print(f"{role:16} {v['id']}  {v.get('name', '')[:36]:36} {'approved' if v.get('approved') else 'not approved'}"
                  f"\n{'':16} plays: {v.get('for', '')}\n{'':16} preview: {v.get('preview_url') or '-'}")
        if not cast:
            print("no cast yet: find voices with `voices find`, add with `voices cast set ROLE <id> --for \"...\"`")
        return
    if a.args[0] == "set" and len(a.args) == 3:
        role, vid = a.args[1].upper(), a.args[2]
        if not ROLE_RE.match(role) or not ID_RE.match(vid):
            sys.exit("ROLE is letters, digits and _ (e.g. OLD_WOMAN); a voice id is letters and digits")
        info = lookup(vid)
        if not info:
            sys.exit(f"no voice {vid} in this account or the Voice Library")
        old = cast.get(role, {})
        cast[role] = {"id": vid, "name": info["name"], "for": a.for_ or old.get("for", ""), "labels": info.get("labels", {}),
                      "speaks": info.get("speaks", []), "preview_url": info.get("preview_url"),
                      "approved": bool(old.get("approved")) and old.get("id") == vid,
                      "added": datetime.date.today().isoformat()}
        write_cast(cast)
        print(json.dumps({"ok": True, "role": role, **cast[role]}, ensure_ascii=False) if a.json
              else f"{role}: {info['name']} ({vid}) added to the cast; the owner approves it after listening")
        return
    if a.args[0] == "remove" and len(a.args) == 2:
        role = a.args[1].upper()
        if cast.pop(role, None) is None:
            sys.exit(f"no role {role} in the cast")
        write_cast(cast)
        print(f"{role} removed from the cast")
        return
    sys.exit("usage: voices cast | voices cast set <ROLE> <voice_id> --for \"...\" | voices cast remove <ROLE>")


if __name__ == "__main__":
    main()
