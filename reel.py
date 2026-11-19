#!/usr/bin/env python3
"""Reelsmith command line. Works with any Python 3.10+; it hands over to the project's own environment (.venv).

  python reel.py channels                     list channels (* = the current one)
  python reel.py use <slug>                   choose the channel that later commands work on
  python reel.py new "Channel name" [--handle @x] [--language Malayalam] [--niche "..."]
  python reel.py doctor [--json]              what is installed and connected on this machine
  python reel.py <tool> [args...]             run tools/<tool>.py for the current channel, e.g.
                                                python reel.py storyboard e003-my-topic --scene 4 --note "..."
                                                python reel.py clips e003-my-topic
  python reel.py -c <slug> <tool> [args...]   the same for another channel, without switching

Start the home page and the dashboards with:  python start.py
"""
import json
import os
import pathlib
import subprocess
import sys

ENGINE = pathlib.Path(__file__).resolve().parent


def venv_python():
    for rel in ("Scripts/python.exe", "bin/python"):
        p = ENGINE / ".venv" / rel
        if p.exists():
            return str(p)
    return None


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    py = venv_python()
    if py is None:
        print("The project environment is not set up yet. Run:  python start.py --setup-only")
        return 2
    if pathlib.Path(sys.prefix).resolve() != (ENGINE / ".venv").resolve() and not os.environ.get("REELSMITH_IN_VENV"):
        env = dict(os.environ, REELSMITH_IN_VENV="1", PYTHONUTF8="1")
        return subprocess.call([py, str(ENGINE / "reel.py"), *args], env=env)
    sys.path.insert(0, str(ENGINE / "tools"))
    if args[0] == "-c":
        os.environ["REELSMITH_CHANNEL"] = args[1]
        args = args[2:]
    import channels
    cmd = args[0]
    if cmd == "channels":
        import _paths
        cur = pathlib.Path(str(_paths.CHANNEL)).name if _paths.HAS_CHANNEL else None
        for c in channels.all_channels():
            print(f"{'*' if c['slug'] == cur else ' '} {c['slug']:<28} {c.get('name', '')}  {c.get('handle', '')}  port {c.get('port')}")
        if not channels.all_channels():
            print("No channel yet. Make one:  python reel.py new \"My channel\"   (or on the home page: python start.py)")
        return 0
    if cmd == "use":
        if len(args) < 2 or not channels.read(args[1]):
            print("usage: python reel.py use <slug>   (see: python reel.py channels)")
            return 2
        (ENGINE / ".current-channel").write_text(args[1] + "\n")
        print(f"current channel: {args[1]}")
        return 0
    if cmd == "new":
        import argparse
        ap = argparse.ArgumentParser(prog="reel.py new")
        ap.add_argument("name")
        ap.add_argument("--handle", default="")
        ap.add_argument("--language", default="English")
        ap.add_argument("--code", default="", help="only for a language that is not in the built-in list")
        ap.add_argument("--niche", default="")
        ap.add_argument("--about", default="")
        a = ap.parse_args(args[1:])
        c = channels.create(a.name, a.handle, a.language, a.code, a.niche, a.about)
        (ENGINE / ".current-channel").write_text(c["slug"] + "\n")
        print(f"created channels/{c['slug']}/ (port {c['port']}). It is now the current channel. Next: fill CHANNEL.md and .env there.")
        return 0
    if cmd == "doctor":
        import _paths
        slug = pathlib.Path(str(_paths.CHANNEL)).name if _paths.HAS_CHANNEL else None
        res = channels.doctor(slug)
        if "--json" in args:
            print(json.dumps({"channel": slug, "checks": res}, indent=1))
        else:
            print(f"channel: {slug or '(none yet)'}")
            for r in res:
                print(f"  [{'ok' if r['ok'] else ('MISSING' if r['required'] else 'not set')}] {r['name']}" + ("" if r["ok"] else f"\n        {r['hint']}"))
        return 0 if all(r["ok"] or not r["required"] for r in res) else 1
    tool = ENGINE / "tools" / (cmd if cmd.endswith(".py") else cmd + ".py")
    if not tool.exists():
        print(f"no such tool: {cmd}. Tools: " + ", ".join(sorted(p.stem for p in (ENGINE / 'tools').glob('*.py') if not p.stem.startswith('_'))))
        return 2
    return subprocess.call([sys.executable, str(tool), *args[1:]], env=dict(os.environ, PYTHONUTF8="1"))


if __name__ == "__main__":
    sys.exit(main())
