"""Test that a saved key really works. Read-only: nothing is posted, sent or spent.

usage: python reel.py [-c <slug>] key_check elevenlabs | instagram | telegram

Prints one line of JSON: {"ok": true|false, "detail": "...", ...}. A key is never printed, and neither is any
address that contains one.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

from _paths import load_env
load_env()


def fetch(url, headers=None):
    """(status, parsed json or {}). Errors never carry the address, because it can hold a key."""
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.load(e)
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"_net": type(e).__name__}


def offline(body):
    return {"ok": False, "detail": f"Could not reach the service ({body.get('_net')}). Check the internet connection and try again."}


def elevenlabs():
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        return {"ok": False, "detail": "No key saved yet."}
    code, body = fetch("https://api.elevenlabs.io/v1/user", {"xi-api-key": key})
    if code == 200:
        sub = body.get("subscription") or {}
        left = (sub.get("character_limit") or 0) - (sub.get("character_count") or 0)
        return {"ok": True, "detail": f"Key works. Plan: {sub.get('tier', 'unknown')}, about {left:,} credits left this period."}
    if code == 0:
        return offline(body)
    status = ((body.get("detail") or {}) if isinstance(body.get("detail"), dict) else {}).get("status", "")
    if status == "missing_permissions":
        return {"ok": True, "detail": "Key accepted. It is a restricted key, so the credit balance cannot be read; make sure Text to Speech is allowed on it."}
    return {"ok": False, "detail": "ElevenLabs did not accept this key. Copy it again from API keys (it starts with sk_) and save it once more."}


def telegram():
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not tok:
        return {"ok": False, "detail": "No token saved yet."}
    code, body = fetch(f"https://api.telegram.org/bot{urllib.parse.quote(tok, safe=':')}/getMe")
    if code == 200 and body.get("ok"):
        u = body.get("result", {}).get("username")
        return {"ok": True, "username": u, "detail": f"Token works. Your bot is @{u}. Open it in Telegram, press Start, and send the 6-digit code from the channel dashboard."}
    if code == 0:
        return offline(body)
    return {"ok": False, "detail": "Telegram did not accept this token. Copy the whole token from BotFather's message (numbers, a colon, then letters) and save it again."}


def instagram():
    tok = os.environ.get("IG_TOKEN", "").strip()
    if not tok:
        return {"ok": False, "detail": "No token saved yet."}
    q = lambda **p: urllib.parse.urlencode({**p, "access_token": tok})
    fb = "https://graph.facebook.com/v27.0"
    code, body = fetch(f"{fb}/me/assigned_instagram_accounts?{q(fields='id,username')}")
    if code == 0:
        return offline(body)
    accts = body.get("data") or [] if code == 200 else []
    if accts:
        a = accts[0]
        more = f" ({len(accts)} accounts are assigned; the first one is used.)" if len(accts) > 1 else ""
        return {"ok": True, "id": a["id"], "username": a.get("username"), "can_post": True,
                "detail": f"Token works for @{a.get('username')}.{more}"}
    saved = os.environ.get("IG_USER_ID", "").strip()
    if saved:
        code2, b2 = fetch(f"{fb}/{urllib.parse.quote(saved)}?{q(fields='username')}")
        if code2 == 200 and b2.get("username"):
            return {"ok": True, "id": saved, "username": b2["username"], "can_post": True, "detail": f"Token works for @{b2['username']}."}
    if not tok.startswith("EAA"):          # a token made with "Instagram login": stats work, posting from this app does not
        code3, b3 = fetch(f"https://graph.instagram.com/me?{q(fields='user_id,username')}")
        if code3 == 200 and b3.get("username"):
            return {"ok": True, "id": str(b3.get("user_id") or ""), "username": b3["username"], "can_post": False,
                    "detail": f"Token works for @{b3['username']}, but it is the kind made with \"Instagram login\": view counts will work, "
                              "posting from this app will not. For posting, make the system-user token from the steps above."}
    msg = (body.get("error") or {}).get("message", "")
    if code == 200:
        return {"ok": False, "detail": "The token is valid, but no Instagram account is assigned to it. In business.facebook.com open "
                                       "Settings → Users → System users, select the user, Assign assets, and tick the Instagram account (step 7)."}
    return {"ok": False, "detail": "Meta did not accept this token" + (f": {msg[:160]}" if msg else ".") + " Generate a new one (step 8) and save it again."}


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"elevenlabs": elevenlabs, "telegram": telegram, "instagram": instagram}.get(what)
    if not fn:
        sys.exit(__doc__)
    try:
        out = fn()
    except Exception as e:                      # never let a traceback (which may hold an address with a key) reach the page
        out = {"ok": False, "detail": f"The test itself failed ({type(e).__name__})."}
    print(json.dumps(out, ensure_ascii=False))
