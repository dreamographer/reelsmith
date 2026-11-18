"""Sound-effects step: ElevenLabs text-to-sound for each entry in <episode>/data/sfx.json.

usage: python tools/sfx_elevenlabs.py <episode-dir> [--refetch id,id]
writes <episode-dir>/assets/sfx/<id>.mp3 (skips files that already exist, so re-runs cost nothing)
"""
import argparse, json, pathlib


from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash, episode  # noqa: F401
load_env()  # before the SDK import: it reads ELEVENLABS_API_KEY at import time

from elevenlabs import ElevenLabs  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("episode")
ap.add_argument("--refetch", default="")
a = ap.parse_args()
ep = episode(a.episode)
out = ep / "assets/sfx"
out.mkdir(parents=True, exist_ok=True)
refetch = set(filter(None, a.refetch.split(",")))
client = ElevenLabs()
for s in json.loads((ep / "data/sfx.json").read_text()):
    f = out / f"{s['id']}.mp3"
    if f.exists() and s["id"] not in refetch:
        continue
    audio = client.text_to_sound_effects.convert(
        text=s["text"], duration_seconds=s["dur"], loop=s.get("loop", False),
        prompt_influence=0.5, output_format="mp3_44100_128")
    f.write_bytes(b"".join(audio))
    print(f"{s['id']:<8} {s['dur']:>5}s  {f.stat().st_size // 1024} KB")
