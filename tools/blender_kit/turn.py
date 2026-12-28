"""One Blender works at a time on this computer: a scene with people needs up to 5 GB while it renders, and two at once ran the
server out of memory (28 Dec 2026), which took the dashboards down with them. Used by tools/blender_scenes.py outside Blender and
by the kit inside it."""
import contextlib
import os
import pathlib
import time

CACHE = pathlib.Path(__file__).resolve().parents[2] / ".cache"
WAITING = CACHE / "blender.waiting"                         # someone with a short job is waiting: a long render steps aside
_held = False


@contextlib.contextmanager
def turn(short=True, patience=None):
    """Holds the turn. short: a preview or a still, which a long render lets through. patience: seconds before giving up."""
    global _held
    try:
        import fcntl
    except ImportError:                                     # Windows: no lock
        fcntl = None
    if _held or fcntl is None:
        yield
        return
    CACHE.mkdir(exist_ok=True)
    with open(CACHE / "blender.lock", "w") as f:
        start, told = time.time(), False
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if not told:
                    print("another Blender render is running: waiting for it…", flush=True)
                    told = True
                if patience and time.time() - start > patience:
                    raise RuntimeError("another Blender job is still busy: wait a minute, then try this again") from None
                if short:
                    WAITING.touch()
                time.sleep(1)
        if short and told:
            WAITING.unlink(missing_ok=True)
        _held = True
        try:
            yield
        finally:
            _held = False


def wanted():
    """True while a short job waits for its turn."""
    try:
        return time.time() - WAITING.stat().st_mtime < 10
    except OSError:
        return False
