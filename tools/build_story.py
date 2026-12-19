"""Story build for any channel's episode: motion clips timed to the narration + soft story captions + the episode's music bed
(chosen from the channel's own library or found on the web by tools/music.py auto; never another channel's).

usage: python tools/build_story.py eNNN-slug
inputs : assets/clips/cNN.mp4 (one per scene, storyboard/scenes.json order), assets/audio/vo.mp3, data/words.json,
         vo.txt (one scene per line), assets/sfx/music.mp3
outputs: assets/bg.mp4 (silent, scenes cut to the voice with 0.5 s dissolves), assets/audio/mix.wav (music bed,
         ducked under the voice), compositions/captions.html, index.html
Scene i starts 0.25 s before the first word of vo.txt line i; the last scene holds 2.5 s after the voice ends.
Clips shorter than their scene are slowed (max 1.6x) and then hold their last frame.
"""
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys

from _paths import CHANNEL, brand, channel_info, exe, h264, own

ROOT = CHANNEL / sys.argv[1]
# caption font: the channel's (settings.json captions.font), else by its language; it was Malayalam for every channel
_CAP = (json.loads((CHANNEL / "settings.json").read_text()).get("captions") or {}) if (CHANNEL / "settings.json").exists() else {}
CAP_FONT = _CAP.get("font") or {"Malayalam": "NotoSansMalayalam.ttf"}.get(channel_info().get("language", ""), "Montserrat.ttf")
CAP_ACCENT = _CAP.get("accent", "#f6c45a")
SCENES = json.loads((ROOT / "storyboard/scenes.json").read_text())
W, H, FPS, XF = 1080, 1920, 30, 0.5
words = json.loads((ROOT / "data/words.json").read_text())
# the spoken text of each line: no [audio tags], no "@NAME:" speaker tag (it is not spoken, and counting it as a word
# pushed every later scene cut one word late per character line)
lines = [re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", "", re.sub(r"^\s*@[A-Za-z0-9_ -]+:", "", l))).strip()
         for l in (ROOT / "vo.txt").read_text().splitlines() if l.strip()]


def spoken_words(line):
    """Words the voice timings hold for a line: tokens with a letter or digit (a lone dash or dot is not timed)."""
    return sum(1 for t in line.split() if re.search(r"\w", t))
vo_end = words[-1]["end"]
# the channel's own "follow" end credit (channels/<slug>/brand/endcredit), unless topic.json says "end_credit": false
# or the reel has a cta.txt. A channel without one gets no credit (never another channel's)
CREDIT = own("endcredit/assets/audio/vo.mp3")
TOPIC = json.loads((ROOT / "topic.json").read_text()) if (ROOT / "topic.json").exists() else {}
use_credit = CREDIT.exists() and TOPIC.get("end_credit", True) and not (ROOT / "cta.txt").exists()
if use_credit:
    c_dur = float(subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(CREDIT)],
                                 capture_output=True, text=True).stdout)
    C0 = round(vo_end + 0.6, 2)
    END = round(C0 + c_dur + 1.2, 2)
    (ROOT / "data/endcredit.json").write_text(json.dumps({"start": C0, "dur": round(c_dur, 2), "audio": str(CREDIT)}))
else:
    END = round(vo_end + 2.5, 2)
    (ROOT / "data/endcredit.json").unlink(missing_ok=True)

if len(lines) != len(SCENES):
    sys.exit(f"vo.txt has {len(lines)} lines but storyboard has {len(SCENES)} scenes: one line per scene")
# scene boundaries from word counts per line
starts, k = [], 0
for ln in lines:
    starts.append(max(0.0, words[k]["start"] - 0.25) if k < len(words) else vo_end)
    k += spoken_words(ln)
if k != len(words):
    print(f"WARNING: vo.txt has {k} spoken words but the recording has {len(words)}: scene cuts may be off (record again)")
starts[0] = 0.0
bounds = [(starts[i], starts[i + 1] if i + 1 < len(starts) else END) for i in range(len(starts))]

# ---------- background video ----------
BG = ROOT / "assets/bg.mp4"
clips_mtime = max(p.stat().st_mtime for p in (ROOT / "assets/clips").glob("c*.mp4"))
REBUILD_BG = not BG.exists() or BG.stat().st_mtime < clips_mtime or (ROOT / "vo.txt").stat().st_mtime > BG.stat().st_mtime
try:  # the cuts moved since bg.mp4 was made (or it predates data/timeline.json): make it again
    _old = [s["start"] for s in json.loads((ROOT / "data/timeline.json").read_text())["scenes"]] + [json.loads((ROOT / "data/timeline.json").read_text())["end"]]
    REBUILD_BG = REBUILD_BG or any(abs(x - y) > 0.01 for x, y in zip(_old, [a for a, _ in bounds] + [END])) or len(_old) != len(bounds) + 1
except (OSError, ValueError, KeyError):
    REBUILD_BG = True
seg_dir = ROOT / "assets/segs"
seg_dir.mkdir(parents=True, exist_ok=True)
segs = []
for i, (a, b) in (enumerate(bounds, start=1) if REBUILD_BG else []):
    need = (b - a) + (XF if i < len(bounds) else 0)  # overlap for the dissolve into the next scene
    src = ROOT / SCENES[i - 1].get("clip", f"assets/clips/c{i:02d}.mp4")
    dur = float(subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                               capture_output=True, text=True).stdout)
    slow = min(1.6, max(1.0, need / dur))
    out = seg_dir / f"s{i:02d}.mp4"
    vf = (f"setpts={slow:.4f}*PTS,fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:in_range=auto:out_range=tv,crop={W}:{H},"
          f"tpad=stop_mode=clone:stop_duration={max(0, need - dur * slow) + 0.1:.2f},trim=0:{need:.3f},setpts=PTS-STARTPTS,format=yuv420p")
    subprocess.run([exe("ffmpeg"), "-y", "-loglevel", "error", "-i", str(src), "-vf", vf, "-an", *h264("20M"),
                    "-color_range", "1", "-colorspace", "1", "-color_primaries", "1", "-color_trc", "1", str(out)], check=True)
    segs.append((out, need))
cmd, fc, last, t = [exe("ffmpeg"), "-y", "-loglevel", "error"], [], "[0:v]", 0.0
for s, _ in segs:
    cmd += ["-i", str(s)]
for i in range(1, len(segs)):
    t += segs[i - 1][1] - XF
    fc.append(f"{last}[{i}:v]xfade=transition=fade:duration={XF}:offset={t:.3f}[x{i}]")
    last = f"[x{i}]"
if REBUILD_BG:
  subprocess.run(cmd + ["-filter_complex", ";".join(fc), "-map", last, "-t", str(END), "-r", str(FPS), *h264("20M"),
                      "-pix_fmt", "yuv420p", "-color_range", "1", "-colorspace", "1", "-color_primaries", "1", "-color_trc", "1",
                      str(ROOT / "assets/bg.mp4")], check=True)
shutil.rmtree(seg_dir, ignore_errors=True)

# ---------- audio bed: music (ducked hard) + scene sound effects (ducked lightly) ----------
MUSIC_GAIN = 0.30  # lower if tools/check_mix.py says NEEDS FIX
SFX_GAIN = 0.55    # scales every scene effect's own "gain"; keep the voice ≥15 LU above the bed during speech
fx = []  # (file, start, dur, gain) from storyboard/scenes.json "sfx" (fetched by tools/scene_sfx.py)
for i, sc in enumerate(SCENES):
    for e in sc.get("sfx") or []:
        f = ROOT / e.get("file", f"assets/sfx/{e.get('id')}.mp3")
        if f.exists() and i < len(bounds):
            t0 = bounds[i][0] + float(e.get("at", 0))
            fx.append((f, t0, min(float(e.get("dur", 3)), END - t0), float(e.get("gain", 0.4)) * SFX_GAIN))
fx = [x for x in fx if x[2] > 0.2]
MUSIC = ROOT / "assets/sfx/music.mp3"
if not MUSIC.exists():  # no bed chosen yet: pick one from THIS channel's library, or find one on the web (tools/music.py)
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("music.py")), "auto", str(ROOT)])
if MUSIC.exists():
    music_in = ["-stream_loop", "-1", "-i", str(MUSIC)]
    try:  # this episode's level for its bed (data/music.json "gain", from the library or check_mix's suggested factor)
        MUSIC_GAIN *= float(json.loads((ROOT / "data/music.json").read_text()).get("gain") or 1)
    except (OSError, ValueError, TypeError):
        pass
else:  # never another channel's music: build without a bed and say so
    print("WARNING: no music bed for this episode (see above); the reel is built with no music")
    (ROOT / "data/music.json").unlink(missing_ok=True)
    music_in = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
cmd = [exe("ffmpeg"), "-y", "-loglevel", "error", *music_in,
       "-i", str(ROOT / "assets/audio/vo.mp3"), "-i", str(CREDIT if use_credit else ROOT / "assets/audio/vo.mp3")]
for f, *_ in fx:
    cmd += ["-i", str(f)]
fc = [f"[0:a]atrim=0:{END},afade=t=in:d=1.5,afade=t=out:st={END - 3}:d=3,volume={MUSIC_GAIN}[m]",
      (f"[2:a]adelay={int(C0 * 1000)}:all=1[cr];[1:a][cr]amix=inputs=2:normalize=0:duration=longest,apad=whole_dur={END}[k0]" if use_credit
       else f"[1:a]apad=whole_dur={END}[k0]"),
      "[k0]asplit=2[k1][k2]", "[m][k1]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=800[md]"]
if fx:
    for j, (f, t0, dur, g) in enumerate(fx):
        fc.append(f"[{j + 3}:a]atrim=0:{dur:.2f},afade=t=in:d=0.05,afade=t=out:st={max(0.0, dur - 0.6):.2f}:d=0.6,"
                  f"volume={g:.2f},adelay={int(t0 * 1000)}:all=1,aformat=sample_rates=44100:channel_layouts=stereo[f{j}]")
    fc.append("".join(f"[f{j}]" for j in range(len(fx))) + f"amix=inputs={len(fx)}:normalize=0:duration=longest,apad=whole_dur={END},atrim=0:{END}[fxall]")
    fc.append("[fxall][k2]sidechaincompress=threshold=0.03:ratio=2.5:attack=40:release=600[fxd]")
    fc.append(f"[md][fxd]amix=inputs=2:normalize=0:duration=first,apad=whole_dur={END}[out]")
else:
    fc.append(f"[k2]anullsink;[md]apad=whole_dur={END}[out]")
subprocess.run(cmd + ["-filter_complex", ";".join(fc), "-map", "[out]", "-ar", "44100", "-ac", "2", str(ROOT / "assets/audio/mix.wav")], check=True)
print(f"mix: music + {len(fx)} scene sound effects")

# ---------- captions: story style, phrase groups, dialogue in gold ----------
groups, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) >= 4 or re.search(r"[.?!,:\"]$", w["w"]):
        groups.append(cur)
        cur = []
if cur:
    groups.append(cur)
quote, rows = False, []
for gi, g in enumerate(groups):
    g0 = g[0]["start"]
    g1 = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g[-1]["end"] + 0.4
    spans = []
    for w in g:
        opens = w["w"].startswith('"')
        q = quote or opens
        if w["w"].count('"') % 2 == 1:
            quote = not quote
        spans.append(f'<span class="cw{" q" if q else ""}">{html.escape(w["w"].replace(chr(34), ""))}</span>')
    rows.append(f'    <div id="cg-{gi}" class="cg clip" data-start="{g0:.3f}" data-duration="{g1 - g0:.3f}" data-track-index="{gi % 2}">{" ".join(spans)}</div>')
cap_html = f'''<template>
  <style>
    @font-face {{ font-family:'Noto Sans Malayalam'; src:url('assets/fonts/{CAP_FONT}') format('truetype'); font-weight:100 900; }}
    #root {{ position:absolute; inset:0; }}
    .cg {{ position:absolute; left:70px; width:940px; top:1420px; text-align:center; line-height:1.45;
      font-family:'Noto Sans Malayalam'; font-weight:600; font-size:52px; color:#fff8ec;
      text-shadow:0 2px 3px rgba(0,0,0,.85), 0 0 22px rgba(0,0,0,.65), 0 0 46px rgba(0,0,0,.4); }}
    .cw {{ display:inline-block; margin:0 6px; }}
    .q {{ color:{CAP_ACCENT}; }}
  </style>
  <div id="root" data-composition-id="captions" data-width="{W}" data-height="{H}">
{chr(10).join(rows)}
  </div>
  <script>
    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});
    document.querySelectorAll('#root .cg').forEach(el => {{
      const s = parseFloat(el.dataset.start);
      tl.fromTo(el, {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.28, ease: 'power2.out' }}, s);
    }});
    window.__timelines["captions"] = tl;
  </script>
</template>
'''
index_html = f'''<!doctype html>
<html lang="ml">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin:0; padding:0; box-sizing:border-box; }}
      html, body {{ width:{W}px; height:{H}px; overflow:hidden; background:#000; }}
      #root {{ position:relative; width:{W}px; height:{H}px; }}
      #bg {{ position:absolute; inset:0; width:{W}px; height:{H}px; object-fit:cover; }}
      #shade {{ position:absolute; left:0; right:0; bottom:0; height:760px; z-index:2;
        background:linear-gradient(to bottom, rgba(0,0,0,0), rgba(0,0,0,.42) 55%, rgba(0,0,0,.6)); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{END}" data-width="{W}" data-height="{H}">
      <video id="bg" class="clip" data-start="0" data-duration="{END}" data-track-index="1" muted playsinline src="assets/bg.mp4" style="z-index:1"></video>
      <div id="shade" class="clip" data-start="0" data-duration="{END}" data-track-index="2"></div>
      <div id="captions" data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0" data-duration="{END}" data-track-index="3" data-track-kind="captions" data-width="{W}" data-height="{H}" style="z-index:3"></div>
      <audio id="vo" class="clip" data-start="0" data-track-index="4" data-volume="1" src="assets/audio/vo.mp3"></audio>
      <audio id="mix" class="clip" data-start="0" data-duration="{END}" data-track-index="5" data-volume="1" src="assets/audio/mix.wav"></audio>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
'''
(ROOT / "compositions").mkdir(exist_ok=True)
(ROOT / "compositions/captions.html").write_text(cap_html)
(ROOT / "index.html").write_text(index_html)
font = ROOT / "assets/fonts" / CAP_FONT
if not font.exists():
    font.parent.mkdir(parents=True, exist_ok=True)
    font.write_bytes(brand("fonts/" + CAP_FONT).read_bytes())
HF_CONFIG = {"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
             "registry": "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry",
             "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
             "media": {"autoProxy": True}}
HF = "npx --yes hyperframes@0.9.12"
PKG = {"name": ROOT.name, "private": True, "type": "module",
       "scripts": {"dev": f"{HF} preview"} | {k: f"{HF} {k}" for k in ("check", "render", "publish")},
       "devDependencies": {"puppeteer-core": "^24.43.1"}}
for f, d in (("hyperframes.json", HF_CONFIG), ("package.json", PKG)):
    if not (ROOT / f).exists():
        (ROOT / f).write_text(json.dumps(d, indent=2) + "\n")
if not (ROOT / "meta.json").exists():
    (ROOT / "meta.json").write_text(json.dumps({"id": ROOT.name, "name": ROOT.name}))
(ROOT / "data/timeline.json").write_text(json.dumps(  # what tools/check_sync.py holds the render to
    {"end": END, "vo_end": vo_end, "fps": FPS, "xfade": XF,
     "scenes": [{"n": i + 1, "start": round(a, 3), "end": round(b, 3), "line": lines[i]} for i, (a, b) in enumerate(bounds)]},
    ensure_ascii=False, indent=1))
print(f"built: {len(bounds)} scenes · {len(groups)} caption groups · {END} s")
print("scene starts:", ", ".join(f"{a:.1f}" for a, _ in bounds))
