"""Voice helper for the dashboard: look up an ElevenLabs voice ID, or add a Voice Library voice to the account.

usage: python tools/voice_info.py info <voice_id>
       python tools/voice_info.py add <voice_id>
Prints one JSON object. Free: no text-to-speech is generated, no credits are spent.
`info` → {ok, voice_id, name, in_account, category, labels, description, preview_url, public_owner_id, tier}
Voice Library voices can be used directly by ID (nothing is saved) on paid plans; the free plan refuses them.
`add`  → {ok, voice_id, name}  (copies a library voice into "My Voices"; uses one of the account's voice slots)
The API key comes from .env (ELEVENLABS_API_KEY), never from code or arguments.
"""
import json, pathlib, re, sys


from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
load_env()  # before the SDK import: it reads ELEVENLABS_API_KEY at import time

from elevenlabs import ElevenLabs  # noqa: E402
from elevenlabs.core.api_error import ApiError  # noqa: E402


def out(**kw):
    print(json.dumps(kw, ensure_ascii=False))
    raise SystemExit(0 if kw.get("ok") else 1)


def library_lookup(c, vid):
    """Find a shared (Voice Library) voice by id. The search endpoint matches ids too; filter exactly."""
    for kw in ({"search": vid}, {"search": vid, "page_size": 100}):
        try:
            res = c.voices.get_shared(**kw)
        except ApiError:
            continue
        for v in res.voices or []:
            if v.voice_id == vid:
                return v
    return None


def plan_tier(c):
    try:
        return c.user.subscription.get().tier
    except Exception:
        return None


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("info", "add") or not re.fullmatch(r"[A-Za-z0-9]{10,40}", sys.argv[2]):
        out(ok=False, error="usage: voice_info.py info|add <voice_id> (letters and digits only)")
    cmd, vid = sys.argv[1], sys.argv[2]
    c = ElevenLabs()
    try:
        v = c.voices.get(vid)
        if cmd == "add":
            out(ok=True, voice_id=vid, name=v.name, note="already in your voices")
        out(ok=True, voice_id=vid, name=v.name, in_account=True, category=v.category, labels=v.labels or {},
            description=(v.description or "")[:300], preview_url=v.preview_url, public_owner_id=None, tier=plan_tier(c))
    except ApiError as e:
        if e.status_code not in (400, 404):
            out(ok=False, error=f"ElevenLabs error {e.status_code}")
    lib = library_lookup(c, vid)
    if not lib:
        out(ok=False, error="No voice with that ID in your account or in the ElevenLabs Voice Library.")
    if cmd == "info":
        labels = {k: getattr(lib, k) for k in ("gender", "age", "accent", "language", "use_case") if getattr(lib, k, None)}
        out(ok=True, voice_id=vid, name=lib.name, in_account=False, category=lib.category, labels=labels,
            description=(lib.description or "")[:300], preview_url=lib.preview_url, public_owner_id=lib.public_owner_id,
            tier=plan_tier(c))
    try:
        c.voices.share(lib.public_owner_id, vid, new_name=lib.name)
    except ApiError as e:
        detail = e.body.get("detail", {}) if isinstance(e.body, dict) else {}
        msg = detail.get("message") if isinstance(detail, dict) else None
        out(ok=False, error=msg or f"ElevenLabs refused to add the voice ({e.status_code}).")
    out(ok=True, voice_id=vid, name=lib.name, note="added to your voices")


main()
