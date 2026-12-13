"""Sync check for a rendered reel: the sound and the picture line up, and what is heard belongs to what is seen.

usage: python reel.py check_sync <episode> [video.mp4]      (default: the episode's final video, else the newest render)

Run after every render (the dashboard's produce and render jobs do). Free: nothing is uploaded or generated.
Checks, each PASS / FAIL:
  fresh      the render is newer than its build, and the build newer than the voice (a re-recorded voice with an old
             build means the cuts and captions follow the old voice)
  voices     every @NAME: line was recorded with the voice it is mapped to now, and every name has one
  streams    one video and one audio stream, same length (within 0.1 s), as long as the build's timeline, 30 fps
  voice-sync the narration in the render sits where it was recorded (cross-correlation against assets/audio/vo.mp3 at
             the start, middle and end: offset under 45 ms, and no drift between them)
  picture    the picture in the render sits where it was built (frames compared with assets/bg.mp4 around three scene
             cuts: offset at most one frame)
  scenes     every scene's narration line starts inside that scene (data/timeline.json against data/words.json), so
             each picture is on screen while its own line is spoken
  captions   the word timings fit the voice and the video
Writes data/sync-check.json, and data/sync-sheet.jpg: one frame from the middle of every scene with the English of
its line under it. Look at the sheet: each frame must show what its line says (this is judged by eye, not by code).
Exit 1 when any check fails.
"""
import json
import pathlib
import re
import subprocess
import sys

import numpy as np

from _paths import brand, episode, exe

SR = 8000              # audio rate for the comparison
MAX_LAG = 0.045        # seconds: a bit more than one frame at 30 fps
MAX_DRIFT = 0.040


def probe(f):
    r = subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries",
                        "stream=codec_type,duration,start_time,r_frame_rate,avg_frame_rate:format=duration",
                        "-of", "json", str(f)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def seconds(f):
    return float(probe(f).get("format", {}).get("duration") or 0)


def audio(f, start=0.0, dur=None):
    cmd = [exe("ffmpeg"), "-v", "error", "-ss", f"{start:.3f}", "-i", str(f)]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    raw = subprocess.run(cmd + ["-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32)


def frames(f, start, dur, w=54, h=52):
    """Grey thumbnails of the top 55 % of the frame (captions and the shade sit lower), one per frame."""
    raw = subprocess.run([exe("ffmpeg"), "-v", "error", "-ss", f"{max(0.0, start):.3f}", "-i", str(f), "-t", f"{dur:.3f}",
                          "-vf", f"fps=30,crop=iw:ih*0.55:0:0,scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8).astype(np.float32)
    n = a.size // (w * h)
    a = a[:n * w * h].reshape(n, w * h)
    a = a - a.mean(1, keepdims=True)                       # brightness and contrast do not matter (the shade dims)
    return a / (a.std(1, keepdims=True) + 1e-3)


def lag_of(render, ref):
    """Seconds by which `ref` sits later in `render` (render window is longer by 0.5 s on each side). Peak score 0..1."""
    n = len(render) + len(ref)
    size = 1 << (n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(render, size) * np.conj(np.fft.rfft(ref, size)), size)[:len(render) - len(ref) + 1]
    k = int(np.argmax(c))
    win = render[k:k + len(ref)]
    score = float(c[k] / (np.linalg.norm(win) * np.linalg.norm(ref) + 1e-9))
    return k / SR - 0.5, score


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ep = episode(sys.argv[1])
    st = json.loads((ep / "status.json").read_text()) if (ep / "status.json").exists() else {}
    if len(sys.argv) > 2:
        video = ep / sys.argv[2] if not pathlib.Path(sys.argv[2]).is_absolute() else pathlib.Path(sys.argv[2])
    elif st.get("final_video") and (ep / st["final_video"]).exists():
        video = ep / st["final_video"]
    else:
        vids = sorted(ep.glob(f"{ep.name}-v*-ig.mp4"), key=lambda p: p.stat().st_mtime)
        if not vids:
            sys.exit(f"{ep.name}: no render to check")
        video = vids[-1]
    vo, bg, mix = ep / "assets/audio/vo.mp3", ep / "assets/bg.mp4", ep / "assets/audio/mix.wav"
    words_f, tl_f = ep / "data/words.json", ep / "data/timeline.json"
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:10} {detail}")

    print(f"{ep.name}: {video.name}")
    missing = [p.name for p in (vo, bg, mix, words_f, tl_f) if not p.exists()]
    if missing:
        add("fresh", False, f"missing {', '.join(missing)}: build again (build_story), then render")
        return finish(ep, video, checks)
    mt = lambda p: p.stat().st_mtime  # noqa: E731
    stale = []
    if min(mt(bg), mt(mix), mt(tl_f)) < max(mt(vo), mt(words_f)) - 1:
        stale.append("the voice is newer than the build")
    if mt(video) < max(mt(mix), mt(tl_f)) - 1:
        stale.append("the build is newer than this render")
    add("fresh", not stale, "; ".join(stale) or "render ← build ← voice, in order")

    # voices: each speaker recorded with the voice it is mapped to now
    try:
        from voices import resolve
        sp = resolve(ep)
        meta = json.loads((ep / "data/vo-meta.json").read_text()) if (ep / "data/vo-meta.json").exists() else {}
        rec = set(meta.get("voices") or ([meta["voice"]] if meta.get("voice") else []))
        bad = [f"{n} has no voice" for n, r in sp.items() if not r["voice"]]
        bad += [f"{n} was recorded with another voice" for n, r in sp.items() if r["voice"] and rec and r["voice"] not in rec]
        add("voices", not bad, "; ".join(bad) or (f"{len(sp)} characters, each in its own voice" if sp else "narrator only"))
    except Exception as e:  # the check must not stop the others
        add("voices", False, f"could not read the voice mapping: {e}")

    tl = json.loads(tl_f.read_text())
    pr = probe(video)
    st_v = [s for s in pr.get("streams", []) if s.get("codec_type") == "video"]
    st_a = [s for s in pr.get("streams", []) if s.get("codec_type") == "audio"]
    probs = []
    if len(st_v) != 1 or len(st_a) != 1:
        probs.append(f"{len(st_v)} video and {len(st_a)} audio streams")
    else:
        dv, da = float(st_v[0].get("duration") or 0), float(st_a[0].get("duration") or 0)
        if abs(dv - da) > 0.1:
            probs.append(f"video {dv:.2f} s but audio {da:.2f} s")
        if abs(dv - tl["end"]) > 0.25:
            probs.append(f"video {dv:.2f} s, the build says {tl['end']:.2f} s")
        sv, sa = float(st_v[0].get("start_time") or 0), float(st_a[0].get("start_time") or 0)
        if abs(sv - sa) > 0.02:
            probs.append(f"audio starts {1000 * (sa - sv):+.0f} ms after the video")
        if st_v[0].get("avg_frame_rate") not in ("30/1", st_v[0].get("r_frame_rate")):
            probs.append(f"frame rate {st_v[0].get('avg_frame_rate')}")
    add("streams", not probs, "; ".join(probs) or f"{seconds(video):.2f} s, one video + one audio stream, 30 fps")

    # voice-sync: find the recorded narration inside the render's sound, at three points
    vo_len = seconds(vo)
    lags = []
    for frac in (0.15, 0.5, 0.85):
        t = max(0.6, min(vo_len - 6.6, vo_len * frac - 3))
        if t < 0.6:
            continue
        ref = audio(vo, t, 6.0)
        if np.abs(ref).max() < 200:
            continue
        lag, score = lag_of(audio(video, t - 0.5, 7.0), ref)
        lags.append((round(t, 1), lag, score))
    if not lags:
        add("voice-sync", False, "could not find speech to compare")
    else:
        worst = max(abs(x[1]) for x in lags)
        drift = max(x[1] for x in lags) - min(x[1] for x in lags)
        weak = [x for x in lags if x[2] < 0.25]
        ok = worst <= MAX_LAG and drift <= MAX_DRIFT and not weak
        add("voice-sync", ok, ", ".join(f"{t:.0f}s: {1000 * l:+.0f} ms" for t, l, _ in lags)
            + (f"; drift {1000 * drift:.0f} ms" if drift > MAX_DRIFT else "")
            + ("; the recorded voice is not found in the render's sound" if weak else ""))

    # picture: the render's frames against the built background, around three scene cuts
    cuts = [s["start"] for s in tl["scenes"][1:]]
    picks = [cuts[i] for i in sorted({0, len(cuts) // 2, len(cuts) - 1})] if cuts else []
    offs = []
    for c in picks:
        r = frames(video, c - 0.8, 1.6)
        b = frames(bg, c - 1.0, 2.3)
        if len(r) < 20 or len(b) < len(r) + 12:
            continue
        motion = float(np.abs(np.diff(r, axis=0)).mean())
        if motion < 0.02:
            continue                                        # a still: nothing to line up
        errs = {k - 6: float(np.abs(b[k:k + len(r)] - r).mean()) for k in range(0, min(13, len(b) - len(r) + 1))}
        best = min(errs, key=errs.get)
        offs.append((round(c, 1), best))
    if not offs:
        add("picture", True, "no moving cut to compare (stills); not measured")
    else:
        add("picture", all(abs(o) <= 1 for _, o in offs), ", ".join(f"cut {c:.1f}s: {o:+d} frame(s)" for c, o in offs))

    # scenes: each line is spoken while its own picture is on screen
    words = json.loads(words_f.read_text())
    off_scene, k = [], 0
    for s in tl["scenes"]:
        n = sum(1 for t in re.sub(r"^\s*@[A-Za-z0-9_ -]+:", "", s["line"]).split() if re.search(r"\w", t))
        if k < len(words):
            w0 = words[k]["start"]
            if not (s["start"] - 0.05 <= w0 < s["end"]):
                off_scene.append(f"scene {s['n']} line starts at {w0:.2f}s, outside {s['start']:.2f}-{s['end']:.2f}")
        k += n
    if k != len(words):
        off_scene.append(f"vo.txt has {k} words, the recording {len(words)}: the voice and the script differ (record again)")
    add("scenes", not off_scene, "; ".join(off_scene[:4]) or f"{len(tl['scenes'])} scenes, each line inside its picture")

    cap = []
    if words and words[-1]["end"] > seconds(video):
        cap.append("captions run past the end of the video")
    if words and abs(vo_len - words[-1]["end"]) > 1.5:
        cap.append(f"word timings end at {words[-1]['end']:.1f}s but the voice lasts {vo_len:.1f}s")
    add("captions", not cap, "; ".join(cap) or f"{len(words)} words timed inside the voice")

    sheet(ep, video, tl)
    return finish(ep, video, checks)


def sheet(ep, video, tl):
    """One frame from the middle of each scene, with the English of its line, for checking by eye."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        en = [s.get("en", "") for s in json.loads((ep / "storyboard/scenes.json").read_text())]
    except (OSError, ValueError):
        en = []
    tw, th, cols = 240, 427, 5
    scenes = tl["scenes"]
    rows = (len(scenes) + cols - 1) // cols
    img = Image.new("RGB", (cols * tw, rows * (th + 96)), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(str(brand("fonts/Montserrat.ttf")), 14)
    except OSError:
        font = ImageFont.load_default()
    for i, s in enumerate(scenes):
        t = (s["start"] + s["end"]) / 2
        raw = subprocess.run([exe("ffmpeg"), "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                              "-vf", f"scale={tw}:{th}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        x, y = (i % cols) * tw, (i // cols) * (th + 96)
        if len(raw) == tw * th * 3:
            img.paste(Image.frombytes("RGB", (tw, th), raw), (x, y))
        text, lines, cur = f"{s['n']}. {en[i] if i < len(en) else ''}", [], ""
        for w in text.split():
            if draw.textlength(cur + " " + w, font=font) > tw - 10 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        for j, ln in enumerate(lines[:5]):
            draw.text((x + 5, y + th + 4 + j * 18), ln, fill="black", font=font)
    img.save(ep / "data/sync-sheet.jpg", quality=85)


def finish(ep, video, checks):
    ok = all(c["ok"] for c in checks)
    (ep / "data").mkdir(exist_ok=True)
    (ep / "data/sync-check.json").write_text(json.dumps({"video": video.name, "verdict": "PASS" if ok else "FAIL",
                                                         "checks": checks}, ensure_ascii=False, indent=1))
    print(("PASS" if ok else "FAIL") + (f" · look at {ep.name}/data/sync-sheet.jpg" if (ep / "data/sync-sheet.jpg").exists() else ""))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
