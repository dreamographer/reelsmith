"""Post-kit step: copy an approved episode into ready-to-post/<episode>/ for manual posting.

usage: python3 tools/make_post_kit.py <episode-dir> <final.mp4 name> [--cover-at 2.0]
needs  <episode>/caption.txt and <episode>/first-comment.txt
writes ready-to-post/<episode>/{reel.mp4, caption.txt, first-comment.txt, cover.jpg, POSTING.md}
"""
import argparse, pathlib, shutil, subprocess

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
ap = argparse.ArgumentParser()
ap.add_argument("episode")
ap.add_argument("final")
ap.add_argument("--cover-at", type=float, default=2.0)
a = ap.parse_args()

ep = (ROOT / a.episode).resolve()
out = ROOT / "ready-to-post" / ep.name
out.mkdir(parents=True, exist_ok=True)
for f in ("caption.txt", "first-comment.txt"):
    if not (ep / f).exists():
        raise SystemExit(f"missing {ep / f}")
    shutil.copy(ep / f, out / f)
shutil.copy(ep / a.final, out / "reel.mp4")
subprocess.run([exe("ffmpeg"), "-y", "-loglevel", "error", "-ss", str(a.cover_at), "-i", str(out / "reel.mp4"),
                "-frames:v", "1", "-q:v", "2", str(out / "cover.jpg")], check=True)
dur = subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out / "reel.mp4")],
                     capture_output=True, text=True).stdout.strip()
(out / "POSTING.md").write_text(f"""# {ep.name}: posting checklist

Files: `reel.mp4` ({float(dur):.1f}s, 1080×1920) · `cover.jpg` · `caption.txt` · `first-comment.txt`

1. Instagram app → + → Reel → pick `reel.mp4`. Keep the original audio (music is already in the video).
2. Cover: "Add from camera roll" → `cover.jpg` (or pick the title frame).
3. Caption: paste all of `caption.txt`.
4. Share.
5. Comment on the reel with `first-comment.txt` → long-press the comment → Pin.
6. Note the post date/time here so tracking can start: ______
""")
print(f"kit ready: {out}")
for p in sorted(out.iterdir()):
    print(f"  {p.name:<18} {p.stat().st_size // 1024:>7} KB")
