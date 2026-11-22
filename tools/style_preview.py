"""Style previews from the episode's own topic: one drawing, shown in every drawn-in-code art style.

usage: python reel.py style_preview eNNN-slug [--wait] [--stills-only]

Reads eNNN/storyboard/code/preview.py: one scene module for tools/puppet.py (pattern: brand/examples/code-scene-s03.py)
that draws the key moment of this topic. Renders it once per look and writes eNNN/storyboard/preview/<style id>.jpg
(540x960). The dashboard's style picker shows these instead of the stock sample pictures, so the owner sees their
own story in each style before choosing. No image model, no credits.

Motion: after the pictures, the same scene is rendered as a short moving clip per puppet look
(eNNN/storyboard/preview/<style id>.mp4, 540x960, 4 seconds, silent), so the owner also sees how each style moves.
The clips take a few minutes, so they render in the background after this command returns (log:
storyboard/preview/video.log); the picker shows the picture first and the clip when it is ready. `--wait` waits for
them, `--stills-only` skips them. A new run stops the clips of the run before it.

The `film-<slug>` styles get a picture too, when the film-style library is fetched: the same drawing is handed as
plain shapes to brand/examples/film-preview/ (one small renderer per style, written for Reelsmith), and captured as
film-<slug>.jpg. Those are quick sketches of each look, not the full style: a real film-style episode gets its own
page written from the style's guide. The image-model styles keep their samples (a preview would cost credits).
"""
import importlib.util
import json
import os
import pathlib
import signal
import subprocess
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import puppet  # noqa: E402
from art_style import CODE_LOOKS  # noqa: E402
from _paths import ENGINE, episode  # noqa: E402


CLIP_SECONDS, CLIP_FPS, WORKERS = 4, 15, 4       # a short loop is enough to judge the motion; four looks at a time


def load(src):
    sys.path.insert(0, str(src.parent))
    spec = importlib.util.spec_from_file_location("scene_preview", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def clip(src, out, style):
    """One look's moving preview. Written to a temporary name first, so the picker never plays half a file."""
    look = CODE_LOOKS[style]
    puppet.set_look(look)
    mod = load(src)
    L = mod.build()
    fps = puppet.FX.get(look, {}).get("fps") or CLIP_FPS          # the handmade looks keep their own 12 or 15 pictures a second
    tmp, dst = out / f".{style}.part.mp4", out / f"{style}.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "540x960", "-r", str(fps),
                           "-i", "-", "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)],
                          stdin=subprocess.PIPE)
    for k in range(int(CLIP_SECONDS * fps)):
        ff.stdin.write(puppet.render(mod, L, k / fps, CLIP_SECONDS).resize((540, 960)).tobytes())
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg failed")
    os.replace(tmp, dst)
    print(f"{style}: clip ready", flush=True)


def clips(ep_name, out):
    """All looks, a few at a time (each is its own process: the look is a global of the puppet engine)."""
    from concurrent.futures import ThreadPoolExecutor
    me = [sys.executable, str(pathlib.Path(__file__).resolve()), ep_name]
    with ThreadPoolExecutor(WORKERS) as pool:
        codes = list(pool.map(lambda s: subprocess.call(me + ["--clip", s]), CODE_LOOKS))
    print("clips done" if not any(codes) else f"clips: {sum(1 for c in codes if c)} failed", flush=True)


def stop_earlier(out):
    """Stop the clips of an earlier run for this episode: its drawing is out of date."""
    pid_file = out / ".video.pid"
    try:
        os.killpg(int(pid_file.read_text()), signal.SIGTERM)
    except (OSError, ValueError, AttributeError):
        pass


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a for a in sys.argv[1:] if a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    ep = episode(args[0])
    src = ep / "storyboard" / "code" / "preview.py"
    if not src.exists():
        sys.exit(f"no {src.relative_to(ep.parent)} yet: draw the topic's key moment there first")
    out = ep / "storyboard" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    if "--clip" in flags:                              # child: one look's clip (the style id follows the episode)
        return clip(src, out, args[1])
    if "--clips" in flags:                             # child: every look's clip
        return clips(args[0], out)
    stop_earlier(out)
    mod = load(src)
    for style, look in CODE_LOOKS.items():
        puppet.set_look(look)
        if hasattr(mod, "_motes"):
            del mod._motes
        im = puppet.render(mod, mod.build(), 2.4, 6)
        im.resize((540, 960)).save(out / f"{style}.jpg", quality=86)
        print(f"{style}: {(out / (style + '.jpg')).relative_to(ep.parent)}", flush=True)
    film_previews(mod, out, ep)
    if "--stills-only" in flags:
        return print("done (pictures only)")
    me = [sys.executable, str(pathlib.Path(__file__).resolve()), args[0], "--clips"]
    if "--wait" in flags:
        subprocess.call(me)
        return print("done")
    log = open(out / "video.log", "w", encoding="utf-8")
    kw = {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x00000200}
    p = subprocess.Popen(me, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
    (out / ".video.pid").write_text(str(p.pid))
    print("done: the pictures are ready. The moving clips of the puppet styles render in the background and appear in "
          "the style picker in a few minutes (log: storyboard/preview/video.log).")


def film_previews(mod, out, ep):
    """The same drawing in each film style: export the shapes, let the sketch page draw them, capture one frame each."""
    import lemo
    import film_scenes
    from PIL import Image
    if not lemo.ready():
        print("film styles: skipped (the film-style library is not fetched: python reel.py lemo fetch)")
        return
    puppet.set_look("paper")
    layers = [{"name": k, "depth": round(v.depth, 3), "light": bool(v.light), "back": v.cover > 0.35, "ops": v.ops}
              for k, v in mod.build().items()]
    src = ENGINE / "brand" / "examples" / "film-preview"
    with tempfile.TemporaryDirectory() as td:
        film = pathlib.Path(td) / "film"
        shutil.copytree(src, film)
        (film / "scene.json").write_text(json.dumps({"layers": layers}, separators=(",", ":")), encoding="utf-8")
        shots = pathlib.Path(td) / "shots"
        times = [f"{i:.2f}" for i in range(len(lemo.PICKS))]        # second i of the page = style i (ORDER in looks.js)
        film_scenes.node("still.mjs", film, *times, "--out", str(shots), "--prefix", "f_")
        for t, slug in zip(times, lemo.PICKS):
            Image.open(shots / f"f_{t}.jpg").convert("RGB").resize((540, 960)).save(out / f"film-{slug}.jpg", quality=86)
            print(f"film-{slug}: {(out / ('film-' + slug + '.jpg')).relative_to(ep.parent)}", flush=True)


if __name__ == "__main__":
    main()
