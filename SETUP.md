# SETUP.md: setting Reelsmith up on a new machine

This file is written for Claude Code to follow together with the owner. Work through the three parts in order.
Do one step at a time, say what you are about to do, and ask before anything that installs software, creates an
account or needs a key. **Never ask the owner to paste a key into chat, and never read an `.env` file**: tell them
which file to open and which line to fill, then check with `python reel.py doctor`.

## Part 1: the machine

1. Find out the system (macOS, Windows or Linux) and check what is already there:

   ```bash
   python --version        # 3.10 or newer (on macOS and Linux the command may be python3; on Windows also py -3)
   ffmpeg -version
   node --version          # 20 or newer; optional
   claude --version
   moda --version          # optional
   ```

2. Install what is missing, with the owner's yes for each. Usual ways:

   | Program | macOS | Windows | Linux (Debian/Ubuntu) |
   |---|---|---|---|
   | Python 3.10+ | `brew install python` | `winget install Python.Python.3.12` | `sudo apt install python3 python3-venv` |
   | ffmpeg | `brew install ffmpeg` | `winget install Gyan.FFmpeg` | `sudo apt install ffmpeg` |
   | Node.js (optional) | `brew install node` | `winget install OpenJS.NodeJS.LTS` | `sudo apt install nodejs npm` |
   | Chrome, Chromium or Edge | usually present | Edge is present | `sudo apt install chromium-browser` |

   Claude Code and the Moda CLI: follow their own install pages, then log in (`claude`, `moda login`). These are
   interactive: ask the owner to run them.

3. Create the project environment and the key file:

   ```bash
   python start.py --setup-only
   ```

   This makes `.venv/`, installs `requirements.txt` into it, and copies `.env.example` to `.env` if there is none.

4. Run `python reel.py doctor` and read the result with the owner. Red items in the list are needed; the rest are
   optional and only switch features on.

## Part 2: integrations

Explain each one in a sentence, ask whether the owner wants it now, and give the steps. Skipping is fine: the
engine works with what is connected and the home page shows what is missing.

| Integration | What it is for | Needed? | Where the key goes |
|---|---|---|---|
| **Claude Code** (logged in) | writes research, scripts, scene code; runs the dashboard chat and the daily runner | yes | its own login |
| **ElevenLabs** | the narration voice | yes, to make a finished video | `ELEVENLABS_API_KEY` in `.env` (repository root) |
| **Film-style library** | 96 more all-code art styles (shadow puppetry, ink wash, whiteboard, data viz, newsreel, pixel RPG…) | no | none: `python reel.py lemo fetch` (needs Node.js and git) |
| **Blender** | the realistic 3D art style, rendered on this computer | no | none: install Blender 5.1 or newer, then `python reel.py blender fetch` connects it to Claude |
| **Moda** | image frames and AI motion clips | no. Without it only the eight code styles show (paper puppet, shadow play, block print, papercraft, paper stop-motion, collage, origami, clay) | its own login (`moda login`) |
| **Instagram** | post the reel, pull view counts | no. Without it the owner posts by hand from `ready-to-post/` | `IG_TOKEN`, `IG_USER_ID` in `channels/<slug>/.env` |
| **Telegram** | approve storyboards and videos from the phone | no | `TELEGRAM_BOT_TOKEN` in `channels/<slug>/.env` |

Steps to give the owner:

- **ElevenLabs.** Create an account, pick a paid plan if they want Voice Library or cloned voices through the API
  (the free plan refuses them), make an API key under Developers → API keys, put it in `.env` as
  `ELEVENLABS_API_KEY=...`. The voice itself is chosen later in the dashboard.
- **Moda.** Install the CLI, run `moda login`, then `moda doctor`. Credits are spent per image and per clip; the
  dashboard shows the estimate before a batch.
The home page shows the same steps under each line of its check list, with a box to paste the key and a Test
button (the text lives in `tools/guides.py`). Send the owner there first; the notes below are the short version.

- **Instagram.** Needs a Professional (Creator or Business) account. In Meta for Developers: create an app with the
  Instagram use case, add the account, and generate an access token that may read the account, read insights,
  publish content and manage comments. Put the token in the channel's `.env` as `IG_TOKEN` and the account's
  numeric id as `IG_USER_ID`. Posting also needs the `cloudflared` program (free, no account): the video is offered
  to Instagram through a temporary tunnel that closes when the post is done. On a computer with Tailscale, switching
  on Tailscale Funnel (its guide is on the home page) gives a steadier link from a fixed address, and posting uses it
  first; cloudflared stays the fallback. Test without posting:
  `python reel.py ig_publish --dry`. Meta changes these screens often: if a step does not match, look up the
  current Instagram API "getting started" page with the owner rather than guessing.
- **Telegram.** In Telegram, message `@BotFather`, send `/newbot`, copy the token into the channel's `.env` as
  `TELEGRAM_BOT_TOKEN`. Restart the channel's dashboard; it shows a 6-digit code; the owner sends that code to the
  new bot once. One bot per channel.

After each one, run `python reel.py doctor` again. Do not move on with a red item unexplained.

## Part 3: the first channel

1. Start the app: `python start.py` (or ask the owner to double-click `start.command` on macOS, `start.bat` on
   Windows, or run `./start.sh` on Linux). The home page opens at http://127.0.0.1:8780.
2. The owner clicks **Add a channel** and fills name, handle, language and what it is about. (From a terminal:
   `python reel.py new "Name" --handle @x --language Malayalam --niche "..."`.)
3. Open `channels/<slug>/CHANNEL.md`. Every line marked `ASK` is a question for the owner. Ask them a few at a
   time, in plain words, and write the answers into the file:
   - who watches, and why they would follow
   - what a good topic is, where topics come from, what to stay away from
   - how a story should sound. Write `channels/<slug>/brand/STORYTELLING.md` for this channel's language and kind of
     story: teller's voice, sentence shape, first and last line, how characters speak, words to avoid (every
     channel has its own; never copy another channel's). Write a 60-second sample script with it, and
     revise until the owner says it sounds right. Keep the approved sample as `brand/examples/reference-vo.txt`.
   - closing line, caption pattern, hashtags
   - respect rules for pictures: write them, with where and when the stories are set and how people are drawn,
     into `channels/<slug>/brand/picture.json` (`world`, `rules`, `people`, `sets`; pattern: the shared `brand/picture.json`).
     Every picture prompt of this channel carries them, and no other channel sees them
   - end card: title, follow line and handle in `channels/<slug>/brand/endcard.json`
4. **Voice.** In the channel dashboard, Voice and build tab: the owner pastes an ElevenLabs voice id and saves it as
   the channel voice. Suggest two or three voices that suit the language and the teller; a voice made for another
   language will carry an accent.
5. **Caption font.** The default font covers Latin letters. For another script, put a font that has its letters in
   `channels/<slug>/brand/fonts/` and its file name in `settings.json` → `captions.font`. Malayalam fonts are
   already in `brand/fonts/` (`Chilanka-Regular.ttf` is the one the first channel uses).
6. **Topics.** Make the first shortlist with the owner (`docs/TOPICS.md`): research 10 to 12 topics for the niche,
   score them, write `channels/<slug>/topics/shortlist.json`. The owner queues the ones they want on the Topics page.
7. **Schedule.** Topics page → Daily runner → Schedule: runner time, art style (or "Ask me each time"), and whether
   to auto-post. Leave auto-post off until a few videos have gone through by hand.
8. When every `ASK` is answered, set `"setup": "ready"` in `channels/<slug>/channel.json` and replace the
   "Setup status" note at the top of `CHANNEL.md` with the date it was finished.
9. **First episode, by hand.** Press "Start the next one now" on the Topics page, let the owner choose a style, and
   walk through both approval gates with them once, explaining what each button does and what it spends.

## More channels

Repeat part 3. Channels share the engine, the shared `.env` and the art styles; everything else is separate: each
channel's chat sees only its own folder, and the owner changes a channel's topics, story structure, look and
schedule from that channel's dashboard chat. To copy
a channel to another machine, copy its `channels/<slug>/` folder (keep its `.env` out of anything shared), and run
only one copy of a channel at a time: two running copies would both pick topics and both post.

## Checks that everything works

```bash
python reel.py doctor
python reel.py code_scenes --file brand/examples/code-scene-s03.py --out .cache/test.png              # drawing works
python reel.py code_scenes --file brand/examples/code-scene-s03.py --out .cache/test.mp4 --seconds 2  # video works
```

If a check fails, read the message, fix the cause, and run it again before going on.
