# Porting notes

State on 18 Nov 2026: developed and run on macOS only. The points below were changed so that Windows and Linux can
work; none of them has been run on those systems yet. Test them in this order on a new system.

| Area | What was Mac-only | What it is now | Check |
|---|---|---|---|
| Start | `start.command` | `start.py` for all; `start.command` / `start.bat` / `start.sh` only call it | first run creates `.venv` and opens the home page |
| Python environment | `.venv/bin/python` written into commands | the running interpreter (`sys.executable`); `reel.py` finds `.venv/Scripts/python.exe` or `.venv/bin/python` | `python reel.py doctor` |
| Thumbnails | `sips` | Pillow | storyboard thumbnails appear |
| Removing files | `~/.Trash` | `channels/<slug>/.trash/` | redo a frame, look in `.trash/` |
| Notifications | macOS notification | removed; the dashboard badge and Telegram remain | none |
| Daily Instagram job | a zsh script | two Python calls from the dashboard | `publish.log` after the set time |
| Browser for captions | fixed Chrome path | Chrome, Chromium or Edge found per system, or `CHROME_PATH` | `fast_render` |
| Programs that are `.cmd` on Windows (`moda`, `npx`, `claude`) | called by bare name | resolved with `shutil.which` | a Moda frame; the dashboard chat |
| Process check for the chat runner | POSIX signals | Windows API call on Windows | start a chat, restart the dashboard mid-run |
| Instagram upload | fixed `cloudflared` paths, a symlink | found on PATH; copies the file if a symlink is refused | `ig_publish --dry`, then one real post |
| Time zone | fixed to IST | this computer's zone | schedule fires at the local time set |
| Share menu | macOS helper | still macOS-only and optional; the button is hidden elsewhere | none |
| Text encoding | system default | UTF-8 forced for child processes | a non-Latin script in logs and files |

Known gaps:
- The topic fetcher (`tools/scout.py`) reads each channel's `topics/sources.json`; only its `builtin` fetchers know one niche (purana, itihasa, Kerala temple legends).
  A channel without a source list uses Claude's research written to `topics/shortlist.json`.
- `tools/script_len.py` learns the speaking rate from earlier episodes and starts from a Malayalam default; the first
  episodes in another language may be mis-estimated until a few have been voiced.
- Channel content never lives in the engine: picture rules are each channel's `brand/picture.json`; music, sounds, end
  credit, end card and storytelling guide are only read from the channel's own `brand/` (`tools/_paths.own()`).
- Caption font default is Latin; other scripts need a font in the channel's `brand/fonts/`.
