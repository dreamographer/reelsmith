# Running Reelsmith on an always-on server

The live Reelsmith runs on a Linux server as a system service. Code changes are made on a computer, pushed to
GitHub, and the server picks them up by itself.

| File | What |
|---|---|
| `reelsmith.service` | runs `start.py --lan --no-browser`; starts on boot, restarts after a crash |
| `reelsmith-update.timer` | every 2 minutes, runs the update service |
| `reelsmith-update.service` | runs `update.sh` as root |
| `update.sh` | pulls `origin/main` when Reelsmith is idle, reinstalls libraries or the film library when needed, restarts the service when dashboard code changed. Log: `.cache/update.log` |

The unit files name the user `ashwinkv` and the folder `/home/ashwinkv/reelsmith`. Change both for another machine.

## Making a change

1. Change the code on your computer and test it.
2. `git commit` and `git push`.
3. Within about 2 minutes the server pulls it. It waits while a render, publish, Claude chat or other job is
   running, so nothing is cut off. Watch it with `ssh reelsmith 'tail ~/reelsmith/.cache/update.log'`.

Channels, keys (`.env`), `.venv/` and `vendor/` are not in git: the update never touches them. If an engine file was
edited on the server itself, the update stops and says so in the log: move that change into git from a computer,
then undo it on the server (`git checkout -- <file>`).

## First install (once per server)

```bash
sudo cp deploy/reelsmith.service deploy/reelsmith-update.service deploy/reelsmith-update.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now reelsmith reelsmith-update.timer
```

The server pulls with its own read-only GitHub deploy key (`~/.ssh/reelsmith_deploy`, host alias `github-reelsmith`
in `~/.ssh/config`), so it can read this repository and nothing else, and can never push.

## Blender on the server (28 Dec 2026)

Blender 5.2.6 LTS, the official Linux build from blender.org, is unpacked in `~/.local/opt/` with a link in `~/.local/bin/`
(no root needed). It renders on the Intel graphics through Vulkan, with no screen. `python reel.py blender fetch` sets up its
connection to Claude in `vendor/blender-mcp/` and the human generator in `vendor/mpfb/`; the updater runs that again when `tools/blender.py` changes. To update Blender,
unpack the newer version next to the old one and move the link.

After changing a unit file in `deploy/`, copy it again and run `sudo systemctl daemon-reload`.
