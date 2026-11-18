#!/usr/bin/env python3
"""Start Reelsmith: one file for macOS, Windows and Linux.

  python start.py                 set up if needed, start the home page and every channel dashboard, open the browser
  python start.py --setup-only    only create .venv and install the libraries
  python start.py --no-browser    do not open the browser
  python start.py --port 8780     home page port (channel dashboards use the ports in their channel.json)

First run creates .venv/ next to this file and installs requirements.txt into it. Needs Python 3.10 or newer.
Stop with Ctrl-C (or close the window): the channel dashboards stop with it.
"""
import hashlib
import os
import pathlib
import subprocess
import sys

ENGINE = pathlib.Path(__file__).resolve().parent
VENV = ENGINE / ".venv"


def venv_python():
    for rel in ("Scripts/python.exe", "bin/python"):
        if (VENV / rel).exists():
            return str(VENV / rel)
    return None


def setup():
    if sys.version_info < (3, 10):
        sys.exit(f"Python 3.10 or newer is needed (this is {sys.version.split()[0]}).")
    if venv_python() is None:
        print("First run: creating .venv ...", flush=True)
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    py = venv_python()
    req = ENGINE / "requirements.txt"
    mark = VENV / ".requirements-hash"
    want = hashlib.sha256(req.read_bytes()).hexdigest()
    if not mark.exists() or mark.read_text().strip() != want:
        print("Installing libraries (a minute or two the first time) ...", flush=True)
        subprocess.check_call([py, "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
        subprocess.check_call([py, "-m", "pip", "install", "--quiet", "-r", str(req)])
        mark.write_text(want)
    env = ENGINE / ".env"
    if not env.exists() and (ENGINE / ".env.example").exists():
        env.write_text((ENGINE / ".env.example").read_text())
        print("Created .env from .env.example: put your keys in it (see SETUP.md).", flush=True)
    return py


def main():
    args = sys.argv[1:]
    py = setup()
    if "--setup-only" in args:
        print("Setup done. Start with:  python start.py")
        return 0
    cmd = [py, str(ENGINE / "hub.py")] + [a for a in args if a != "--setup-only"]
    try:
        return subprocess.call(cmd, cwd=str(ENGINE), env=dict(os.environ, PYTHONUTF8="1"))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
