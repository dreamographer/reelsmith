"""Music step: one instrumental bed matched to the topic, via ElevenLabs Music.

usage: python tools/music_elevenlabs.py <episode-dir> [--refetch]
reads  <episode>/data/music.json {"prompt": "...", "seconds": 105}
writes <episode>/assets/sfx/music.mp3 (skipped if it exists, so re-runs cost nothing)
"""
import argparse, json, pathlib


from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash, episode  # noqa: F401
load_env()  # before the SDK import: it reads ELEVENLABS_API_KEY at import time

from elevenlabs import ElevenLabs  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("episode")
ap.add_argument("--refetch", action="store_true")
a = ap.parse_args()
ep = episode(a.episode)
out = ep / "assets/sfx/music.mp3"
if out.exists() and not a.refetch:
    raise SystemExit(f"exists: {out}")
spec = json.loads((ep / "data/music.json").read_text())
audio = ElevenLabs().music.compose(prompt=spec["prompt"], music_length_ms=int(spec["seconds"] * 1000), force_instrumental=True)
out.write_bytes(b"".join(audio))
print(f"music.mp3 · {spec['seconds']}s · {out.stat().st_size // 1024} KB")
