"""Post-publish cleanup: move an episode's leftover files to the channel's .trash/ folder (nothing is deleted).

usage: python tools/cleanup.py <episode-dir> [--dry-run] [--force]
Runs only for posted episodes (status.json posted_at set) unless --force.
Moves to <channel>/.trash/<timestamp>-<episode>/ (paths kept relative to the channel folder):
  - every *.mp4 in the episode except the posted final (status.final_video, the Instagram copy)
    (older versions and the full-quality masters; the -ig file is near-lossless and is what was posted)
  - ready-to-post/<episode>/reel.mp4 (a duplicate of the final; the caption, comment and cover stay)
  - .hyperframes/ (snapshots, check reports), auditions/, research/photos/ (unused photo candidates),
    assets/audio/mix.wav (rebuilt by tools/build.py), dashboard-data/snapshots/<episode>/
Keeps: the posted video, script and research text, voice (paid) and sound effects (paid), used photos,
maps, music, build script and compositions, captions, status.
Prints one JSON line: {ok, episode, moved: [{path, mb}], freed_mb, trash_dir, dry_run}.
"""
import argparse, datetime as dt, json, os, pathlib, shutil

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
TRASH = ROOT / ".trash"


def size(p):
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    ep = (ROOT / a.episode).resolve()
    if ep.parent != pathlib.Path(ROOT).resolve() or not ep.is_dir() or not ep.name[:1] == "e":
        raise SystemExit(json.dumps({"ok": False, "error": f"not an episode folder: {a.episode}"}))
    try:
        st = json.loads((ep / "status.json").read_text())
    except (OSError, ValueError):
        st = {}
    if not st.get("posted_at") and not a.force:
        raise SystemExit(json.dumps({"ok": False, "error": "episode is not marked as posted; refusing to clean up"}))
    final = st.get("final_video")
    if not final or not (ep / final).is_file():
        raise SystemExit(json.dumps({"ok": False, "error": f"final video not found ({final!r}); refusing so nothing important is moved"}))

    targets = [p for p in sorted(ep.glob("*.mp4")) if p.name != final]
    for rel in (".hyperframes", "auditions", "research/photos", "assets/audio/mix.wav"):
        if (ep / rel).exists():
            targets.append(ep / rel)
    kit_reel = ROOT / "ready-to-post" / ep.name / "reel.mp4"
    if kit_reel.is_file():
        targets.append(kit_reel)
    snaps = ROOT / "dashboard-data" / "snapshots" / ep.name
    if snaps.exists():
        targets.append(snaps)

    moved = [{"path": str(p.relative_to(ROOT)), "mb": round(size(p) / 1048576, 1)} for p in targets]
    freed = round(sum(m["mb"] for m in moved), 1)
    trash_dir = TRASH / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{ep.name}"
    if not a.dry_run and targets:
        for p in targets:
            dest = trash_dir / p.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(dest))
    print(json.dumps({"ok": True, "episode": ep.name, "moved": moved, "freed_mb": freed,
                      "trash_dir": str(trash_dir) if targets else None, "dry_run": a.dry_run}, ensure_ascii=False))


main()
