"""Voiceover step: ElevenLabs TTS with character timestamps -> mp3 + word timings for karaoke captions.

usage: python tools/vo_elevenlabs.py <episode-dir> [--voice ID] [--model eleven_v4] [--lang ml]
Voice, when --voice is not given: <episode>/status.json "voice".id (set per episode in the dashboard)
→ ROOT/settings.json "voice".id (channel default) → pNInz6obpgDQGcFmaJgB.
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


DEFAULT_VOICE = "pNInz6obpgDQGcFmaJgB"


def resolve_voice(ep, lang=None):
    """Episode override (status.json) → channel default (settings.json) → built-in default, per language."""
    key = "voice_en" if lang == "en" else "voice"
    for f in (ep / "status.json", ROOT / "settings.json"):
        try:
            vid = (json.loads(f.read_text()).get(key) or {}).get("id")
        except (OSError, ValueError):
            vid = None
        if vid:
            return vid
    return DEFAULT_VOICE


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
    from voices import resolve   # voices.json maps a character to a cast role (brand/voices.json) or a voice id
    voices = {name: r["voice"] for name, r in resolve(ep).items() if r["voice"]}
    parts = split_speakers(text, voices, a.voice)
    (ep / "assets/audio").mkdir(parents=True, exist_ok=True)
    (ep / "data").mkdir(parents=True, exist_ok=True)
    client, words, files, offset = ElevenLabs(), [], [], 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for i, (vid, body) in enumerate(parts):
            r = client.text_to_speech.convert_with_timestamps(
                voice_id=vid, text=body, model_id=a.model, language_code=a.lang,
                voice_settings=VoiceSettings(stability=a.stability, similarity_boost=0.75),
                output_format="mp3_44100_128",
            )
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
    spoken = re.sub(r"\[[^\]]*\]", "", text)
    (ep / "data/vo-meta.json").write_text(json.dumps(
        {"voice": a.voice, "voices": sorted({v for v, _ in parts}), "parts": len(parts), "model": a.model, "lang": a.lang, "stability": a.stability,
         "chars_billed_approx": len(text), "spoken_chars": len(spoken.strip()),
         "duration": words[-1]["end"] if words else 0, "words": len(words)}, indent=1))
    print(f"vo.mp3 written · {len(words)} words · {words[-1]['end'] if words else 0:.1f}s · ~{len(text)} chars")


main()
