"""Fast final render for storybook (purana) episodes: ~1-2 min instead of a HyperFrames frame-by-frame render.

usage: python tools/fast_render.py eNNN-slug
needs: assets/bg.mp4, assets/audio/vo.mp3, assets/audio/mix.wav, data/words.json (all made by tools/build_story.py)
1. draws each caption group once as a transparent PNG with headless Chrome (correct Malayalam shaping, same style as
   compositions/captions.html: cream text, soft shadow, dialogue in gold) plus the bottom shade,
2. one ffmpeg pass: bg.mp4 + shade + captions (fade in 0.28 s at each group's start) + voice + music bed,
   loudness -14 LUFS, Instagram-ready H.264/AAC.
Captions: one Chrome launch draws all groups on a grid sheet, sliced with Pillow, played as one image-sequence track.
Writes eNNN-slug-vN-ig.mp4 (next free N), sets status final_video, resets video_review to pending, history render:<file>.
"""
import datetime as dt
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from _paths import CHANNEL as TOP, brand, channel_info, chrome, exe, own

EP = sys.argv[1]
ROOT = TOP / EP
CHROME = chrome()
W, H, CAP_Y, CAP_H = 1080, 1920, 1380, 420
IST = dt.datetime.now().astimezone().tzinfo   # this computer's time zone
CAPCFG = (json.loads((TOP / "settings.json").read_text()).get("captions") or {}) if (TOP / "settings.json").exists() else {}
INFO = channel_info()
# default caption font by the channel's language (settings.json captions.font wins); was Malayalam for every channel
DEFAULT_FONT = {"Malayalam": "NotoSansMalayalam.ttf"}.get(INFO.get("language", ""), "Montserrat.ttf")
FONT = brand("fonts/" + CAPCFG.get("font", DEFAULT_FONT)).as_uri()
ACCENT = CAPCFG.get("accent", "#f6c45a")      # highlight + dialogue colour (settings.json captions.accent)
FONT_WEIGHT = CAPCFG.get("weight", 600)
FONT_SIZE = CAPCFG.get("size", 52)
HIGHLIGHT = CAPCFG.get("highlight", True)  # the spoken word lights up in gold, word by word (founder, 17 Nov 2026)
COLS = 8

words = json.loads((ROOT / "data/words.json").read_text())
END = float(subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(ROOT / "assets/bg.mp4")], capture_output=True, text=True).stdout)

# same grouping as tools/build_story.py
groups, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) >= 4 or re.search(r"[.?!,:\"]$", w["w"]):
        groups.append(cur)
        cur = []
if cur:
    groups.append(cur)

CSS = f"""@font-face {{ font-family:'NSM'; src:url('{FONT}'); font-weight:100 900; }}
html,body {{ margin:0; background:transparent; width:{W}px; height:{CAP_H}px; overflow:hidden; }}
.cg {{ position:absolute; left:70px; width:940px; top:40px; text-align:center; line-height:1.45; font-family:'NSM';
  font-weight:600; font-size:52px; color:#fff8ec;
  text-shadow:0 2px 3px rgba(0,0,0,.85), 0 0 22px rgba(0,0,0,.65), 0 0 46px rgba(0,0,0,.4); }}
.cw {{ display:inline-block; margin:0 6px; }} .q {{ color:{ACCENT}; }}"""

tmp = pathlib.Path(tempfile.mkdtemp(prefix="fastrender-"))




def chrome_shot(page_html, out, w, h):
    f = tmp / "sheet.html"
    f.write_text(page_html)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={w},{h}",
                    "--default-background-color=00000000", "--force-device-scale-factor=1", f"--screenshot={out}",
                    f.as_uri()], capture_output=True, timeout=180)
    if not out.exists():
        raise SystemExit("Chrome did not write the caption sheet")


try:
    from PIL import Image
    # 1. every caption group, the shade and the end card on ONE page, ONE Chrome launch (each launch costs ~20 s)
    quote, times, cells, keys = False, [], [], []
    for gi, g in enumerate(groups):
        qflags = []
        for w in g:
            qflags.append(quote or w["w"].startswith('"'))
            if w["w"].count('"') % 2 == 1:
                quote = not quote
        variants = range(len(g)) if HIGHLIGHT else [None]
        for k in variants:
            spans = [f'<span class="cw{" q" if q else ""}{" on" if k == j else ""}">{html.escape(w["w"].replace(chr(34), ""))}</span>'
                     for j, (w, q) in enumerate(zip(g, qflags))]
            cells.append(f'<div class="cg">{" ".join(spans)}</div>')
            keys.append((gi, k))
        g0 = g[0]["start"]
        g1 = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g[-1]["end"] + 0.4
        times.append((g0, g1))
    credit = json.loads((ROOT / "data/endcredit.json").read_text()) if (ROOT / "data/endcredit.json").exists() else None
    style = (f"<!doctype html><meta charset=utf-8><style>"
             f"@font-face{{font-family:'NSM';src:url('{FONT}');font-weight:100 900}}"
             f"@font-face{{font-family:'BB';src:url('{brand('fonts/BebasNeue.ttf').as_uri()}')}}"
             f"html,body{{margin:0;background:transparent;overflow:hidden}}"
             f".cell{{position:absolute;width:{W}px;height:{CAP_H}px}}"
             f".cg{{position:absolute;left:60px;width:960px;top:40px;text-align:center;line-height:1.5;font-family:'NSM';"
             f"font-weight:{FONT_WEIGHT};font-size:{FONT_SIZE}px;color:#fff8ec;text-shadow:0 2px 3px rgba(0,0,0,.85),0 0 22px rgba(0,0,0,.65),0 0 46px rgba(0,0,0,.4)}}"
             f".cw{{display:inline-block;margin:0 4px;padding:0 8px;border-radius:12px}}.q{{color:{ACCENT}}}"
             f".on{{color:#1b1206;background:{ACCENT};text-shadow:none}}"
             f".shade{{position:absolute;left:0;top:0;width:{W}px;height:760px;"
             f"background:linear-gradient(to bottom,rgba(0,0,0,0),rgba(0,0,0,.42) 55%,rgba(0,0,0,.6))}}"
             f".ec{{position:absolute;left:0;top:760px;width:{W}px;height:{H}px;background:rgba(10,6,2,.62)}}"
             f".w{{position:absolute;left:0;right:0;top:760px;text-align:center;color:#fff8ec}}"
             f".ml{{font-family:'NSM';font-weight:700;font-size:88px;color:{ACCENT};text-shadow:0 4px 20px rgba(0,0,0,.6)}}"
             f".f{{font-family:'BB';font-size:64px;letter-spacing:.04em;margin-top:26px}}"
             f".h{{display:inline-block;margin-top:22px;padding:14px 34px;border:3px solid {ACCENT};border-radius:60px;"
             f"font-family:'BB';font-size:56px;color:{ACCENT}}}</style>")
    # caption cells in batches of 64 (8 x 8): small sheets keep memory low on an 8 GB Mac
    BATCH = 64
    for b0 in range(0, len(keys), BATCH):
        part = list(enumerate(keys))[b0:b0 + BATCH]
        rows = (len(part) + COLS - 1) // COLS
        body = "".join(f'<div class="cell" style="left:{(i % COLS) * W}px;top:{(i // COLS) * CAP_H}px">{cells[b0 + i]}</div>'
                       for i in range(len(part)))
        chrome_shot(style + body, tmp / "sheet.png", W * COLS, rows * CAP_H)
        sheet = Image.open(tmp / "sheet.png").convert("RGBA")
        for i, (c, (gi, k)) in enumerate(part):
            x, y = (i % COLS) * W, (i // COLS) * CAP_H
            sheet.crop((x, y, x + W, y + CAP_H)).save(tmp / f"cap{gi:03d}-{'x' if k is None else k}.png")
        sheet.close()
    # shade + end card on one small page
    # end card text: the channel's own (brand/endcard.json, else its name and handle); never another channel's
    ec = {"title": INFO.get("name", ""), "line": "FOLLOW FOR MORE", "handle": INFO.get("handle", "")}
    try:
        ec.update(json.loads(own("endcard.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    esc = lambda t: html.escape(str(t or ""))  # noqa: E731
    endcard = (f'<div class="ec"><div class="w"><div class="ml">{esc(ec["title"])}</div><div class="f">{esc(ec["line"])}</div>'
               f'<div class="h">{esc(str(ec["handle"]).upper())}</div></div></div>') if credit else ""
    chrome_shot(style + '<div class="shade"></div>' + endcard, tmp / "sheet.png", W, 760 + (H if credit else 0))
    sheet = Image.open(tmp / "sheet.png").convert("RGBA")
    sheet.crop((0, 0, W, 760)).save(tmp / "shade.png")
    if credit:
        sheet.crop((0, 760, W, 760 + H)).save(tmp / "endcard.png")
    Image.new("RGBA", (W, CAP_H), (0, 0, 0, 0)).save(tmp / "blank.png")
    print(f"drew {len(keys)} caption images ({len(groups)} lines" + (", word highlight" if HIGHLIGHT else "") + ")"
          + (" + end card" if credit else "") + " in one Chrome pass", flush=True)

    # 2. captions as ONE transparent track: a frame-accurate image sequence of symlinks (the concat demuxer with
    #    still images got pathologically slow past ~20 s: 900 s for 40 s of video)
    fr = tmp / "frames"
    fr.mkdir()
    nframes = int(round(END * 30)) + 1
    gi = 0
    for i in range(nframes):
        t = i / 30
        while gi < len(times) and t >= times[gi][1]:
            gi += 1
        if gi < len(times) and times[gi][0] <= t < times[gi][1]:
            if HIGHLIGHT:
                g = groups[gi]
                k = 0
                for j, w in enumerate(g):  # the word being spoken (last word that has started)
                    if w["start"] <= t:
                        k = j
                src = tmp / f"cap{gi:03d}-{k}.png"
            else:
                src = tmp / f"cap{gi:03d}-x.png"
        else:
            src = tmp / "blank.png"
        (fr / f"{i:05d}.png").symlink_to(src)
    # 3. video in 10 s chunks with the Mac's hardware H.264 encoder (4x faster than libx264, little CPU) (one long pass buffers caption frames in RAM and the Mac swaps: 20+ min), joined
    #    without re-encoding, then the audio added with the video copied
    if __import__("os").environ.get("FAST_DRY"):  # test captions only: no video, status untouched
        raise SystemExit("dry: " + str(tmp))
    total = int(round(END * 30))
    CH = 300
    segs = []
    for k, f0 in enumerate(range(0, total, CH)):
        nf = min(CH, total - f0)
        a0 = f0 / 30
        ins = ["-ss", f"{a0:.4f}", "-i", str(ROOT / "assets/bg.mp4"), "-loop", "1", "-framerate", "30", "-i", str(tmp / "shade.png"),
               "-framerate", "30", "-start_number", str(f0), "-i", str(fr / "%05d.png")]
        fc = [f"[0:v]setpts=PTS-STARTPTS[b]", f"[b][1:v]overlay=0:{H - 760}:shortest=1[v0]",
              f"[2:v]format=rgba,setpts=PTS-STARTPTS[cap]", f"[v0][cap]overlay=0:{CAP_Y}:eof_action=pass[v1]"]
        last = "v1"
        if credit and credit["start"] - 0.3 < a0 + nf / 30:
            c0 = credit["start"] - 0.3 - a0
            ins += ["-loop", "1", "-framerate", "30", "-i", str(tmp / "endcard.png")]
            fc += [f"[3:v]format=rgba,fade=t=in:st={max(0.0, c0):.3f}:d={0.6 if c0 > 0 else 0.01}:alpha=1[ec]",
                   f"[{last}][ec]overlay=0:0:enable='gte(t,{max(0.0, c0):.3f})':shortest=1[vend]"]
            last = "vend"
        seg = tmp / f"seg{k:03d}.mp4"
        subprocess.run([exe("ffmpeg"), "-y", "-loglevel", "error"] + ins + ["-filter_complex", ";".join(fc), "-map", f"[{last}]",
                        "-frames:v", str(nf), "-r", "30", "-c:v", "h264_videotoolbox", "-b:v", "14M", "-g", "60",
                        "-pix_fmt", "yuv420p", "-an", str(seg)], check=True)
        segs.append(seg)
        print(f"  chunk {k + 1}/{(total + CH - 1) // CH}", flush=True)
    (tmp / "segs.txt").write_text("".join(f"file '{x}'\n" for x in segs))
    subprocess.run([exe("ffmpeg"), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "segs.txt"),
                    "-c", "copy", str(tmp / "video.mp4")], check=True)
    amix = ["-i", str(ROOT / "assets/audio/vo.mp3"), "-i", str(ROOT / "assets/audio/mix.wav")]
    if credit:
        amix += ["-i", str(pathlib.Path(credit["audio"]))]
        af = (f"[3:a]adelay={int(credit['start'] * 1000)}:all=1[cra];[1:a][2:a][cra]amix=inputs=3:normalize=0:duration=longest,"
              f"atrim=0:{END:.3f},loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    else:
        af = f"[1:a][2:a]amix=inputs=2:normalize=0:duration=longest,atrim=0:{END:.3f},loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    hist = " ".join(h.get("event", "") for h in json.loads((ROOT / "status.json").read_text()).get("history", []))
    n = 1
    while list(ROOT.glob(f"{EP}-v{n}*.mp4")) or f"{EP}-v{n}-" in hist or f"{EP}-v{n}." in hist:  # never reuse a version number
        n += 1
    out = ROOT / f"{EP}-v{n}-ig.mp4"
    subprocess.run([exe("ffmpeg"), "-y", "-loglevel", "error", "-i", str(tmp / "video.mp4")] + amix +
                   ["-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "48000", "-ac", "2", "-shortest", "-movflags", "+faststart", str(out)], check=True)
finally:
    if not __import__('os').environ.get('FAST_KEEP'):
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print('kept', tmp)

st_p = ROOT / "status.json"
st = json.loads(st_p.read_text())
now = dt.datetime.now(IST).isoformat(timespec="seconds")
if not st.get("posted_at"):  # a posted episode keeps the video that was posted as its final
    st["final_video"] = out.name
    st["video_review"] = {"state": "pending", "note": "", "at": now}
st.setdefault("history", []).append({"at": now, "event": f"render:{out.name}", "note": "fast_render"})
st_p.write_text(json.dumps(st, ensure_ascii=False, indent=2))
print(f"rendered {out.name} ({out.stat().st_size / 1e6:.1f} MB, {END:.1f} s)")
