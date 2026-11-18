"""Append one line to an approved voiceover without re-recording the rest.

usage: python tools/vo_append.py <episode-dir> [--file cta.txt] [--gap 0.7]
Voices <episode>/<file> with the same voice/model as data/vo-meta.json, passing the end of vo.txt as
previous_text so the line continues the read instead of starting cold. Appends it to assets/audio/vo.mp3
after a short gap and adds its word timings (offset) to data/words.json. Keeps the original take as
assets/audio/vo-main.mp3 / data/words-main.json, so re-running replaces the appended line instead of stacking.
"""
import argparse, base64, json, pathlib, re, shutil, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash, episode  # noqa: F401
load_env()  # before the SDK import: it reads ELEVENLABS_API_KEY at import time

from elevenlabs import ElevenLabs, VoiceSettings  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("episode")
ap.add_argument("--file", default="cta.txt")
ap.add_argument("--gap", type=float, default=0.7)
a = ap.parse_args()
ep = episode(a.episode)
au, da = ep / "assets/audio", ep / "data"
if not (au / "vo-main.mp3").exists():
    shutil.copy(au / "vo.mp3", au / "vo-main.mp3")
    shutil.copy(da / "words.json", da / "words-main.json")
meta = json.loads((da / "vo-meta.json").read_text())
words = json.loads((da / "words-main.json").read_text())
text = (ep / a.file).read_text().strip()
prev = re.sub(r"\[[^\]]*\]", "", (ep / "vo.txt").read_text()).strip()[-400:]

r = ElevenLabs().text_to_speech.convert_with_timestamps(
    voice_id=meta["voice"], text=text, model_id=meta["model"], language_code=meta["lang"], previous_text=prev,
    voice_settings=VoiceSettings(stability=meta["stability"], similarity_boost=0.75), output_format="mp3_44100_128")
(au / "cta.mp3").write_bytes(base64.b64decode(r.audio_base_64))

# reuse the word grouping from the main VO tool
src = (ENGINE / "tools/vo_elevenlabs.py").read_text()
ns = {}
exec(src[src.index("def words_from_alignment"):src.index("def main")], ns)
cta_words = ns["words_from_alignment"](r.normalized_alignment or r.alignment)

main_len = float(subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(au / "vo-main.mp3")],
                                capture_output=True, text=True, check=True).stdout)
off = main_len + a.gap
subprocess.run([exe("ffmpeg"), "-y", "-loglevel", "error", "-i", str(au / "vo-main.mp3"), "-i", str(au / "cta.mp3"), "-filter_complex",
                f"[0:a]apad=pad_dur={a.gap}[a0];[a0][1:a]concat=n=2:v=0:a=1[o]", "-map", "[o]", "-b:a", "192k", str(au / "vo.mp3")], check=True)
for w in cta_words:
    words.append({"w": w["w"], "start": round(w["start"] + off, 3), "end": round(w["end"] + off, 3), "cta": True})
(da / "words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1))
print(f"appended {len(cta_words)} words at {off:.2f}s · voice ends {words[-1]['end']:.1f}s · ~{len(text)} chars")
