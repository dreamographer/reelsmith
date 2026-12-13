"""Post-publish cleanup: permanently delete a posted episode's production files and keep only its records.

usage: python tools/cleanup.py <episode-dir> [--dry-run] [--force]
Runs only for posted episodes (status.json posted_at set) unless --force.

This is the one place in the engine that deletes for good (the owner asked for it: once a reel is live on Instagram,
its videos, audio and pictures are not needed here any more). Nothing goes to .trash/; the space is freed at once.

Deletes, for that episode only:
  - every video, audio, picture and font file in the episode folder, the posted video included
    (renders, masters, clips, voice, sound effects, music, storyboard frames, photos, maps)
  - build leftovers: .hyperframes/, auditions/, node_modules/, __pycache__/, logs, pid files
  - the media in ready-to-post/<episode>/, dashboard-data/snapshots/<episode>/
  - everything of this episode already sitting in the channel's .trash/
Keeps (what tracking needs): status.json (posted_at, ig_url, metrics, history), topic.json, SCRIPT.md, vo.txt,
caption.txt, first-comment.txt, research text, storyboard/scenes.json and the other text and code files, and one
small thumbnail (storyboard/thumb*.jpg) so the dashboard list still shows a picture.
Prints one JSON line: {ok, episode, moved: [{path, mb}], files, freed_mb, trash_dir: null, deleted: true, dry_run}.
("moved" lists what was removed, grouped by folder; the name is kept for the dashboard.)
"""
import argparse, collections, json, os, pathlib, shutil

from _paths import CHANNEL as ROOT, thumb

MEDIA = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".gif",
         ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".flac", ".aiff", ".aif", ".opus",
         ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".heic", ".psd",
         ".ttf", ".otf", ".woff", ".woff2",
         ".pyc", ".log", ".err", ".pid", ".zip", ".tmp", ".part"}
JUNK_DIRS = {".hyperframes", "auditions", "node_modules", "__pycache__"}


def tree_files(top):
    """Every file and link under top, never following links."""
    for d, dirs, files in os.walk(top, followlinks=False):
        for n in list(dirs):
            if os.path.islink(os.path.join(d, n)):
                dirs.remove(n)
                yield pathlib.Path(d, n)
        for n in files:
            yield pathlib.Path(d, n)


def size(p):
    try:
        return p.lstat().st_size
    except OSError:
        return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    root = pathlib.Path(ROOT).resolve()
    ep = (root / a.episode).resolve()
    if ep.parent != root or not ep.is_dir() or not ep.name[:1] == "e":
        raise SystemExit(json.dumps({"ok": False, "error": f"not an episode folder: {a.episode}"}))
    try:
        st = json.loads((ep / "status.json").read_text())
    except (OSError, ValueError):
        st = {}
    if not st.get("posted_at") and not a.force:
        raise SystemExit(json.dumps({"ok": False, "error": "episode is not marked as posted; refusing to clean up"}))

    # one small picture stays for the dashboard list
    thumbs = sorted((ep / "storyboard").glob("thumb*.jpg"))
    keep = thumbs[0] if thumbs else None
    if keep is None and not a.dry_run:
        for src in (root / "ready-to-post" / ep.name / "cover.jpg", ep / "storyboard" / "s01.png"):
            if src.is_file():
                try:
                    (ep / "storyboard").mkdir(exist_ok=True)
                    thumb(src, ep / "storyboard" / "thumb01.jpg", 480)
                    keep = ep / "storyboard" / "thumb01.jpg"
                except Exception:
                    pass
                break

    targets = []                                   # (path, is_dir)
    for d, dirs, files in os.walk(ep, followlinks=False):
        for n in list(dirs):
            p = pathlib.Path(d, n)
            if n in JUNK_DIRS or p.is_symlink():
                dirs.remove(n)
                targets.append(p)
        for n in files:
            p = pathlib.Path(d, n)
            if p != keep and (p.suffix.lower() in MEDIA or p.is_symlink() or n == ".DS_Store"):
                targets.append(p)
    kit = root / "ready-to-post" / ep.name
    if kit.is_dir():
        targets += [p for p in tree_files(kit) if p.suffix.lower() in MEDIA or p.is_symlink()]
    snaps = root / "dashboard-data" / "snapshots" / ep.name
    if snaps.exists():
        targets.append(snaps)
    box = root / ".trash"
    if box.is_dir():
        targets += [p for p in sorted(box.iterdir()) if ep.name in p.name]

    groups, total, count = collections.OrderedDict(), 0, 0
    for p in targets:
        if p.is_dir() and not p.is_symlink():
            fs = list(tree_files(p))
            b, n = sum(size(f) for f in fs), len(fs)
        else:
            b, n = size(p), 1
        rel = p.relative_to(root)
        key = str(pathlib.Path(*rel.parts[:3])) if rel.parts[0] == ep.name and len(rel.parts) > 3 else str(rel)
        if rel.parts[0] == ep.name and len(rel.parts) == 3 and not p.is_dir():
            key = str(rel.parent)                  # storyboard/s01.png … → one "storyboard" line
        groups[key] = groups.get(key, 0) + b
        total += b
        count += n

    if not a.dry_run:
        for p in targets:
            if root not in p.parent.resolve().parents and p.parent.resolve() != root:
                continue                           # never step outside the channel
            try:
                if p.is_dir() and not p.is_symlink():
                    shutil.rmtree(p)
                else:
                    p.unlink()
            except OSError:
                pass
        for top in (ep, kit):                      # folders left empty go too
            if top.is_dir():
                for d, dirs, files in os.walk(top, topdown=False):
                    if d != str(ep) and not os.listdir(d):
                        os.rmdir(d)

    moved = [{"path": k, "mb": round(v / 1048576, 1)} for k, v in groups.items()]
    print(json.dumps({"ok": True, "episode": ep.name, "moved": moved, "files": count,
                      "freed_mb": round(total / 1048576, 1), "trash_dir": None, "deleted": True,
                      "dry_run": a.dry_run}, ensure_ascii=False))


main()
