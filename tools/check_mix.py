"""Mix check: is the background (music + effects) clearly under the voice? Measured, not guessed.

usage: python tools/check_mix.py <episode-dir> [--min-gap 15] [--max-bed -30]
reads  <episode>/assets/audio/vo.mp3, <episode>/assets/audio/mix.wav (music + sfx bed from tools/build.py), data/words.json
Measures momentary loudness (ffmpeg ebur128, 400 ms windows every 100 ms) and compares, inside speech windows,
the median voice loudness with the median bed loudness. Also checks the bed when nobody is talking.
Rules (founder, 5 Nov 2026: calm slow ambient, never louder than the voice):
  - during speech the bed must sit at least --min-gap LU (default 15) under the voice
  - with no speech, the bed's median must stay at or below --max-bed LUFS (default -30)
Prints a verdict, the numbers, and a volume factor to apply to the music if it fails. Exit 0 = PASS, 1 = NEEDS FIX.
"""
from _paths import episode, exe
import argparse, json, pathlib, re, statistics, subprocess, sys


def momentary(path):
    r = subprocess.run([exe("ffmpeg"), "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    out = []
    for m in re.finditer(r"t:\s*([\d.]+)\s+TARGET.*?M:\s*(-?[\d.]+|-inf)", r.stderr):
        t, v = float(m.group(1)), m.group(2)
        out.append((t, -120.0 if v == "-inf" else float(v)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--min-gap", type=float, default=15.0)
    ap.add_argument("--max-bed", type=float, default=-30.0)
    a = ap.parse_args()
    ep = episode(a.episode)
    vo, bed = ep / "assets/audio/vo.mp3", ep / "assets/audio/mix.wav"
    for f in (vo, bed):
        if not f.is_file():
            sys.exit(f"missing {f} (run the voice step and tools/build.py first)")
    words = json.loads((ep / "data/words.json").read_text())
    spans = [(w["start"], w["end"]) for w in words]

    def speaking(t):
        return any(s - 0.1 <= t <= e + 0.1 for s, e in spans)

    v, b = dict(momentary(vo)), momentary(bed)
    sp_v = [v[t] for t, _ in b if speaking(t) and t in v and v[t] > -70]
    sp_b = [x for t, x in b if speaking(t) and x > -90]
    quiet_b = [x for t, x in b if not speaking(t) and x > -90]
    if not sp_v or not sp_b:
        sys.exit("could not measure (silent files?)")
    voice_med, bed_med = statistics.median(sp_v), statistics.median(sp_b)
    gap = voice_med - bed_med
    quiet_med = statistics.median(quiet_b) if quiet_b else None
    ok_gap, ok_quiet = gap >= a.min_gap, (quiet_med is None or quiet_med <= a.max_bed)
    verdict = "PASS" if ok_gap and ok_quiet else "NEEDS FIX"
    need = max(a.min_gap - gap, (quiet_med - a.max_bed) if quiet_med is not None else 0, 0)
    print(json.dumps({
        "verdict": verdict,
        "voice_median_lufs_during_speech": round(voice_med, 1),
        "bed_median_lufs_during_speech": round(bed_med, 1),
        "gap_lu": round(gap, 1), "min_gap_lu": a.min_gap,
        "bed_median_lufs_no_speech": None if quiet_med is None else round(quiet_med, 1), "max_bed_lufs": a.max_bed,
        "suggested_music_volume_factor": round(10 ** (-(need + 1) / 20), 3) if need > 0 else 1.0,
        "note": "multiply the music volume in tools/build.py by the factor (sound effects too if they are what is loud), rebuild, re-check",
    }, indent=1))
    sys.exit(0 if verdict == "PASS" else 1)


main()
