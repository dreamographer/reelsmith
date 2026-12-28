"""Runs inside a background Blender, started by tools/blender_scenes.py: renders the frames named in a job file."""
import json
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kit as K  # noqa: E402
import turn  # noqa: E402

job = json.loads(pathlib.Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
last = object()
start = time.time()
parent = os.getppid()
for i, f in enumerate(job["frames"]):                      # {"t": second, "out": path, "upto": passes or None}
    if os.getppid() != parent:                             # the tool that started this was stopped: stop too
        sys.exit(1)
    if f.get("upto") != last:
        last = f.get("upto")
        K.build(job["folder"], job["scene"], job["dur"], last, job["samples"], job["size"])
    part = pathlib.Path(f["out"]).with_suffix(".part.png")  # a stopped render never leaves half a frame behind
    K.shot(f["t"], part)
    part.replace(f["out"])
    print(f"@@ done {i}", flush=True)
    if i in (0, 4) or (i + 1) % 30 == 0:
        each = (time.time() - start) / (i + 1)
        print(f"@@ frame {i + 1}/{len(job['frames'])}, {each:.1f} s each, about {each * (len(job['frames']) - i - 1) / 60:.0f} min left", flush=True)
    if not job.get("short") and i + 1 < len(job["frames"]) and turn.wanted():
        print("@@ stepping aside for a test picture", flush=True)
        sys.stdout.flush()
        os._exit(75)
print("@@ rendered", flush=True)
