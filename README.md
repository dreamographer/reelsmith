# Reelsmith

A content engine for short vertical story videos. It takes a topic through research, script, storyboard, motion
clips, narration, captions and posting, with a person approving twice: the storyboard and the finished video.
One installation runs any number of channels, each with its own dashboard, schedule, keys and rules.

You work with it in two ways, and they do the same things:

- **The dashboard**: a local web page with buttons and a chat panel.
- **Claude Code in a terminal**, opened in this folder.

## Start

Needs Python 3.10 or newer.

| System | How |
|---|---|
| any | `python start.py` (on macOS and Linux the command may be `python3`) |
| macOS | double-click `start.command` |
| Windows | double-click `start.bat` |
| Linux | `./start.sh` |

**From a phone on the same Wi-Fi.** Start with `python start.py --lan`. The home page on the computer then shows,
under "Open on your phone", the address to open and a pass code. Without `--lan` Reelsmith answers on this computer
only. Keys can be saved and Reelsmith stopped on the computer itself only (`tools/lan.py`).

The first run creates `.venv/`, installs the libraries and copies `.env.example` to `.env`. The home page opens at
http://127.0.0.1:8780 with your channels as boxes; each box opens that channel's own dashboard. Stop with Ctrl-C.

## Set up on a new machine

Open Claude Code in this folder and paste the prompt from **`START-PROMPT.md`**. Claude reads `CLAUDE.md` and
`SETUP.md`, checks what is installed, walks you through the integrations one at a time, helps you add the first
channel and takes you through the first episode.

## What you need

| | For | Needed |
|---|---|---|
| Claude Code | research, scripts, scene drawing, the dashboard chat, the daily runner | yes |
| ffmpeg, a Chromium-family browser | building and rendering the video | yes |
| ElevenLabs API key | the narration voice | to finish a video |
| Moda CLI | image frames and AI motion clips | no: eight art styles are drawn in code and need nothing |
| Instagram token + `cloudflared` | posting and view counts | no: post by hand from `ready-to-post/` |
| Telegram bot | approving from the phone | no |

The home page shows which of these are ready on this computer. Keys go in `.env` (shared) and
`channels/<slug>/.env` (one channel); neither is ever committed.

## Art styles

Chosen per episode in the dashboard, before the storyboard is made.

| Style | Made with | Cost for a 10-scene episode |
|---|---|---|
| Flat gouache | image model + AI clips | about 1,100 Moda credits |
| Flat gouache, coded motion | image model + coded motion | about 110 |
| Paper puppet | code only | 0 |
| Shadow play | code only | 0 |
| Block print | code only | 0 |
| Oil-paint caricature | image model + AI clips | about 1,100 |
| Storybook | image model + AI clips | about 1,100 |

Details and rules: `brand/ART-STYLE.md`.

## Folders

| Path | What |
|---|---|
| `start.py`, `hub.py`, `hub/` | launcher and home page |
| `reel.py` | command line (`python reel.py` prints the help) |
| `dashboard/` | a channel's dashboard |
| `tools/` | the pipeline scripts |
| `brand/` | shared art-style guide, fonts, drawing examples, style samples (music and storytelling guides live in each channel) |
| `channel-template/` | what a new channel starts from |
| `channels/<slug>/` | your channels: settings, keys, topics, episodes. **Not in git** |
| `docs/` | `PRODUCTION.md` (making an episode), `TOPICS.md` (finding and scoring topics) |
| `CLAUDE.md`, `SETUP.md`, `START-PROMPT.md` | what Claude follows |

## Things to know

- **One copy of a channel at a time.** Two running copies would both pick topics and could both post.
- **Nothing is hard-deleted while you work.** Removed files go to the channel's `.trash/`. Once an episode is posted, its videos, audio and pictures (and its trash) are deleted for good; the script, caption, sources and numbers stay.
- **Schedules use this computer's clock**, and the app must be running at those times.
- Built and used on macOS. The Windows and Linux paths are written to be portable but have not been run there yet;
  see `docs/PORTING-NOTES.md`.
- Bundled skills in `.claude/skills/` come from other authors (`skills-lock.json` lists two of the sources). Check
  their licences before sharing this repository outside your team.
- Fonts in `brand/fonts/` are open-licence fonts. Music beds live in each channel's `brand/music/` with their
  credits (`credits.txt`); there is no shared music.
