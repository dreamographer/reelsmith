"""Voiceover step: ElevenLabs TTS with character timestamps -> mp3 + word timings for karaoke captions.

usage: python tools/vo_elevenlabs.py <episode-dir> [--voice ID] [--model eleven_v4] [--lang ml]
Voice, when --voice is not given: <episode>/status.json "voice".id (set per episode in the dashboard)
→ ROOT/settings.json "voice".id (channel default) → a built-in voice. With settings.json "use_default_voice" false the
last two are never used: "NARRATOR" in <episode>/voices.json → an approved cast voice → a Voice Library search.
A voice ElevenLabs refuses (deleted, no access, not on this plan) is replaced by the next fitting one
(tools/voices.py candidates()); the refused call costs nothing. The swap is kept in data/vo-meta.json "replaced", and in
the episode's voices.json for a character. Any other error (credits, key, rate limit, text) stops the tool as before.
With --lang en the keys are "voice_en" instead (founder's English clone).
reads  <episode-dir>/vo.txt   (script; [audio tags] direct the read and are not spoken)
writes <episode-dir>/assets/audio/vo.mp3, <episode-dir>/data/words.json, <episode-dir>/data/vo-meta.json
Several voices (founder, 18 Nov 2026): a line in vo.txt that starts with `@NAME:` is spoken by that character, with the
voice from <episode-dir>/voices.json ({"NAME": "CAST_ROLE" or "voice_id", ...}); a role is looked up in the channel's
cast (brand/voices.json, tools/voices.py), and a name with no entry that is itself a cast role uses that role. Lines
without a tag, and names with no voice, use the narrator voice above. Each run of lines by one speaker is one API call; the parts are joined with ffmpeg
and the word timings shifted, so captions work the same. No `@NAME:` line = one call, exactly as before.
The API key comes from .env (ELEVENLABS_API_KEY), never from code.
"""
import argparse, base64, json, pathlib, re, subprocess, tempfile


from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash, episode  # noqa: F401
load_env()  # before the SDK import: it reads ELEVENLABS_API_KEY at import time

from elevenlabs import ElevenLabs, VoiceSettings  # noqa: E402


def words_from_alignment(al):
    """Group character timings into words; drop [tag] text and pure punctuation."""
    words, cur, start, end, depth = [], "", None, None, 0
    for ch, s, e in zip(al.characters, al.character_start_times_seconds, al.character_end_times_seconds):
        if ch == "[":
            depth += 1
        if depth or ch.isspace():
            if cur.strip(" .,…?!"):
                words.append({"w": cur, "start": round(start, 3), "end": round(end, 3)})
            cur, start = "", None
        else:
            if start is None:
                start = s
            cur, end = cur + ch, e
        if ch == "]":
            depth = max(0, depth - 1)
    if cur.strip(" .,…?!"):
        words.append({"w": cur, "start": round(start, 3), "end": round(end, 3)})
    return words


def resolve_voice(ep, lang=None):
    """The narrator's voice id, or None when the default voice is off and none is chosen yet (tools/voices.py)."""
    import voices
    if lang == "en":
        for f in (ep / "status.json", ROOT / "settings.json"):
            vid = (voices.read_obj(f).get("voice_en") or {}).get("id")
            if vid:
                return vid
        return voices.BUILTIN_VOICE if voices.use_default() else None
    return voices.narrator(ep)["id"]


NOT_THE_VOICE = {"invalid_voice_settings", "insufficient_credits", "quota_exceeded", "invalid_api_key", "missing_api_key",
                 "unauthorized", "detected_unusual_activity", "missing_permissions", "insufficient_permissions", "model_access_denied",
                 "model_not_found", "unsupported_model", "text_too_long"}
VOICE_CODES = {"voice_not_found", "voice_access_denied", "invalid_voice_id"}


def voice_refused(e):
    """The reason, when an ElevenLabs error means this voice cannot be used; None for every other error."""
    if e.status_code not in (400, 401, 402, 403, 404):
        return None
    d = e.body.get("detail") if isinstance(e.body, dict) else None
    d = d if isinstance(d, dict) else {"message": str(d or e.body or "")}
    codes, msg = {str(d.get("code") or ""), str(d.get("status") or "")}, str(d.get("message") or "")
    if codes & VOICE_CODES:
        return msg or "voice not available"
    if codes & NOT_THE_VOICE:
        return None
    return msg if re.search(r"\bvoices?\b", msg, re.I) else None   # e.g. library voices on the free plan


class Reader:
    """Speaks text; when a voice is refused, moves on to the next fitting one and stays with it."""

    def __init__(self, ep, say, narrator, voices):
        self.ep, self.say, self.narrator, self.voices = ep, say, narrator, voices
        self.now, self.worked, self.refused, self.replaced = {}, set(), set(), []

    def owners(self, vid):
        return ([None] if vid == self.narrator else []) + [n for n, v in self.voices.items() if v == vid]

    def speak(self, vid, body):
        import voices as V
        from elevenlabs.core.api_error import ApiError
        cur, options, why, pick = self.now.get(vid, vid), None, "no narrator chosen", None
        while True:
            if cur:
                try:
                    r = self.say(cur, body)
                except ApiError as e:
                    why = voice_refused(e)
                    if why is None or cur in self.worked:    # not the voice's fault, or it already read earlier lines
                        raise
                    self.refused.add(cur)
                    print(f"voice {cur} is not available: {why}", flush=True)
                else:
                    self.worked.add(cur)
                    self.now[vid] = cur
                    if pick:
                        self.replaced.append({"who": self.owners(vid), "from": vid, "to": cur, "name": pick["name"],
                                              "role": pick["role"], "source": pick["from"], "why": why0})
                    return r
            if options is None:
                who, why0 = self.owners(vid)[0], why
                role = None if who is None else V.resolve(self.ep).get(who, {}).get("role") or who
                like = V.traits(vid, role) if vid else {}
                if who and not like.get("gender"):
                    print(f"WARNING: gender of {who}'s voice is unknown; check that the replacement fits", flush=True)
                busy = {self.narrator, *self.voices.values(), *self.now.values()} - {None}
                options = V.candidates(self.ep, who, like, busy | self.refused)
            pick = next(options, None)
            if not pick:
                raise SystemExit("no usable voice found: approve a cast voice or set one for this episode "
                                 "(Voice and build tab). Last answer from ElevenLabs: " + str(why))
            cur = pick["id"]
            print(f"{'narrator' if who is None else who}: trying {pick['name'] or cur} ({cur}, {pick['from']})", flush=True)


SPEAKER = re.compile(r"^@([A-Za-z0-9_ -]+):\s*(.*)$")


def split_speakers(text, voices, narrator):
    """vo.txt -> [(voice_id, text)], merging neighbouring lines spoken by the same voice."""
    if not any(SPEAKER.match(line.strip()) for line in text.splitlines()):
        return [(narrator, text)]  # single voice: the script goes out untouched, as before
    parts = []
    for line in text.splitlines():
        if not line.strip():
            continue
        m = SPEAKER.match(line.strip())
        vid, body = (voices.get(m.group(1).strip().upper(), narrator), m.group(2)) if m else (narrator, line.strip())
        if parts and parts[-1][0] == vid:
            parts[-1] = (vid, parts[-1][1] + "\n" + body)
        else:
            parts.append((vid, body))
    return parts


def mp3_seconds(path):
    r = subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--voice", default=None)
    ap.add_argument("--model", default="eleven_v4")
    ap.add_argument("--lang", default=None, help="language code; default: the channel's (channel.json language_code)")
    ap.add_argument("--stability", type=float, default=0.5)
    a = ap.parse_args()

    ep = episode(a.episode)
    from _paths import channel_info
    ch_lang = channel_info().get("language_code") or None
    second = a.lang if a.lang and a.lang != ch_lang else None            # a second-language take uses its own voice key
    a.lang = a.lang or ch_lang                                           # None: the voice service detects the language
    a.voice = a.voice or resolve_voice(ep, second)
    text = (ep / "vo.txt").read_text().strip()
    from voices import resolve, set_episode_voice, use_default   # voices.json maps a character to a cast role (brand/voices.json) or a voice id
    voices = {name: r["voice"] for name, r in resolve(ep).items() if r["voice"]}
    parts = split_speakers(text, voices, a.voice)
    (ep / "assets/audio").mkdir(parents=True, exist_ok=True)
    (ep / "data").mkdir(parents=True, exist_ok=True)
    client, words, files, offset = ElevenLabs(), [], [], 0.0

    def say(vid, body):
        return client.text_to_speech.convert_with_timestamps(
            voice_id=vid, text=body, model_id=a.model, language_code=a.lang,
            voice_settings=VoiceSettings(stability=a.stability, similarity_boost=0.75),
            output_format="mp3_44100_128",
        )

    reader = Reader(ep, say, a.voice, voices)
    with tempfile.TemporaryDirectory() as tmp:
        for i, (vid, body) in enumerate(parts):
            r = reader.speak(vid, body)
            f = pathlib.Path(tmp) / f"part{i:02d}.mp3"
            f.write_bytes(base64.b64decode(r.audio_base_64))
            for w in words_from_alignment(r.normalized_alignment or r.alignment):
                words.append({"w": w["w"], "start": round(w["start"] + offset, 3), "end": round(w["end"] + offset, 3)})
            files.append(f)
            offset += mp3_seconds(f)
        out = ep / "assets/audio/vo.mp3"
        if len(files) == 1:
            out.write_bytes(files[0].read_bytes())
        else:  # decode and join sample-accurately, so the shifted word timings stay true
            cmd = [exe("ffmpeg"), "-y", "-v", "error"]
            for f in files:
                cmd += ["-i", str(f)]
            cmd += ["-filter_complex", "".join(f"[{i}:a]" for i in range(len(files))) + f"concat=n={len(files)}:v=0:a=1",
                    "-ar", "44100", "-b:a", "128k", str(out)]
            subprocess.run(cmd, check=True)
    (ep / "data/words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1))
    for x in reader.replaced:   # keep the choice, so a retake sounds the same and check_sync knows who spoke
        for who in x["who"]:
            if who or (not second and not use_default()):
                set_episode_voice(ep, who or "NARRATOR", x["role"] or x["to"])
    spoken = re.sub(r"\[[^\]]*\]", "", text)
    (ep / "data/vo-meta.json").write_text(json.dumps(
        {"voice": reader.now.get(a.voice, a.voice), "voices": sorted({reader.now[v] for v, _ in parts}),
         "replaced": reader.replaced, "parts": len(parts), "model": a.model, "lang": a.lang, "stability": a.stability,
         "chars_billed_approx": len(text), "spoken_chars": len(spoken.strip()),
         "duration": words[-1]["end"] if words else 0, "words": len(words)}, indent=1))
    print(f"vo.mp3 written · {len(words)} words · {words[-1]['end'] if words else 0:.1f}s · ~{len(text)} chars")


if __name__ == "__main__":
    main()
