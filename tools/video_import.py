"""Prepare a video the owner made outside Reelsmith and uploaded in the dashboard ("Upload a video").

usage: python reel.py video_import <episode> [--listen]
reads  <episode>/upload/original.<ext>   (the owner's file, never changed)
writes <episode>/<episode>-vN-ig.mp4     H.264 + AAC copy that plays in any browser; the next free -vN. The shape of the
                                         picture is kept (only made smaller when larger than 1080x1920); a silent track
                                         is added when the video has no sound, because Instagram posting needs one
       <episode>/upload/sheet-N.jpg      frames in time order, so Claude can see what the video shows
       <episode>/upload/transcript.txt   what is said (only with --listen: ElevenLabs speech to text, spends credits)
       <episode>/upload/info.json        final file, length, size, frame times, whether the speech was read, warnings
       <episode>/storyboard/thumb01.jpg  the small picture for the episode list
A failed transcript never fails the import: it is noted in info.json and the texts are written from the pictures and the
owner's notes. Run by the dashboard job "import". The dashboard sets status.json; this tool does not touch it.
"""
import argparse
import json
import os
import re
import subprocess

from _paths import CHANNEL as ROOT, channel_info, exe, load_env

MIN_S, MAX_S = 3, 15 * 60              # what Instagram takes as a reel through the API
CONTAINERS = {"mov", "mp4", "matroska", "webm", "avi", "mpegts"}
PER_SHEET, MAX_FRAMES = 8, 24


def probe(path):
    """Facts about a video file. Raises ValueError with a message for the owner when it cannot be used."""
    r = subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries",
                        "format=duration,format_name:stream=codec_type,codec_name,pix_fmt,width,height,color_transfer"
                        ":stream_disposition=attached_pic:stream_side_data=rotation:stream_tags=rotate",
                        "-of", "json", str(path)], capture_output=True, text=True, timeout=120)
    try:
        d = json.loads(r.stdout or "{}")
    except ValueError:
        d = {}
    fmt = d.get("format") or {}
    streams = d.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)
    if r.returncode or not v or not CONTAINERS & set((fmt.get("format_name") or "").split(",")):
        raise ValueError("This file is not a video that can be read. Export it as MP4 (H.264) and try again.")
    try:
        dur = float(fmt.get("duration") or 0)
    except ValueError:
        dur = 0.0
    if dur < MIN_S:
        raise ValueError(f"The video is {dur:.1f} seconds long. Instagram needs at least {MIN_S} seconds.")
    if dur > MAX_S:
        raise ValueError(f"The video is {dur / 60:.1f} minutes long. Instagram takes reels up to {MAX_S // 60} minutes.")
    rot = next((x["rotation"] for x in v.get("side_data_list") or [] if "rotation" in x), (v.get("tags") or {}).get("rotate") or 0)
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    if abs(int(float(rot))) % 180 == 90:
        w, h = h, w
    return {"seconds": round(dur, 2), "width": w, "height": h, "video_codec": v.get("codec_name"),
            "hdr": v.get("color_transfer") in ("arib-std-b67", "smpte2084"),
            "audio": any(s.get("codec_type") == "audio" for s in streams)}


def warnings(info):
    out = []
    w, h = info["width"], info["height"]
    if h and abs(w / h - 9 / 16) > 0.02:
        out.append(f"The picture is {w}×{h}, not upright 9:16, so it will not fill the screen in Reels.")
    elif w < 720:
        out.append(f"The picture is small ({w}×{h}); it can look soft on a phone. 1080×1920 is best.")
    if not info["audio"]:
        out.append("The video has no sound, so a silent track was added.")
    return out


def has_filter(name):
    r = subprocess.run([exe("ffmpeg"), "-hide_banner", "-filters"], capture_output=True, text=True)
    return re.search(rf"\s{name}\s", r.stdout) is not None


def ff(*args):
    subprocess.run([exe("ffmpeg"), "-y", "-nostdin", "-loglevel", "error", *map(str, args)], check=True)


def next_name(ep):
    n = 1
    while (ep / f"{ep.name}-v{n}-ig.mp4").exists():
        n += 1
    return f"{ep.name}-v{n}-ig.mp4"


def make_copy(src, ep, info, warn):
    vf = ["scale=w='min(iw,1080)':h='min(ih,1920)':force_original_aspect_ratio=decrease:force_divisible_by=2", "setsar=1"]
    if info["hdr"]:
        if has_filter("zscale"):
            vf = ["zscale=t=linear:npl=100", "format=gbrpf32le", "zscale=p=bt709", "tonemap=hable:desat=0",
                  "zscale=t=bt709:m=bt709:r=tv"] + vf
        else:
            warn.append("This is an HDR video, so its colours can look pale here and on Instagram. If they do, export it without HDR.")
    tmp = ep / "upload" / "copy.part.mp4"
    silent = [] if info["audio"] else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    ff("-i", src, *silent, "-map", "0:V:0", "-map", "0:a:0" if info["audio"] else "1:a:0", "-vf", ",".join(vf),
       "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-maxrate", "16M", "-bufsize", "32M", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", *([] if info["audio"] else ["-shortest"]),
       "-map_metadata", "-1", "-movflags", "+faststart", tmp)
    name = next_name(ep)
    os.replace(tmp, ep / name)
    return name


def make_sheets(video, up, seconds):
    """Up to 24 frames spread over the video, 8 to a sheet (4 across), in time order. Returns the frame times."""
    n = max(4, min(MAX_FRAMES, round(seconds / 2)))
    times = [round(seconds * (k + 0.5) / n, 2) for k in range(n)]
    frames = []
    for k, t in enumerate(times):
        f = up / f"frame-{k:02d}.jpg"
        ff("-ss", t, "-i", video, "-frames:v", "1", "-vf", "scale=480:854:force_original_aspect_ratio=decrease,pad=480:854:(ow-iw)/2:(oh-ih)/2",
           "-q:v", "3", f)
        if f.is_file():
            frames.append((t, f))
    from PIL import Image
    out = []
    for s in range(0, len(frames), PER_SHEET):
        part = frames[s:s + PER_SHEET]
        sheet = Image.new("RGB", (4 * 480, ((len(part) + 3) // 4) * 854))
        for k, (_, f) in enumerate(part):
            with Image.open(f) as im:
                sheet.paste(im, ((k % 4) * 480, (k // 4) * 854))
        name = f"sheet-{s // PER_SHEET + 1}.jpg"
        sheet.save(up / name, quality=85)
        out.append({"file": f"upload/{name}", "times": [t for t, _ in part]})
    for _, f in frames:
        f.unlink()                      # single frames made a moment ago by this run; the sheets hold them
    return out


def listen(video, up):
    """What is said in the video (ElevenLabs Scribe). Returns the text; raises on any problem."""
    load_env()
    from elevenlabs import ElevenLabs
    if not os.environ.get("ELEVENLABS_API_KEY", "").strip():
        raise RuntimeError("no ElevenLabs key is set")
    audio = up / "speech.part.mp3"
    ff("-i", video, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "64k", audio)
    try:
        with open(audio, "rb") as f:
            res = ElevenLabs().speech_to_text.convert(model_id="scribe_v2", file=f, tag_audio_events=False,
                                                      language_code=channel_info().get("language_code") or None)
    finally:
        audio.unlink(missing_ok=True)
    return (getattr(res, "text", "") or "").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--listen", action="store_true")
    a = ap.parse_args()
    ep = (ROOT / a.episode).resolve()
    up = ep / "upload"
    src = next((p for p in sorted(up.glob("original.*"))), None)
    if src is None:
        raise SystemExit(f"no uploaded video in {a.episode}/upload/")
    try:
        info = probe(src)
    except ValueError as e:
        raise SystemExit(str(e))
    warn = warnings(info)
    print(f"{src.name}: {info['width']}x{info['height']}, {info['seconds']} s, sound: {'yes' if info['audio'] else 'no'}", flush=True)
    final = make_copy(src, ep, info, warn)
    print(f"made {final}", flush=True)
    info["sheets"] = make_sheets(ep / final, up, info["seconds"])
    (ep / "storyboard").mkdir(exist_ok=True)
    ff("-ss", min(1.0, info["seconds"] / 2), "-i", ep / final, "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "3",
       ep / "storyboard" / "thumb01.jpg")
    info["speech"] = "not asked"
    if a.listen and info["audio"]:
        try:
            text = listen(ep / final, up)
            info["speech"] = "read" if text else "nothing is said"
            if text:
                (up / "transcript.txt").write_text(text + "\n", encoding="utf-8")
        except Exception as e:                       # the video is fine without it: say so and go on
            info["speech"] = "failed"
            why = re.sub(r"\s+", " ", str(e))[:300]
            print(f"speech not read: {why}", flush=True)
            warn.append("The speech could not be read by ElevenLabs (see the job log), so the texts come from the pictures and your notes. "
                        "If the key is limited, allow Speech to Text for it.")
        print(f"speech: {info['speech']}", flush=True)
    info.update(final=final, warnings=warn)
    tmp = up / "info.json.tmp"
    tmp.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, up / "info.json")


if __name__ == "__main__":
    main()
